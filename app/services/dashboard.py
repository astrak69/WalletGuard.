"""Indicateurs du tableau de bord (pipelines d'agrégation MongoDB)."""
from __future__ import annotations

from datetime import datetime, timedelta, timezone

from app.db import mongo_db


def stats(days: int = 21) -> dict:
    db = mongo_db()
    now = datetime.now(timezone.utc)
    since = now - timedelta(days=days)

    kpis = next(db.transactions.aggregate([
        {"$match": {"created_at": {"$gte": since}}},
        {"$group": {
            "_id": None,
            "operations": {"$sum": 1},
            "volume": {"$sum": "$amount"},
            "alerts": {"$sum": {"$cond": [{"$ne": ["$fraud.decision", "APPROVE"]}, 1, 0]}},
            "protected": {"$sum": {"$cond": [{"$in": ["$status", ["BLOCKED", "REJECTED"]]}, "$amount", 0]}},
            "avg_score": {"$avg": "$fraud.score"}}},
    ]), {"operations": 0, "volume": 0, "alerts": 0, "protected": 0, "avg_score": 0})

    daily = list(db.transactions.aggregate([
        {"$match": {"created_at": {"$gte": since}}},
        {"$group": {"_id": {"$dateToString": {"format": "%Y-%m-%d", "date": "$created_at", "timezone": "+01:00"}},
                    "operations": {"$sum": 1},
                    "alerts": {"$sum": {"$cond": [{"$ne": ["$fraud.decision", "APPROVE"]}, 1, 0]}}}},
        {"$sort": {"_id": 1}},
        {"$project": {"_id": 0, "day": "$_id", "operations": 1, "alerts": 1}},
    ]))

    reasons = list(db.transactions.aggregate([
        {"$match": {"fraud.decision": {"$ne": "APPROVE"}}},
        {"$unwind": "$fraud.reasons"},
        {"$group": {"_id": "$fraud.reasons.code", "count": {"$sum": 1}, "source": {"$first": "$fraud.reasons.source"}}},
        {"$sort": {"count": -1}}, {"$limit": 8},
        {"$project": {"_id": 0, "code": "$_id", "count": 1, "source": 1}},
    ]))

    cases = {d["_id"]: d["n"] for d in db.fraud_cases.aggregate([{"$group": {"_id": "$status", "n": {"$sum": 1}}}])}
    labelled = next(db.fraud_cases.aggregate([
        {"$match": {"status": {"$in": ["CONFIRMED_FRAUD", "FALSE_POSITIVE"]}}},
        {"$group": {"_id": None, "confirmed": {"$sum": {"$cond": [{"$eq": ["$status", "CONFIRMED_FRAUD"]}, 1, 0]}},
                    "total": {"$sum": 1}}}]), {"confirmed": 0, "total": 0})

    return {
        "period_days": days,
        "kpis": {**{k: v for k, v in kpis.items() if k != "_id"},
                 "alert_rate": round(100 * kpis["alerts"] / kpis["operations"], 1) if kpis["operations"] else 0,
                 # Précision observée = part des dossiers clôturés confirmés comme fraude
                 "precision": round(100 * labelled["confirmed"] / labelled["total"], 1) if labelled["total"] else None},
        "cases": {s: cases.get(s, 0) for s in ("OPEN", "IN_REVIEW", "CONFIRMED_FRAUD", "FALSE_POSITIVE")},
        "daily": daily,
        "top_reasons": reasons,
    }
