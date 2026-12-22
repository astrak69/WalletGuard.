"""Espace client. Aucune route ne prend d'identifiant de portefeuille en paramètre : le
portefeuille est toujours celui de l'utilisateur authentifié (pas d'accès aux données
d'un autre client par simple modification d'URL)."""
from fastapi import APIRouter, Depends, HTTPException, Request

from app.db import mongo_db
from app.geo import CITIES
from app.schemas import OperationIn
from app.security.auth import require_roles
from app.serialization import to_json
from app.services.operations import create_operation

router = APIRouter(prefix="/api/wallet", tags=["Portefeuille (client)"])
client_only = require_roles("CLIENT")


@router.get("", summary="Mon portefeuille")
def my_wallet(user: dict = Depends(client_only)):
    w = mongo_db().wallets.find_one({"user_id": user["_id"]},
                                    {"payment_methods.number_encrypted": 0, "payment_methods.fingerprint": 0})
    if w is None:
        raise HTTPException(404, "Aucun portefeuille")
    return to_json({**w, "owner": user["full_name"], "devices": user.get("devices", []),
                    "home_city": user.get("address", {}).get("city")})


@router.get("/transactions", summary="Mon historique")
def my_transactions(limit: int = 30, user: dict = Depends(client_only)):
    db = mongo_db()
    w = db.wallets.find_one({"user_id": user["_id"]}, {"_id": 1})
    limit = max(1, min(limit, 100))
    # Nom du titulaire de l'autre portefeuille (comme sur un relevé : on voit à qui on a envoyé).
    owner_name = [{"$lookup": {"from": "users", "localField": "user_id", "foreignField": "_id", "as": "o",
                               "pipeline": [{"$project": {"full_name": 1}}]}},
                  {"$project": {"wallet_number": 1, "owner": {"$first": "$o.full_name"}}}]
    pipeline = [
        {"$match": {"$or": [{"wallet_id": w["_id"]},
                            {"counterparty_wallet_id": w["_id"], "status": "COMPLETED"}]}},
        {"$sort": {"created_at": -1}}, {"$limit": limit},
        {"$lookup": {"from": "merchants", "localField": "merchant_id", "foreignField": "_id", "as": "m",
                     "pipeline": [{"$project": {"name": 1}}]}},
        {"$lookup": {"from": "wallets", "localField": "counterparty_wallet_id", "foreignField": "_id", "as": "cw",
                     "pipeline": owner_name}},
        {"$lookup": {"from": "wallets", "localField": "wallet_id", "foreignField": "_id", "as": "sw",
                     "pipeline": owner_name}},
        {"$project": {"_id": 0, "reference": 1, "type": 1, "amount": 1, "status": 1, "created_at": 1,
                      "city": "$context.city", "score": "$fraud.score", "decision": "$fraud.decision",
                      "incoming": {"$eq": ["$counterparty_wallet_id", w["_id"]]},
                      "merchant": {"$first": "$m.name"}, "to_wallet": {"$first": "$cw.wallet_number"},
                      "to_name": {"$first": "$cw.owner"}, "from_wallet": {"$first": "$sw.wallet_number"},
                      "from_name": {"$first": "$sw.owner"}}},
    ]
    return to_json(list(db.transactions.aggregate(pipeline)))


@router.post("/operations", summary="Effectuer une opération (score de fraude en temps réel)")
def new_operation(body: OperationIn, request: Request, user: dict = Depends(client_only)):
    return create_operation(user, op_type=body.type, amount=body.amount, to_wallet_number=body.to_wallet,
                            merchant_code=body.merchant_code, device_id=body.device_id,
                            device_model=body.device_model, city=body.city, request=request)


@router.get("/reference-data", summary="Villes et commerçants (formulaire)")
def reference_data(user: dict = Depends(client_only)):
    merchants = mongo_db().merchants.find({}, {"_id": 0, "merchant_code": 1, "name": 1, "city": 1, "category": 1})
    return {"cities": list(CITIES), "merchants": list(merchants.sort("merchant_code", 1))}
