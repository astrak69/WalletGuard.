"""Schémas des requêtes entrantes (Pydantic).

Première ligne de défense contre l'injection NoSQL : chaque champ a un type et un format
stricts. Un objet comme {"$ne": null} à la place d'un e-mail est refusé (422) avant même
d'atteindre MongoDB, et extra="forbid" refuse tout champ inattendu.
"""
from __future__ import annotations

from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, ConfigDict, EmailStr, Field, model_validator

from app.geo import CITIES

City = Literal[tuple(CITIES)]  # type: ignore[valid-type]
DEVICE_ID = r"^[A-Za-z0-9-]{3,40}$"


class StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class LoginIn(StrictModel):
    email: EmailStr
    password: str = Field(min_length=1, max_length=128)
    device_id: str | None = Field(default=None, pattern=DEVICE_ID)


class OperationIn(StrictModel):
    type: Literal["TRANSFER", "PAYMENT", "TOPUP", "WITHDRAWAL"]
    amount: Decimal = Field(gt=0, le=Decimal("100000"), max_digits=9, decimal_places=2)
    to_wallet: str | None = Field(default=None, pattern=r"^MW-\d{6}$")
    merchant_code: str | None = Field(default=None, pattern=r"^MER-\d{3}$")
    device_id: str = Field(pattern=DEVICE_ID)
    device_model: str = Field(default="Appareil inconnu", max_length=60)
    city: City

    @model_validator(mode="after")
    def counterpart_required(self):
        if self.type == "TRANSFER" and not self.to_wallet:
            raise ValueError("to_wallet est obligatoire pour un transfert")
        if self.type == "PAYMENT" and not self.merchant_code:
            raise ValueError("merchant_code est obligatoire pour un paiement")
        return self


class NoteIn(StrictModel):
    text: str = Field(min_length=3, max_length=1000)


class ResolveIn(StrictModel):
    resolution: Literal["CONFIRMED_FRAUD", "FALSE_POSITIVE"]
    comment: str = Field(min_length=3, max_length=1000)
    freeze_wallet: bool = False
