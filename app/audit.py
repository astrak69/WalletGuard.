"""Journal d'audit : chaque accès et chaque action sensible laisse une trace dans audit_logs.
Le journal est en écriture seule pour l'application (aucune route ne le modifie)."""
from __future__ import annotations

from datetime import datetime, timezone

from fastapi import Request
from pymongo.client_session import ClientSession

from app.db import mongo_db


def client_ip(request: Request | None) -> str:
    if request is None or request.client is None:
        return "0.0.0.0"
    return request.client.host


def log_event(action: str, *, request: Request | None = None, user: dict | None = None,
              success: bool = True, email: str | None = None, device_id: str | None = None,
              details: dict | None = None, session: ClientSession | None = None) -> None:
    mongo_db().audit_logs.insert_one({
        "user_id": user["_id"] if user else None,
        "email": email or (user["email"] if user else ""),
        "role": user["role"] if user else None,
        "action": action,
        "success": success,
        "ip": client_ip(request),
        "device_id": device_id,
        "details": details or {},
        "timestamp": datetime.now(timezone.utc),
    }, session=session)
