"""Extraction des caractéristiques (features) d'une transaction.

Ce module est PUR : il ne parle à aucune base de données. Il reçoit la transaction,
le profil de l'utilisateur, son historique récent et les signaux du graphe, et calcule
des indicateurs. L'API (via MongoDB + Neo4j) et le générateur de données de test
(en mémoire) utilisent exactement le même code : les scores des données de test sont
donc ceux que produirait l'application réelle.
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from statistics import median

# Le Maroc est en UTC+1 : les dates sont stockées en UTC, l'heure "humaine" est locale.
LOCAL_UTC_OFFSET_HOURS = 1
BASELINE_AMOUNT_MAD = 400.0  # montant de référence quand l'historique est trop court


@dataclass
class TxInput:
    """La transaction à évaluer."""
    user_id: str
    wallet_id: str
    type: str                      # TRANSFER | PAYMENT | TOPUP | WITHDRAWAL
    amount: float
    created_at: datetime           # UTC
    device_id: str
    ip: str
    lat: float
    lng: float
    counterparty_wallet_id: str | None = None
    merchant_id: str | None = None


@dataclass
class PastTx:
    type: str
    amount: float
    created_at: datetime
    lat: float
    lng: float
    device_id: str
    counterparty_wallet_id: str | None
    flagged: bool = False          # la transaction a été signalée (REVIEW ou BLOCK)


@dataclass
class UserProfile:
    known_device_ids: set[str]     # appareils déjà vus AVANT cette transaction
    home_lat: float
    home_lng: float
    account_created_at: datetime


@dataclass
class GraphSignals:
    """Signaux relationnels, calculés dans Neo4j (ou en mémoire par le générateur)."""
    device_user_count: int = 1           # nb d'utilisateurs distincts sur cet appareil
    # nb d'émetteurs distincts ayant alimenté en 24 h le compte qui reçoit l'argent
    # (le bénéficiaire d'un transfert, ou le compte lui-même pour un retrait) : signal "mule"
    counterparty_senders_24h: int = 0
    # nb de transferts depuis un fraudeur confirmé jusqu'au compte (sens de l'argent) ;
    # pour un transfert : 1 si le bénéficiaire est un fraudeur, 1 + sa distance sinon
    hops_to_fraudster: int | None = None
    closes_cycle: bool = False           # le bénéficiaire a déjà renvoyé de l'argent vers l'émetteur (≤ 3 sauts)


@dataclass
class Features:
    amount: float
    amount_ratio: float          # montant / médiane des montants habituels
    local_hour: int
    is_night: bool
    is_new_device: bool
    velocity_10min: int
    velocity_1h: int
    travel_speed_kmh: float      # vitesse implicite depuis la transaction précédente
    travel_distance_km: float
    distance_from_home_km: float
    is_new_counterparty: bool
    account_age_days: float
    graph: GraphSignals = field(default_factory=GraphSignals)
    recent_alert_1h: bool = False  # une opération du même compte a été signalée dans l'heure


def haversine_km(lat1: float, lng1: float, lat2: float, lng2: float) -> float:
    r = 6371.0
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp, dl = p2 - p1, math.radians(lng2 - lng1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * r * math.asin(math.sqrt(a))


def extract_features(tx: TxInput, profile: UserProfile, history: list[PastTx],
                     graph: GraphSignals) -> Features:
    """`history` = transactions passées de l'utilisateur, triées par date croissante."""
    past = [h for h in history if h.created_at < tx.created_at]

    # Référence = médiane des montants habituels du même type d'opération (une recharge
    # de 1 000 MAD n'a rien d'anormal même si les paiements habituels sont de 80 MAD).
    same_type = [h.amount for h in past if h.type == tx.type][-30:]
    any_type = [h.amount for h in past][-30:]
    if len(same_type) >= 3:
        reference = median(same_type)
    elif len(any_type) >= 3:
        reference = median(any_type)
    else:
        reference = BASELINE_AMOUNT_MAD
    amount_ratio = tx.amount / max(reference, 1.0)

    local_hour = (tx.created_at.hour + LOCAL_UTC_OFFSET_HOURS) % 24

    velocity_10min = sum(1 for h in past if tx.created_at - h.created_at <= timedelta(minutes=10))
    velocity_1h = sum(1 for h in past if tx.created_at - h.created_at <= timedelta(hours=1))

    speed, distance = 0.0, 0.0
    if past:
        last = past[-1]
        distance = haversine_km(last.lat, last.lng, tx.lat, tx.lng)
        hours = max((tx.created_at - last.created_at).total_seconds() / 3600, 1 / 60)
        speed = distance / hours

    known_counterparties = {h.counterparty_wallet_id for h in past if h.counterparty_wallet_id}

    return Features(
        amount=tx.amount,
        amount_ratio=round(amount_ratio, 3),
        local_hour=local_hour,
        is_night=0 <= local_hour < 6,
        is_new_device=tx.device_id not in profile.known_device_ids,
        velocity_10min=velocity_10min,
        velocity_1h=velocity_1h,
        travel_speed_kmh=round(speed, 1),
        travel_distance_km=round(distance, 1),
        distance_from_home_km=round(haversine_km(profile.home_lat, profile.home_lng, tx.lat, tx.lng), 1),
        is_new_counterparty=bool(tx.counterparty_wallet_id) and tx.counterparty_wallet_id not in known_counterparties,
        account_age_days=round((tx.created_at - profile.account_created_at).total_seconds() / 86400, 2),
        graph=graph,
        recent_alert_1h=any(h.flagged and tx.created_at - h.created_at <= timedelta(hours=1) for h in past),
    )


# Vecteur numérique pour le modèle d'anomalies (Isolation Forest).
FEATURE_NAMES = [
    "log_amount", "amount_ratio", "hour_sin", "hour_cos", "velocity_1h",
    "log_speed", "log_distance_home", "new_device",
]


def to_vector(f: Features) -> list[float]:
    angle = 2 * math.pi * f.local_hour / 24  # l'heure est cyclique : 23 h est proche de 0 h
    return [
        math.log1p(f.amount),
        min(f.amount_ratio, 50.0),
        math.sin(angle),
        math.cos(angle),
        float(f.velocity_1h),
        math.log1p(f.travel_speed_kmh),
        math.log1p(f.distance_from_home_km),
        1.0 if f.is_new_device else 0.0,
    ]
