"""Authentification (JWT) et contrôle d'accès par rôle (RBAC).

- Le jeton JWT (HS256) a une durée de vie courte (30 min) et ne contient que l'identifiant.
- À CHAQUE requête, l'utilisateur est relu en base : un compte suspendu ou verrouillé perd
  l'accès immédiatement, même si son jeton n'a pas expiré, et le rôle utilisé est celui de la
  base (jamais une valeur fournie par le client).
"""
from __future__ import annotations

import uuid
from datetime import datetime, timedelta, timezone

import jwt
from bson import ObjectId
from bson.errors import InvalidId
from fastapi import Depends, HTTPException, Request, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from app.audit import log_event
from app.config import get_settings
from app.db import mongo_db
from app.security.crypto import hash_password, verify_password

bearer = HTTPBearer(auto_error=False)

# Hash factice : vérifié quand l'e-mail est inconnu, pour que la réponse prenne le même temps
# qu'avec un e-mail existant (on ne révèle pas quels comptes existent).
_DUMMY_HASH = hash_password("compte-inexistant")

INVALID_CREDENTIALS = HTTPException(status.HTTP_401_UNAUTHORIZED, "Identifiants invalides")


def create_access_token(user: dict) -> str:
    s = get_settings()
    now = datetime.now(timezone.utc)
    payload = {"sub": str(user["_id"]), "role": user["role"], "iat": now,
               "exp": now + timedelta(minutes=s.jwt_expire_minutes), "jti": uuid.uuid4().hex}
    return jwt.encode(payload, s.jwt_secret, algorithm=s.jwt_algorithm)


def authenticate(email: str, password: str, request: Request, device_id: str | None) -> dict:
    s = get_settings()
    db = mongo_db()
    user = db.users.find_one({"email": email.lower()})

    if user is None:
        verify_password(password, _DUMMY_HASH)
        log_event("LOGIN_FAILED", request=request, email=email, success=False, device_id=device_id,
                  details={"reason": "UNKNOWN_EMAIL"})
        raise INVALID_CREDENTIALS

    if user["status"] != "ACTIVE":
        log_event("LOGIN_FAILED", request=request, user=user, success=False, device_id=device_id,
                  details={"reason": f"ACCOUNT_{user['status']}"})
        raise HTTPException(status.HTTP_403_FORBIDDEN,
                            "Compte verrouillé ou suspendu : contactez le support")

    if not verify_password(password, user["password_hash"]):
        # Incrément atomique côté serveur : pas de lecture-modification-écriture concurrente.
        updated = db.users.find_one_and_update(
            {"_id": user["_id"]}, {"$inc": {"failed_login_attempts": 1}},
            return_document=True, projection={"failed_login_attempts": 1})
        attempts = updated["failed_login_attempts"]
        log_event("LOGIN_FAILED", request=request, user=user, success=False, device_id=device_id,
                  details={"reason": "INVALID_PASSWORD", "attempt": attempts})
        if attempts >= s.max_failed_logins:
            db.users.update_one({"_id": user["_id"], "status": "ACTIVE"}, {"$set": {"status": "LOCKED"}})
            log_event("ACCOUNT_LOCKED", request=request, user=user, device_id=device_id,
                      details={"failed_attempts": attempts, "policy": f"{s.max_failed_logins} échecs consécutifs"})
        raise INVALID_CREDENTIALS

    now = datetime.now(timezone.utc)
    db.users.update_one({"_id": user["_id"]},
                        {"$set": {"failed_login_attempts": 0, "last_login_at": now}})
    known = any(d["device_id"] == device_id for d in user.get("devices", []))
    log_event("LOGIN_SUCCESS", request=request, user=user, device_id=device_id,
              details={"new_device": bool(device_id) and not known})
    return user


def get_current_user(creds: HTTPAuthorizationCredentials | None = Depends(bearer)) -> dict:
    if creds is None:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Authentification requise",
                            headers={"WWW-Authenticate": "Bearer"})
    s = get_settings()
    try:
        payload = jwt.decode(creds.credentials, s.jwt_secret, algorithms=[s.jwt_algorithm],
                             options={"require": ["exp", "sub"]})
        user_id = ObjectId(payload["sub"])
    except (jwt.PyJWTError, InvalidId):
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Jeton invalide ou expiré",
                            headers={"WWW-Authenticate": "Bearer"})
    user = mongo_db().users.find_one({"_id": user_id}, {"password_hash": 0})
    if user is None or user["status"] != "ACTIVE":
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Compte inactif")
    return user


def require_roles(*roles: str):
    """Dépendance FastAPI : refuse (403) tout utilisateur dont le rôle n'est pas autorisé."""
    def checker(user: dict = Depends(get_current_user)) -> dict:
        if user["role"] not in roles:
            raise HTTPException(status.HTTP_403_FORBIDDEN, "Accès refusé pour ce rôle")
        return user
    return checker
