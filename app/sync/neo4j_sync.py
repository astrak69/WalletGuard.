"""Synchronisation MongoDB -> Neo4j par change streams.

MongoDB est la source de vérité ; Neo4j n'en est qu'une PROJECTION (liens entre comptes,
appareils, cartes, commerçants), sans données personnelles ni soldes.

- L'API n'écrit jamais dans Neo4j : elle écrit dans MongoDB, et ce worker écoute le flux de
  changements (change stream, disponible grâce au replica set) pour mettre le graphe à jour.
- Toutes les écritures Cypher utilisent MERGE : rejouer un événement ne crée pas de doublon.
- Le jeton de reprise (resume token) est sauvegardé dans la collection technique sync_state
  après chaque événement : après un arrêt ou une panne de Neo4j, le worker reprend exactement
  où il s'était arrêté, sans perdre ni dupliquer d'événement.
- `--rebuild` reconstruit entièrement le graphe depuis MongoDB (la projection est jetable).

Usage autonome :  python -m app.sync.neo4j_sync [--rebuild]
(L'API le démarre aussi automatiquement dans un thread.)
"""
from __future__ import annotations

import argparse
import logging
import threading
import time
from datetime import datetime, timezone

from neo4j.exceptions import ServiceUnavailable
from pymongo.errors import OperationFailure, PyMongoError

from app.db import mongo_db, neo4j_driver

log = logging.getLogger("neo4j_sync")
STATE_ID = "neo4j_projection"
WATCHED = ["transactions", "users", "wallets"]

SCHEMA = [
    "CREATE CONSTRAINT user_id IF NOT EXISTS FOR (u:User) REQUIRE u.user_id IS UNIQUE",
    "CREATE CONSTRAINT wallet_id IF NOT EXISTS FOR (w:Wallet) REQUIRE w.wallet_id IS UNIQUE",
    "CREATE CONSTRAINT device_id IF NOT EXISTS FOR (d:Device) REQUIRE d.device_id IS UNIQUE",
    "CREATE CONSTRAINT merchant_id IF NOT EXISTS FOR (m:Merchant) REQUIRE m.merchant_id IS UNIQUE",
    "CREATE CONSTRAINT card_fp IF NOT EXISTS FOR (c:PaymentMethod) REQUIRE c.fingerprint IS UNIQUE",
    "CREATE INDEX transfer_at IF NOT EXISTS FOR ()-[t:TRANSFERRED]-() ON (t.at)",
    "CREATE INDEX transfer_tx IF NOT EXISTS FOR ()-[t:TRANSFERRED]-() ON (t.tx_id)",
    "CREATE INDEX paid_tx IF NOT EXISTS FOR ()-[t:PAID]-() ON (t.tx_id)",
]

UPSERT_USER = """
MERGE (u:User {user_id: $user_id})
// Un compte suspendu après une fraude confirmée devient un « fraudeur connu » : point de
// référence du signal FRAUD_PROXIMITY. (La victime d'un piratage n'est PAS suspendue.)
SET u.code = $code, u.city = $city, u.status = $status, u.created_at = $created_at,
    u.flagged = ($status = 'SUSPENDED')
WITH u
UNWIND $devices AS d
  MERGE (dev:Device {device_id: d.device_id}) ON CREATE SET dev.model = d.model
  MERGE (u)-[r:USES]->(dev)
  SET r.first_seen = d.first_seen, r.last_seen = d.last_seen, r.trusted = d.trusted
"""

UPSERT_WALLET = """
MATCH (u:User {user_id: $user_id})
MERGE (w:Wallet {wallet_id: $wallet_id})
SET w.number = $number, w.status = $status
MERGE (u)-[:OWNS]->(w)
WITH w
UNWIND $cards AS c
  MERGE (pm:PaymentMethod {fingerprint: c.fingerprint}) ON CREATE SET pm.last4 = c.last4, pm.type = c.type
  MERGE (w)-[:FUNDED_BY]->(pm)
"""

UPSERT_TRANSFER = """
MATCH (a:Wallet {wallet_id: $src}), (b:Wallet {wallet_id: $dst})
MERGE (a)-[t:TRANSFERRED {tx_id: $tx_id}]->(b)
SET t.ref = $ref, t.amount = $amount, t.at = $at, t.status = $status, t.score = $score
"""

UPSERT_PAYMENT = """
MATCH (a:Wallet {wallet_id: $src})
MERGE (m:Merchant {merchant_id: $merchant_id})
  ON CREATE SET m.code = $merchant_code, m.name = $merchant_name, m.category = $category, m.city = $mcity
MERGE (a)-[t:PAID {tx_id: $tx_id}]->(m)
SET t.ref = $ref, t.amount = $amount, t.at = $at, t.status = $status, t.score = $score
"""


class Projector:
    def __init__(self) -> None:
        self.db = mongo_db()
        self.driver = neo4j_driver()

    def ensure_schema(self) -> None:
        for statement in SCHEMA:
            self.driver.execute_query(statement, database_="neo4j")

    def _write(self, query: str, **params) -> None:
        self.driver.execute_query(query, params, database_="neo4j")

    # ----- projection d'un document -----
    def project_user(self, u: dict) -> None:
        if u.get("role") != "CLIENT":
            return  # le personnel n'apparaît pas dans le graphe des clients
        self._write(UPSERT_USER, user_id=str(u["_id"]), code=u["user_code"],
                    city=u.get("address", {}).get("city"), status=u["status"], created_at=u["created_at"],
                    devices=[{"device_id": d["device_id"], "model": d["model"], "first_seen": d["first_seen"],
                              "last_seen": d.get("last_seen", d["first_seen"]), "trusted": d["trusted"]}
                             for d in u.get("devices", [])])

    def project_wallet(self, w: dict) -> None:
        self._write(UPSERT_WALLET, user_id=str(w["user_id"]), wallet_id=str(w["_id"]),
                    number=w["wallet_number"], status=w["status"],
                    cards=[{"fingerprint": pm["fingerprint"], "last4": pm["last4"], "type": pm["type"]}
                           for pm in w.get("payment_methods", [])])

    def project_transaction(self, t: dict) -> None:
        common = dict(src=str(t["wallet_id"]), tx_id=str(t["_id"]), ref=t["reference"],
                      amount=float(t["amount"].to_decimal()), at=t["created_at"], status=t["status"],
                      score=t["fraud"]["score"])
        if t["type"] == "TRANSFER":
            self._write(UPSERT_TRANSFER, dst=str(t["counterparty_wallet_id"]), **common)
        elif t["type"] == "PAYMENT":
            m = self.db.merchants.find_one({"_id": t["merchant_id"]})
            self._write(UPSERT_PAYMENT, merchant_id=str(m["_id"]), merchant_code=m["merchant_code"],
                        merchant_name=m["name"], category=m["category"], mcity=m["city"], **common)

    def handle(self, change: dict) -> None:
        doc = change.get("fullDocument")
        if doc is None:  # document supprimé entre-temps : rien à projeter
            return
        coll = change["ns"]["coll"]
        {"users": self.project_user, "wallets": self.project_wallet,
         "transactions": self.project_transaction}[coll](doc)

    # ----- reconstruction complète -----
    def rebuild(self) -> None:
        self.driver.execute_query("MATCH (n) DETACH DELETE n", database_="neo4j")
        self.ensure_schema()
        for u in self.db.users.find({"role": "CLIENT"}):
            self.project_user(u)
        for w in self.db.wallets.find():
            self.project_wallet(w)
        for t in self.db.transactions.find({"type": {"$in": ["TRANSFER", "PAYMENT"]}}).sort("created_at", 1):
            self.project_transaction(t)
        self._save_token(None)

    # ----- écoute continue -----
    def _load_token(self):
        state = self.db.sync_state.find_one({"_id": STATE_ID})
        return state.get("resume_token") if state else None

    def _save_token(self, token) -> None:
        self.db.sync_state.update_one({"_id": STATE_ID}, {"$set": {
            "resume_token": token, "updated_at": datetime.now(timezone.utc)}}, upsert=True)

    def run(self, stop: threading.Event) -> None:
        pipeline = [{"$match": {"ns.coll": {"$in": WATCHED},
                                "operationType": {"$in": ["insert", "update", "replace"]}}}]
        while not stop.is_set():
            try:
                self.ensure_schema()
                token = self._load_token()
                with self.db.watch(pipeline, full_document="updateLookup", resume_after=token,
                                   max_await_time_ms=1000) as stream:
                    log.info("Synchronisation Neo4j active (reprise : %s)", "oui" if token else "non")
                    while not stop.is_set():
                        change = stream.try_next()
                        if change is None:
                            continue
                        self.handle(change)              # d'abord projeter...
                        self._save_token(stream.resume_token)  # ...puis acquitter
            except ServiceUnavailable as exc:
                log.warning("Neo4j indisponible (%s) : nouvel essai dans 5 s, sans perte d'événement", exc)
                stop.wait(5)
            except OperationFailure as exc:
                # Jeton trop ancien (oplog recyclé) : on reconstruit tout le graphe.
                log.error("Reprise impossible (%s) : reconstruction complète du graphe", exc)
                self.rebuild()
            except PyMongoError as exc:
                log.warning("MongoDB indisponible (%s) : nouvel essai dans 5 s", exc)
                stop.wait(5)


def start_in_background() -> threading.Event:
    stop = threading.Event()
    threading.Thread(target=Projector().run, args=(stop,), name="neo4j-sync", daemon=True).start()
    return stop


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(name)s %(message)s")
    logging.getLogger("neo4j.notifications").setLevel(logging.WARNING)
    parser = argparse.ArgumentParser(description="Projection MongoDB -> Neo4j")
    parser.add_argument("--rebuild", action="store_true", help="reconstruire tout le graphe puis s'arrêter")
    args = parser.parse_args()
    projector = Projector()
    if args.rebuild:
        t0 = time.time()
        projector.rebuild()
        log.info("Graphe reconstruit en %.1f s", time.time() - t0)
        return
    stop = threading.Event()
    try:
        projector.run(stop)
    except KeyboardInterrupt:
        stop.set()


if __name__ == "__main__":
    main()
