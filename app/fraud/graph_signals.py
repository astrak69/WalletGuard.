"""Signaux relationnels lus dans Neo4j avant chaque opération (mêmes définitions que la
simulation en mémoire du générateur de données de test).

Toutes les requêtes sont PARAMÉTRÉES ($param) : aucune valeur venant de l'utilisateur n'est
concaténée dans le texte Cypher, ce qui interdit l'injection Cypher.
"""
from __future__ import annotations

import logging
from datetime import datetime, timedelta

from neo4j import ManagedTransaction
from neo4j.exceptions import Neo4jError, ServiceUnavailable

from app.db import neo4j_driver
from app.fraud.features import GraphSignals

log = logging.getLogger(__name__)

Q_DEVICE_USERS = """
MATCH (u:User)-[:USES]->(:Device {device_id: $device_id})
WHERE u.user_id <> $user_id
RETURN count(DISTINCT u) AS n
"""

Q_SENDERS_24H = """
MATCH (s:Wallet)-[t:TRANSFERRED]->(:Wallet {wallet_id: $target})
WHERE t.at >= $since AND s.wallet_id <> $wallet_id
RETURN count(DISTINCT s) AS n
"""

Q_IS_FLAGGED = """
MATCH (:User {flagged: true})-[:OWNS]->(w:Wallet {wallet_id: $wallet_id})
RETURN count(w) > 0 AS flagged
"""

# Sens de l'argent : on cherche une chaîne fraudeur -> ... -> portefeuille (fonds d'origine
# frauduleuse). Une VICTIME qui a envoyé de l'argent à un fraudeur n'est pas pénalisée.
Q_HOPS_TO_FRAUD = """
MATCH (start:Wallet {wallet_id: $wallet_id})
MATCH (:User {flagged: true})-[:OWNS]->(fw:Wallet)
WHERE fw <> start
MATCH p = shortestPath((fw)-[:TRANSFERRED*..3]->(start))
RETURN min(length(p)) AS hops
"""

Q_CLOSES_CYCLE = """
MATCH (src:Wallet {wallet_id: $wallet_id}), (cp:Wallet {wallet_id: $counterparty})
RETURN EXISTS {
  MATCH c = (cp)-[:TRANSFERRED*2..3]->(src)
  WHERE all(r IN relationships(c) WHERE r.at >= $since AND r.amount >= $min_amount)
} AS cycle
"""


def _one(tx: ManagedTransaction, query: str, key: str, **params):
    record = tx.run(query, **params).single()
    return record[key] if record else None


def _read_signals(tx: ManagedTransaction, *, user_id, wallet_id, device_id, tx_type, amount,
                  counterparty, at) -> GraphSignals:
    device_users = (_one(tx, Q_DEVICE_USERS, "n", device_id=device_id, user_id=user_id) or 0) + 1

    target = counterparty if tx_type == "TRANSFER" else wallet_id if tx_type == "WITHDRAWAL" else None
    senders = 0
    if target:
        senders = _one(tx, Q_SENDERS_24H, "n", target=target, wallet_id=wallet_id,
                       since=at - timedelta(hours=24)) or 0
        if tx_type == "TRANSFER":
            senders += 1  # l'émetteur courant s'ajoute aux émetteurs déjà vus

    candidates = []
    if _one(tx, Q_IS_FLAGGED, "flagged", wallet_id=wallet_id):
        candidates.append(0)
    direct = _one(tx, Q_HOPS_TO_FRAUD, "hops", wallet_id=wallet_id)
    if direct is not None:
        candidates.append(direct)
    closes_cycle = False
    if tx_type == "TRANSFER" and counterparty:
        if _one(tx, Q_IS_FLAGGED, "flagged", wallet_id=counterparty):
            candidates.append(1)
        else:
            via = _one(tx, Q_HOPS_TO_FRAUD, "hops", wallet_id=counterparty)
            if via is not None:
                candidates.append(1 + via)
        closes_cycle = bool(_one(tx, Q_CLOSES_CYCLE, "cycle", wallet_id=wallet_id, counterparty=counterparty,
                                 since=at - timedelta(days=7), min_amount=amount * 0.5))
    hops = min(candidates) if candidates else None

    return GraphSignals(
        device_user_count=device_users,
        counterparty_senders_24h=senders,
        hops_to_fraudster=hops if hops is not None and hops <= 3 else None,
        closes_cycle=closes_cycle,
    )


def fetch_graph_signals(*, user_id: str, wallet_id: str, device_id: str, tx_type: str, amount: float,
                        counterparty_wallet_id: str | None, at: datetime) -> tuple[GraphSignals, bool]:
    """Retourne (signaux, graphe_disponible). Si Neo4j est indisponible, l'opération n'est PAS
    bloquée : le score est calculé en mode dégradé (règles + modèle) et ce mode est tracé."""
    try:
        with neo4j_driver().session(database="neo4j") as session:
            signals = session.execute_read(
                _read_signals, user_id=user_id, wallet_id=wallet_id, device_id=device_id,
                tx_type=tx_type, amount=amount, counterparty=counterparty_wallet_id, at=at)
        return signals, True
    except (ServiceUnavailable, Neo4jError, OSError) as exc:
        log.warning("Neo4j indisponible, score en mode dégradé : %s", exc)
        return GraphSignals(), False
