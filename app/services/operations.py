"""Opérations du portefeuille (transfert, paiement, recharge, retrait) avec score de fraude
en temps réel.

Déroulement d'une opération :
  1. contrôles métier (portefeuille actif, bénéficiaire, plafonds, solde) ;
  2. score : historique (MongoDB) + signaux du graphe (Neo4j) -> moteur hybride ;
  3. UNE transaction ACID MongoDB applique la décision :
       APPROVE -> débit / crédit + opération COMPLETED
       REVIEW  -> opération PENDING_REVIEW + dossier de fraude (aucun argent ne bouge)
       BLOCK   -> opération BLOCKED + dossier de fraude prioritaire
     ainsi que la mise à jour de l'appareil et le journal d'audit.
  4. Neo4j est mis à jour ensuite par le worker de synchronisation (change streams).
"""
from __future__ import annotations

from datetime import datetime, timedelta, timezone
from decimal import Decimal
from functools import lru_cache

from bson import ObjectId
from fastapi import HTTPException, Request, status
from pymongo import ReturnDocument
from pymongo.client_session import ClientSession

from app.audit import client_ip, log_event
from app.db import mongo_db, run_in_transaction
from app.fraud.engine import AnomalyModel, evaluate
from app.fraud.features import PastTx, TxInput, UserProfile, extract_features
from app.fraud.graph_signals import fetch_graph_signals
from app.geo import locate
from app.security.crypto import decrypt_field
from app.serialization import dec, money

OUTGOING = {"TRANSFER", "PAYMENT", "WITHDRAWAL"}
STATUS_BY_DECISION = {"APPROVE": "COMPLETED", "REVIEW": "PENDING_REVIEW", "BLOCK": "BLOCKED"}
HISTORY_DAYS = 60


class InsufficientFunds(Exception):
    pass


@lru_cache
def anomaly_model() -> AnomalyModel:
    return AnomalyModel.load()


def refuse(code: int, message: str) -> HTTPException:
    return HTTPException(code, message)


def next_sequence(name: str) -> int:
    """Compteur atomique ($inc) pour les références lisibles TX-xxxxxxxx / FC-xxxx."""
    doc = mongo_db().counters.find_one_and_update(
        {"_id": name}, {"$inc": {"seq": 1}}, upsert=True, return_document=ReturnDocument.AFTER)
    return doc["seq"]


def init_counters() -> None:
    """Aligne les compteurs sur les références déjà présentes (données de test)."""
    db = mongo_db()
    last_tx = db.transactions.find_one({"reference": {"$lt": "TX-9"}}, sort=[("reference", -1)])
    last_case = db.fraud_cases.find_one({}, sort=[("case_number", -1)])
    if last_tx:
        db.counters.update_one({"_id": "transaction"}, {"$max": {"seq": int(last_tx["reference"][3:])}}, upsert=True)
    if last_case:
        db.counters.update_one({"_id": "fraud_case"}, {"$max": {"seq": int(last_case["case_number"][3:])}}, upsert=True)


def apply_movement(session: ClientSession, tx: dict, now: datetime) -> None:
    """Mouvement d'argent d'une opération acceptée. Le débit est CONDITIONNEL (statut actif et
    solde suffisant vérifiés dans le filtre) : aucune fenêtre entre lecture et écriture."""
    db = mongo_db()
    amount = dec(tx["amount"])
    if tx["type"] in OUTGOING:
        r = db.wallets.update_one(
            {"_id": tx["wallet_id"], "status": "ACTIVE", "balance": {"$gte": money(amount)}},
            {"$inc": {"balance": money(-amount)}, "$set": {"updated_at": now}}, session=session)
        if r.modified_count != 1:
            raise InsufficientFunds()
    if tx["type"] == "TRANSFER":
        r = db.wallets.update_one({"_id": tx["counterparty_wallet_id"], "status": "ACTIVE"},
                                  {"$inc": {"balance": money(amount)}, "$set": {"updated_at": now}}, session=session)
        if r.modified_count != 1:
            raise refuse(status.HTTP_409_CONFLICT, "Le portefeuille bénéficiaire n'est plus disponible")
    if tx["type"] == "TOPUP":
        db.wallets.update_one({"_id": tx["wallet_id"], "status": "ACTIVE"},
                              {"$inc": {"balance": money(amount)}, "$set": {"updated_at": now}}, session=session)


def _history(wallet_id: ObjectId, now: datetime) -> list[PastTx]:
    docs = mongo_db().transactions.find(
        {"wallet_id": wallet_id, "created_at": {"$gte": now - timedelta(days=HISTORY_DAYS)}},
        {"type": 1, "amount": 1, "created_at": 1, "context": 1, "counterparty_wallet_id": 1, "fraud.decision": 1},
    ).sort("created_at", -1).limit(200)
    past = []
    for d in reversed(list(docs)):
        lng, lat = d["context"]["location"]["coordinates"]
        past.append(PastTx(d["type"], float(dec(d["amount"])), d["created_at"], lat, lng, d["context"]["device_id"],
                           str(d["counterparty_wallet_id"]) if d.get("counterparty_wallet_id") else None,
                           d["fraud"]["decision"] != "APPROVE"))
    return past


def _authorize_card(wallet: dict) -> dict:
    """Recharge par carte : le numéro est déchiffré UNIQUEMENT en mémoire, le temps de
    l'envoyer à l'acquéreur bancaire (simulé ici). Il n'est jamais renvoyé ni journalisé."""
    card = next((pm for pm in wallet.get("payment_methods", []) if pm["type"] == "CARD"), None)
    if card is None:
        raise refuse(status.HTTP_422_UNPROCESSABLE_ENTITY, "Aucune carte enregistrée pour la recharge")
    pan = decrypt_field(card["number_encrypted"])
    if len(pan) < 12:  # appel à l'acquéreur simulé
        raise refuse(status.HTTP_502_BAD_GATEWAY, "Autorisation bancaire refusée")
    return {"card_last4": card["last4"]}


def create_operation(user: dict, *, op_type: str, amount: Decimal, to_wallet_number: str | None,
                     merchant_code: str | None, device_id: str, device_model: str, city: str,
                     request: Request) -> dict:
    db = mongo_db()
    now = datetime.now(timezone.utc)

    # ---------- 1. Contrôles métier ----------
    wallet = db.wallets.find_one({"user_id": user["_id"]})
    if wallet is None:
        raise refuse(status.HTTP_404_NOT_FOUND, "Aucun portefeuille associé à ce compte")
    if wallet["status"] != "ACTIVE":
        raise refuse(status.HTTP_403_FORBIDDEN, "Portefeuille gelé : opérations impossibles")
    if amount > dec(wallet["limits"]["per_transaction"]):
        raise refuse(status.HTTP_422_UNPROCESSABLE_ENTITY,
                     f"Montant supérieur au plafond par opération ({dec(wallet['limits']['per_transaction'])} MAD)")

    counterparty = merchant = None
    if op_type == "TRANSFER":
        counterparty = db.wallets.find_one({"wallet_number": to_wallet_number})
        if counterparty is None:
            raise refuse(status.HTTP_404_NOT_FOUND, "Portefeuille bénéficiaire introuvable")
        if counterparty["_id"] == wallet["_id"]:
            raise refuse(status.HTTP_422_UNPROCESSABLE_ENTITY, "Transfert vers son propre portefeuille impossible")
        if counterparty["status"] != "ACTIVE":
            raise refuse(status.HTTP_422_UNPROCESSABLE_ENTITY, "Le portefeuille bénéficiaire n'accepte pas de fonds")
    elif op_type == "PAYMENT":
        merchant = db.merchants.find_one({"merchant_code": merchant_code})
        if merchant is None:
            raise refuse(status.HTTP_404_NOT_FOUND, "Commerçant introuvable")

    if op_type in OUTGOING:
        if dec(wallet["balance"]) < amount:
            raise refuse(status.HTTP_422_UNPROCESSABLE_ENTITY, "Solde insuffisant")
        day_start = now.replace(hour=0, minute=0, second=0, microsecond=0)
        spent = next(db.transactions.aggregate([
            {"$match": {"wallet_id": wallet["_id"], "type": {"$in": list(OUTGOING)},
                        "status": "COMPLETED", "created_at": {"$gte": day_start}}},
            {"$group": {"_id": None, "total": {"$sum": "$amount"}}}]), {"total": None})["total"]
        if (dec(spent) if spent else Decimal(0)) + amount > dec(wallet["limits"]["daily"]):
            raise refuse(status.HTTP_422_UNPROCESSABLE_ENTITY, "Plafond journalier atteint")

    extra = _authorize_card(wallet) if op_type == "TOPUP" else {}

    # ---------- 2. Score de fraude ----------
    lat, lng = locate(city)
    home = user["home_location"]["coordinates"]
    profile = UserProfile({d["device_id"] for d in user.get("devices", [])}, home[1], home[0], user["created_at"])
    tx_in = TxInput(str(user["_id"]), str(wallet["_id"]), op_type, float(amount), now, device_id,
                    client_ip(request), lat, lng,
                    str(counterparty["_id"]) if counterparty else None,
                    str(merchant["_id"]) if merchant else None)
    signals, graph_ok = fetch_graph_signals(
        user_id=str(user["_id"]), wallet_id=str(wallet["_id"]), device_id=device_id, tx_type=op_type,
        amount=float(amount), counterparty_wallet_id=tx_in.counterparty_wallet_id, at=now)
    features = extract_features(tx_in, profile, _history(wallet["_id"], now), signals)
    result = evaluate(features, op_type, anomaly_model())

    fraud_doc = result.to_document(now)
    fraud_doc["graph_available"] = graph_ok
    tx = {
        "_id": ObjectId(),
        "reference": f"TX-{next_sequence('transaction'):08d}",
        "type": op_type, "user_id": user["_id"], "wallet_id": wallet["_id"],
        "counterparty_wallet_id": counterparty["_id"] if counterparty else None,
        "merchant_id": merchant["_id"] if merchant else None,
        "amount": money(amount), "currency": "MAD",
        "status": STATUS_BY_DECISION[result.decision],
        "context": {"device_id": device_id, "ip": tx_in.ip, "channel": "APP", "city": city,
                    "location": {"type": "Point", "coordinates": [lng, lat]}},
        "fraud": fraud_doc, "created_at": now,
    }
    case = None
    if result.decision != "APPROVE":
        case = {
            "case_number": f"FC-{next_sequence('fraud_case'):04d}", "transaction_id": tx["_id"],
            "user_id": user["_id"], "wallet_id": wallet["_id"], "score": result.score,
            "reason_codes": [r.code for r in result.reasons], "status": "OPEN",
            "priority": "HIGH" if result.decision == "BLOCK" else "MEDIUM" if result.score >= 55 else "LOW",
            "assigned_to": None, "opened_at": now, "resolved_at": None,
            "notes": [{"author_id": None, "action": "OPENED", "created_at": now,
                       "text": f"Dossier ouvert automatiquement (score {result.score}, décision {result.decision})."}],
        }

    # ---------- 3. Application atomique de la décision ----------
    def write(session: ClientSession) -> None:
        if tx["status"] == "COMPLETED":
            apply_movement(session, tx, now)
        db.transactions.insert_one(tx, session=session)
        if case:
            db.fraud_cases.insert_one(case, session=session)
        known = db.users.update_one({"_id": user["_id"], "devices.device_id": device_id},
                                    {"$set": {"devices.$.last_seen": now}}, session=session)
        if known.matched_count == 0:
            # Nouvel appareil : ajouté "non confirmé" ; $slice garde les 10 plus récents (validateur maxItems).
            db.users.update_one({"_id": user["_id"]}, {"$push": {"devices": {
                "$each": [{"device_id": device_id, "model": device_model, "os": "inconnu",
                           "first_seen": now, "last_seen": now, "trusted": False}],
                "$slice": -10}}}, session=session)
        log_event(f"{op_type}_CREATED", request=request, user=user, device_id=device_id, session=session,
                  details={"reference": tx["reference"], "amount": str(amount), "decision": result.decision,
                           "score": result.score, **extra})

    try:
        run_in_transaction(write)
    except InsufficientFunds:
        raise refuse(status.HTTP_422_UNPROCESSABLE_ENTITY, "Solde insuffisant")

    return {
        "reference": tx["reference"], "status": tx["status"], "amount": str(amount),
        "score": result.score, "decision": result.decision,
        "reasons": [r.to_dict() for r in result.reasons],
        "anomaly_score": round(result.anomaly_score, 3), "graph_available": graph_ok,
        "case_number": case["case_number"] if case else None,
        "balance": str(dec(db.wallets.find_one({"_id": wallet["_id"]}, {"balance": 1})["balance"])),
    }
