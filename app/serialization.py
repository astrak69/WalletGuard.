"""Conversion des documents BSON en JSON pour l'API."""
from __future__ import annotations

from datetime import datetime
from decimal import Decimal

from bson import Decimal128, ObjectId


def to_json(value):
    if isinstance(value, ObjectId):
        return str(value)
    if isinstance(value, Decimal128):
        return str(value.to_decimal())
    if isinstance(value, Decimal):
        return str(value)
    if isinstance(value, datetime):
        return value.isoformat()
    if isinstance(value, dict):
        return {k: to_json(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [to_json(v) for v in value]
    return value


def money(value: Decimal | str | float) -> Decimal128:
    """Montant -> Decimal128 arrondi au centime (jamais de float pour de l'argent)."""
    return Decimal128(Decimal(str(value)).quantize(Decimal("0.01")))


def dec(value: Decimal128) -> Decimal:
    return value.to_decimal()
