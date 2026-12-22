"""Traitement des dossiers de fraude par les analystes.

Règles d'accès (vérifiées ici, pas seulement dans l'interface) :
  - un ANALYSTE voit les dossiers non attribués et ceux qui lui sont assignés ;
  - seul l'analyste assigné (ou un ADMIN) peut annoter ou clôturer un dossier ;
  - toute action est journalisée dans audit_logs.
"""
from __future__ import annotations

from datetime import datetime, timezone

from fastapi import HTTPException, Request, status
from pymongo.client_session import ClientSession

from app.audit import log_event
from app.db import mongo_db, neo4j_driver, run_in_transaction
from app.services.operations import InsufficientFunds, apply_movement


def visibility_filter(user: dict) -> dict:
    if user["role"] == "ADMIN":
        return {}
    return {"$or": [{"assigned_to": user["_id"]}, {"status": "OPEN", "assigned_to": None}]}


def list_cases(user: dict, status_filter: str | None) -> list[dict]:
    query = visibility_filter(user)
    if status_filter:
        query = {"$and": [query, {"status": status_filter}]}
    pipeline = [
        {"$match": query},
        {"$addFields": {"prio_rank": {"$indexOfArray": [["HIGH", "MEDIUM", "LOW"], "$priority"]},
                        "open_rank": {"$cond": [{"$in": ["$status", ["OPEN", "IN_REVIEW"]]}, 0, 1]}}},
        {"$sort": {"open_rank": 1, "prio_rank": 1, "score": -1, "opened_at": -1}},
        {"$limit": 100},
        {"$lookup": {"from": "transactions", "localField": "transaction_id", "foreignField": "_id", "as": "tx",
                     "pipeline": [{"$project": {"reference": 1, "type": 1, "amount": 1, "status": 1, "context.city": 1}}]}},
        {"$lookup": {"from": "users", "localField": "user_id", "foreignField": "_id", "as": "client",
                     "pipeline": [{"$project": {"user_code": 1, "full_name": 1}}]}},
        {"$lookup": {"from": "users", "localField": "assigned_to", "foreignField": "_id", "as": "analyst",
                     "pipeline": [{"$project": {"full_name": 1}}]}},
        {"$project": {"_id": 0, "case_number": 1, "status": 1, "priority": 1, "score": 1, "reason_codes": 1,
                      "opened_at": 1, "resolved_at": 1, "tx": {"$first": "$tx"}, "client": {"$first": "$client"},
                      "analyst": {"$first": "$analyst.full_name"}}},
    ]
    return list(mongo_db().fraud_cases.aggregate(pipeline))


def _load_visible_case(user: dict, case_number: str) -> dict:
    case = mongo_db().fraud_cases.find_one({"$and": [{"case_number": case_number}, visibility_filter(user)]})
    if case is None:
        # 404 et non 403 : on ne confirme pas l'existence d'un dossier inaccessible.
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Dossier introuvable")
    return case


def get_case(user: dict, case_number: str) -> dict:
    db = mongo_db()
    case = _load_visible_case(user, case_number)
    tx = db.transactions.find_one({"_id": case["transaction_id"]})
    client = db.users.find_one({"_id": case["user_id"]}, {"password_hash": 0})
    wallet = db.wallets.find_one({"_id": case["wallet_id"]}, {"payment_methods.number_encrypted": 0,
                                                             "payment_methods.fingerprint": 0})
    counterparty = None
    if tx.get("counterparty_wallet_id"):
        cw = db.wallets.find_one({"_id": tx["counterparty_wallet_id"]}, {"wallet_number": 1, "user_id": 1, "status": 1})
        cu = db.users.find_one({"_id": cw["user_id"]}, {"user_code": 1, "full_name": 1, "status": 1})
        counterparty = {"wallet_number": cw["wallet_number"], "wallet_status": cw["status"],
                        "user_code": cu["user_code"], "full_name": cu["full_name"], "status": cu["status"]}
    merchant = db.merchants.find_one({"_id": tx["merchant_id"]}) if tx.get("merchant_id") else None
    authors = {u["_id"]: u["full_name"] for u in db.users.find(
        {"_id": {"$in": [n["author_id"] for n in case["notes"] if n["author_id"]]}}, {"full_name": 1})}
    for n in case["notes"]:
        n["author"] = authors.get(n["author_id"], "Système")
    recent = list(db.transactions.find(
        {"wallet_id": case["wallet_id"], "created_at": {"$lte": tx["created_at"]}},
        {"reference": 1, "type": 1, "amount": 1, "status": 1, "context.city": 1, "context.device_id": 1,
         "fraud.score": 1, "created_at": 1}).sort("created_at", -1).limit(8))
    return {"case": case, "transaction": tx, "client": client, "wallet": wallet,
            "counterparty": counterparty, "merchant": merchant, "recent_transactions": recent,
            "can_act": user["role"] == "ADMIN" or case.get("assigned_to") == user["_id"]}


def assign(user: dict, case_number: str, request: Request) -> None:
    now = datetime.now(timezone.utc)
    r = mongo_db().fraud_cases.update_one(
        {"case_number": case_number, "status": "OPEN"},
        {"$set": {"status": "IN_REVIEW", "assigned_to": user["_id"]},
         "$push": {"notes": {"author_id": user["_id"], "action": "ASSIGNED", "created_at": now,
                             "text": f"Pris en charge par {user['full_name']}."}}})
    if r.modified_count != 1:
        raise HTTPException(status.HTTP_409_CONFLICT, "Dossier déjà pris en charge ou clôturé")
    log_event("CASE_ASSIGNED", request=request, user=user, details={"case_number": case_number})


def add_note(user: dict, case_number: str, text: str, request: Request) -> None:
    case = _load_visible_case(user, case_number)
    if user["role"] != "ADMIN" and case.get("assigned_to") != user["_id"]:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Seul l'analyste assigné peut annoter ce dossier")
    mongo_db().fraud_cases.update_one({"_id": case["_id"]}, {"$push": {"notes": {
        "author_id": user["_id"], "action": "NOTE", "text": text, "created_at": datetime.now(timezone.utc)}}})
    log_event("CASE_NOTE_ADDED", request=request, user=user, details={"case_number": case_number})


def resolve(user: dict, case_number: str, resolution: str, comment: str, freeze_wallet: bool,
            request: Request) -> dict:
    """Clôture atomique : dossier, transaction, mouvement d'argent éventuel, gel éventuel."""
    db = mongo_db()
    now = datetime.now(timezone.utc)
    outcome = {}

    def write(session: ClientSession) -> None:
        case = db.fraud_cases.find_one({"case_number": case_number, "status": "IN_REVIEW"}, session=session)
        if case is None:
            raise HTTPException(status.HTTP_409_CONFLICT, "Le dossier doit être pris en charge avant d'être clôturé")
        if user["role"] != "ADMIN" and case["assigned_to"] != user["_id"]:
            raise HTTPException(status.HTTP_403_FORBIDDEN, "Seul l'analyste assigné peut clôturer ce dossier")
        tx = db.transactions.find_one({"_id": case["transaction_id"]}, session=session)

        new_status, note = "REJECTED", comment
        if resolution == "FALSE_POSITIVE" and tx["status"] in ("PENDING_REVIEW", "BLOCKED"):
            try:
                apply_movement(session, tx, now)   # l'opération légitime est enfin exécutée
                new_status = "COMPLETED"
            except InsufficientFunds:
                note += " — Opération non exécutée : solde devenu insuffisant."
        db.transactions.update_one({"_id": tx["_id"]}, {"$set": {"status": new_status, "fraud.label": resolution}},
                                   session=session)
        db.fraud_cases.update_one({"_id": case["_id"]}, {
            "$set": {"status": resolution, "resolved_at": now},
            "$push": {"notes": {"author_id": user["_id"], "action": resolution, "text": note, "created_at": now}}},
            session=session)
        if resolution == "CONFIRMED_FRAUD" and freeze_wallet:
            db.wallets.update_one({"_id": case["wallet_id"]}, {"$set": {"status": "FROZEN", "updated_at": now}},
                                  session=session)
            db.users.update_one({"_id": case["user_id"]}, {"$set": {"status": "SUSPENDED"}}, session=session)
            log_event("WALLET_FROZEN", request=request, user=user, session=session,
                      details={"case_number": case_number, "reason": "Fraude confirmée"})
        log_event("CASE_RESOLVED", request=request, user=user, session=session,
                  details={"case_number": case_number, "resolution": resolution, "transaction_status": new_status})
        outcome.update(transaction_status=new_status, resolution=resolution)

    run_in_transaction(write)
    return outcome


NETWORK_QUERY = """
MATCH (u:User {user_id: $user_id})
MATCH p = (u)-[:OWNS|TRANSFERRED|USES|FUNDED_BY*1..3]-(x)
WITH p LIMIT 400
UNWIND relationships(p) AS r
WITH DISTINCT r
RETURN elementId(startNode(r)) AS s, labels(startNode(r))[0] AS s_label, properties(startNode(r)) AS s_props,
       elementId(endNode(r)) AS t, labels(endNode(r))[0] AS t_label, properties(endNode(r)) AS t_props,
       type(r) AS rel, r.amount AS amount
LIMIT 150
"""


def _node_label(label: str, props: dict) -> str:
    return {"User": props.get("code"), "Wallet": props.get("number"), "Device": props.get("device_id"),
            "PaymentMethod": f"Carte ****{props.get('last4', '')}", "Merchant": props.get("name")}.get(label, label)


def network(user: dict, case_number: str) -> dict:
    """Voisinage du client dans le graphe (jusqu'à 3 relations), pour l'affichage analyste."""
    case = _load_visible_case(user, case_number)
    records, _, _ = neo4j_driver().execute_query(NETWORK_QUERY, {"user_id": str(case["user_id"])},
                                                 database_="neo4j")
    nodes, edges = {}, []
    for r in records:
        for key, label, props in ((r["s"], r["s_label"], r["s_props"]), (r["t"], r["t_label"], r["t_props"])):
            if key not in nodes:
                nodes[key] = {"id": key, "type": label, "label": _node_label(label, props),
                              "flagged": bool(props.get("flagged")), "status": props.get("status"),
                              "center": props.get("user_id") == str(case["user_id"])}
        edges.append({"source": r["s"], "target": r["t"], "type": r["rel"], "amount": r["amount"]})
    return {"nodes": list(nodes.values()), "edges": edges}
