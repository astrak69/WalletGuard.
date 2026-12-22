from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, Request

from app.audit import log_event
from app.db import mongo_db
from app.security.auth import require_roles
from app.serialization import to_json
from app.services.dashboard import stats

router = APIRouter(prefix="/api", tags=["Administration et tableau de bord"])
admin_only = require_roles("ADMIN")


@router.get("/dashboard", summary="Indicateurs (analyste, admin)")
def dashboard(user: dict = Depends(require_roles("ANALYST", "ADMIN"))):
    return to_json(stats())


@router.get("/admin/users", summary="Liste des comptes")
def users(user: dict = Depends(admin_only)):
    pipeline = [
        {"$lookup": {"from": "wallets", "localField": "_id", "foreignField": "user_id", "as": "w",
                     "pipeline": [{"$project": {"wallet_number": 1, "status": 1, "balance": 1}}]}},
        {"$project": {"_id": 0, "user_code": 1, "full_name": 1, "email": 1, "role": 1, "status": 1,
                      "kyc_level": 1, "failed_login_attempts": 1, "last_login_at": 1,
                      "city": "$address.city", "wallet": {"$first": "$w"}}},
        {"$sort": {"user_code": 1}},
    ]
    return to_json(list(mongo_db().users.aggregate(pipeline)))


def _set_status(code: str, new_status: str, expected: list[str], action: str, user: dict, request: Request):
    db = mongo_db()
    target = db.users.find_one({"user_code": code}, {"_id": 1, "role": 1})
    if target is None:
        raise HTTPException(404, "Compte introuvable")
    if target["_id"] == user["_id"]:
        raise HTTPException(422, "Un administrateur ne peut pas modifier son propre statut")
    update = {"status": new_status}
    if new_status == "ACTIVE":
        update["failed_login_attempts"] = 0
    r = db.users.update_one({"_id": target["_id"], "status": {"$in": expected}}, {"$set": update})
    if r.modified_count != 1:
        raise HTTPException(409, "Statut actuel incompatible avec cette action")
    if new_status == "SUSPENDED":
        db.wallets.update_one({"user_id": target["_id"]},
                              {"$set": {"status": "FROZEN", "updated_at": datetime.now(timezone.utc)}})
    log_event(action, request=request, user=user, details={"user_code": code})
    return {"ok": True}


@router.post("/admin/users/{code}/unlock", summary="Déverrouiller un compte")
def unlock(code: str, request: Request, user: dict = Depends(admin_only)):
    return _set_status(code, "ACTIVE", ["LOCKED"], "USER_UNLOCKED", user, request)


@router.post("/admin/users/{code}/suspend", summary="Suspendre un compte (et geler son portefeuille)")
def suspend(code: str, request: Request, user: dict = Depends(admin_only)):
    return _set_status(code, "SUSPENDED", ["ACTIVE", "LOCKED"], "USER_SUSPENDED", user, request)


@router.get("/admin/audit", summary="Journal d'audit")
def audit(action: str | None = None, limit: int = 100, user: dict = Depends(admin_only)):
    query = {"action": action} if action and action.replace("_", "").isalpha() else {}
    docs = mongo_db().audit_logs.find(query, {"_id": 0}).sort("timestamp", -1).limit(max(1, min(limit, 500)))
    return to_json(list(docs))
