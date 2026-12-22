"""Générateur des données de test (MongoDB + Neo4j) du portefeuille mobile.

Usage :  .venv\\Scripts\\python -m generator.generate_test_data

Produit, à partir d'UNE seule simulation :
  - mongo/donnees_test.js        : collections, validateurs, index et documents (mongosh)
  - neo4j/donnees_test.cypher    : la projection graphe des mêmes données (cypher-shell)
  - app/fraud/model/iforest.joblib : le modèle d'anomalies entraîné
  - generator/evaluation.json    : performance du moteur face à la vérité terrain

Principe : on simule l'activité d'un portefeuille mobile du 1er novembre au 21 décembre 2026
(clients normaux + scénarios de fraude réalistes injectés), puis on rejoue chaque transaction
dans l'ordre chronologique à travers le VRAI moteur de score (app.fraud). Les scores stockés
sont donc exactement ceux que l'application aurait produits.
"""
from __future__ import annotations

import json
import math
import random
import sys
from collections import defaultdict, deque
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import joblib  # noqa: E402

from app.fraud.engine import AnomalyModel, MODEL_PATH, evaluate, train_anomaly_model  # noqa: E402
from app.geo import CITIES  # noqa: E402
from app.fraud.features import GraphSignals, PastTx, TxInput, UserProfile, extract_features  # noqa: E402
from app.security.crypto import encrypt_field, fingerprint, hash_password  # noqa: E402
from generator.schemas import INDEXES, VALIDATORS  # noqa: E402

SEED = 2026
rng = random.Random(SEED)
UTC = timezone.utc
DEMO_PASSWORD = "Wallet@2026"   # mot de passe de tous les comptes de démonstration

PERIOD_START = datetime(2026, 11, 1, tzinfo=UTC)
TRAINING_END = datetime(2026, 12, 10, tzinfo=UTC)   # le modèle apprend sur l'historique avant cette date
RESOLUTION_CUTOFF = datetime(2026, 12, 19, tzinfo=UTC)  # dossiers plus récents : encore en cours
NOW = datetime(2026, 12, 21, 9, 0, tzinfo=UTC)

HOME_CITIES = ["Casablanca", "Rabat", "Marrakech", "Fès", "Tanger", "Agadir", "Meknès", "Kénitra"]

FIRST_NAMES = ["Amine", "Salma", "Youssef", "Hajar", "Mehdi", "Kawtar", "Anas", "Ghita", "Othmane",
               "Meryem", "Ayoub", "Zineb", "Hamza", "Imane", "Reda", "Sara", "Ilyas", "Nisrine",
               "Bilal", "Houda", "Karim", "Loubna", "Soufiane", "Asmae", "Adil", "Fatima", "Nabil"]
LAST_NAMES = ["Alaoui", "Bennani", "Cherkaoui", "El Fassi", "Berrada", "Tazi", "Idrissi", "Lahlou",
              "Benjelloun", "Chraibi", "Kettani", "Ouazzani", "Sefrioui", "Bouzid", "El Amrani",
              "Naciri", "Haddad", "Ziani", "Mansouri", "Rami", "Belkadi", "Skalli", "Fikri",
              "Amrani", "Lamrani", "Saadi", "Guessous"]
PHONE_MODELS = [("Samsung Galaxy A54", "Android 14"), ("iPhone 13", "iOS 18"), ("Xiaomi Redmi Note 13", "Android 14"),
                ("Oppo A78", "Android 13"), ("iPhone 15", "iOS 18"), ("Samsung Galaxy S23", "Android 15"),
                ("Infinix Hot 40", "Android 13"), ("Huawei Nova 11", "EMUI 13")]

MERCHANTS = [
    ("Épicerie Al Baraka", "GROCERY", "Casablanca"), ("Café Atlas", "RESTAURANT", "Casablanca"),
    ("Électro Maarif", "ELECTRONICS", "Casablanca"), ("Station Ain Sebaa", "FUEL", "Casablanca"),
    ("Pharmacie Agdal", "PHARMACY", "Rabat"), ("Supérette Hassan", "GROCERY", "Rabat"),
    ("Recharge Télécom Rabat", "TELECOM", "Rabat"), ("Riad Gourmand", "RESTAURANT", "Marrakech"),
    ("Souk Mode Guéliz", "CLOTHING", "Marrakech"), ("Pharmacie Fès Médina", "PHARMACY", "Fès"),
    ("Taxi Fès Express", "TRANSPORT", "Fès"), ("Marché Tanger Ville", "GROCERY", "Tanger"),
    ("Agence Voyage Détroit", "TRAVEL", "Tanger"), ("Café Souss", "RESTAURANT", "Agadir"),
    ("Station Agadir Bay", "FUEL", "Agadir"), ("Régie Eau Électricité Meknès", "UTILITIES", "Meknès"),
    ("Épicerie Kénitra Centre", "GROCERY", "Kénitra"), ("Boutique Sahara", "CLOTHING", "Laâyoune"),
    ("Électro Oriental", "ELECTRONICS", "Oujda"), ("Bus Atlas Voyages", "TRANSPORT", "Marrakech"),
]


# --------------------------------------------------------------------------------------
# Identifiants et utilitaires
# --------------------------------------------------------------------------------------
_oid_counter = 0


def new_oid(ts: datetime) -> str:
    """ObjectId déterministe : 4 octets d'horodatage (comme un vrai ObjectId) + compteur."""
    global _oid_counter
    _oid_counter += 1
    return f"{int(ts.timestamp()):08x}{_oid_counter:016x}"


class Oid(str):
    """Marqueur : chaîne à émettre en ObjectId(...)."""


def oid(ts: datetime) -> Oid:
    return Oid(new_oid(ts))


def jitter(lat: float, lng: float, spread: float = 0.03) -> tuple[float, float]:
    return round(lat + rng.uniform(-spread, spread), 5), round(lng + rng.uniform(-spread, spread), 5)


def point(lat: float, lng: float) -> dict:
    return {"type": "Point", "coordinates": [lng, lat]}  # GeoJSON : [longitude, latitude]


def money(x: float) -> Decimal:
    return Decimal(f"{x:.2f}")


def local(day: datetime, hour: int, minute: int = 0) -> datetime:
    """Construit une date UTC à partir d'une heure locale marocaine (UTC+1)."""
    return day.replace(hour=0, minute=0, second=0, microsecond=0) + timedelta(hours=hour - 1, minutes=minute)


def luhn_card(prefix: str = "4000") -> str:
    digits = [int(c) for c in prefix] + [rng.randint(0, 9) for _ in range(15 - len(prefix))]
    total = 0
    for i, d in enumerate(reversed(digits)):
        if i % 2 == 0:
            d *= 2
            d = d - 9 if d > 9 else d
        total += d
    return "".join(map(str, digits)) + str((10 - total % 10) % 10)


def moroccan_ip() -> str:
    return f"{rng.choice(['105.66', '105.154', '41.140', '41.248', '196.64', '160.177'])}.{rng.randint(1, 254)}.{rng.randint(1, 254)}"


# --------------------------------------------------------------------------------------
# Modèle de simulation
# --------------------------------------------------------------------------------------
@dataclass
class SimUser:
    key: str
    doc: dict
    home_city: str = ""
    devices: list[dict] = field(default_factory=list)
    ip: str = ""
    wallet: dict | None = None
    typical: float = 200.0


@dataclass
class SimTx:
    user: SimUser
    type: str
    amount: float
    at: datetime
    city: str
    device_id: str
    ip: str
    counterparty: SimUser | None = None
    merchant: dict | None = None
    truth: str | None = None        # vérité terrain (scénario de fraude) — jamais stockée en base
    lat: float = 0.0
    lng: float = 0.0
    doc: dict | None = None


users: dict[str, SimUser] = {}
merchants: list[dict] = []
txs: list[SimTx] = []
audit: list[dict] = []


def make_user(key: str, role: str, code: str, name: str, created: datetime, city: str | None,
              status: str = "ACTIVE", kyc: int = 2) -> SimUser:
    first, last = name.split(" ", 1)
    email_local = f"{first}.{last}".lower().replace(" ", "").replace("é", "e")
    domain = "walletguard.ma" if role != "CLIENT" else rng.choice(["gmail.com", "outlook.com", "menara.ma"])
    doc = {
        "_id": oid(created), "user_code": code, "full_name": name,
        "email": f"{email_local}@{domain}",
        "phone": f"+2126{rng.randint(10_000_000, 99_999_999)}",
        "password_hash": hash_password(DEMO_PASSWORD),
        "role": role, "status": status, "failed_login_attempts": 0, "kyc_level": kyc,
        "created_at": created, "last_login_at": None, "devices": [],
    }
    u = SimUser(key, doc, home_city=city or "Casablanca")
    if city:
        lat, lng = CITIES[city]
        doc["address"] = {"city": city, "country": "MA"}
        doc["home_location"] = point(*jitter(lat, lng, 0.02))
    users[key] = u
    return u


def add_device(u: SimUser, device_id: str, first_seen: datetime, model: tuple[str, str] | None = None,
               trusted: bool = True) -> str:
    model = model or rng.choice(PHONE_MODELS)
    u.devices.append({"device_id": device_id, "model": model[0], "os": model[1],
                      "first_seen": first_seen, "last_seen": first_seen, "trusted": trusted})
    return device_id


def make_wallet(u: SimUser, n: int, created: datetime, shared_card: str | None = None) -> None:
    card = shared_card or luhn_card()
    methods = [{"type": "CARD", "label": "Carte bancaire", "number_encrypted": encrypt_field(card),
                "last4": card[-4:], "fingerprint": fingerprint(card), "added_at": created}]
    if rng.random() < 0.4:
        rib = "".join(str(rng.randint(0, 9)) for _ in range(24))
        methods.append({"type": "BANK_ACCOUNT", "label": "Compte bancaire (RIB)",
                        "number_encrypted": encrypt_field(rib), "last4": rib[-4:],
                        "fingerprint": fingerprint(rib), "added_at": created + timedelta(days=3)})
    u.wallet = {
        "_id": oid(created), "wallet_number": f"MW-{n:06d}", "user_id": u.doc["_id"],
        "balance": Decimal("0"), "currency": "MAD", "status": "ACTIVE",
        "limits": {"daily": money(20000 if u.doc["kyc_level"] >= 2 else 5000),
                   "per_transaction": money(10000 if u.doc["kyc_level"] >= 2 else 3000)},
        "payment_methods": methods, "created_at": created, "updated_at": created,
    }


def tx(u: SimUser, type_: str, amount: float, at: datetime, city: str, device: str | None = None,
       ip: str | None = None, counterparty: SimUser | None = None, merchant: dict | None = None,
       truth: str | None = None) -> SimTx:
    lat, lng = jitter(*CITIES[city])
    t = SimTx(u, type_, round(amount, 2), at, city, device or u.devices[0]["device_id"], ip or u.ip,
              counterparty, merchant, truth, lat, lng)
    txs.append(t)
    return t


def log(u: SimUser | None, action: str, at: datetime, success: bool = True, ip: str | None = None,
        device: str | None = None, details: dict | None = None, email: str | None = None) -> None:
    audit.append({
        "_id": oid(at), "user_id": u.doc["_id"] if u else None,
        "email": email or (u.doc["email"] if u else ""), "role": u.doc["role"] if u else None,
        "action": action, "success": success, "ip": ip or (u.ip if u else "0.0.0.0"),
        "device_id": device, "details": details or {}, "timestamp": at,
    })


# --------------------------------------------------------------------------------------
# 1. Population : personnel, clients normaux, comptes frauduleux, commerçants
# --------------------------------------------------------------------------------------
def build_population() -> None:
    staff = [("ANALYST", "ANA-001", "Imane El Idrissi"), ("ANALYST", "ANA-002", "Youssef Benali"),
             ("ANALYST", "ANA-003", "Khadija Ouazzani"), ("ADMIN", "ADM-001", "Omar Tazi"),
             ("ADMIN", "ADM-002", "Sara Lahlou")]
    for role, code, name in staff:
        u = make_user(code, role, code, name, datetime(2025, 9, 1, 8, tzinfo=UTC), None, kyc=3)
        u.ip = "10.20.0." + str(rng.randint(10, 60))  # réseau interne de l'entreprise
        add_device(u, f"WS-{code}", u.doc["created_at"], ("Poste de travail", "Windows 11"))

    names = rng.sample([f"{f} {l}" for f in FIRST_NAMES for l in LAST_NAMES], 40)
    n = 0

    def client(key: str, created: datetime, city: str, typical: float, kyc: int = 2) -> SimUser:
        nonlocal n
        n += 1
        u = make_user(key, "CLIENT", f"CLI-{n:03d}", names[n], created, city, kyc=kyc)
        u.ip, u.typical = moroccan_ip(), typical
        add_device(u, f"DEV-{u.doc['_id'][-6:].upper()}", created)
        if rng.random() < 0.3:
            add_device(u, f"DEV-{u.doc['_id'][-6:].upper()}B", created + timedelta(days=rng.randint(10, 200)))
        make_wallet(u, n, created)
        return u

    # 17 clients au comportement normal
    for i in range(17):
        created = datetime(2025, rng.randint(1, 12), rng.randint(1, 28), 10, tzinfo=UTC)
        client(f"N{i}", created, rng.choice(HOME_CITIES), rng.choice([80, 120, 150, 200, 250, 350, 500, 650]))

    # Comptes impliqués dans la fraude
    client("F0", datetime(2026, 10, 1, 9, tzinfo=UTC), "Casablanca", 300, kyc=1)  # fraudeur confirmé en novembre
    client("F1", datetime(2026, 10, 3, 9, tzinfo=UTC), "Casablanca", 300, kyc=1)  # complice de F0
    client("M1", datetime(2026, 12, 1, 11, tzinfo=UTC), "Fès", 200, kyc=1)        # compte mule
    for k in ("L1", "L2", "L3"):                                                    # boucle de blanchiment
        client(k, datetime(2026, 11, rng.randint(2, 6), 12, tzinfo=UTC), "Tanger", 250, kyc=1)
    ring_card = luhn_card("5100")
    for i, k in enumerate(("R1", "R2", "R3", "R4")):                               # réseau d'appareil partagé
        u = client(k, datetime(2026, 12, 14, 9 + i, tzinfo=UTC), "Casablanca", 300, kyc=1)
        u.devices = []
        add_device(u, "DEV-RING-X9", u.doc["created_at"], ("Samsung Galaxy A14", "Android 13"))
        if i < 2:  # même carte bancaire enregistrée sur deux portefeuilles
            make_wallet(u, int(u.doc["user_code"][-3:]), u.doc["created_at"], shared_card=ring_card)

    for i, (name, cat, city) in enumerate(MERCHANTS, 1):
        lat, lng = jitter(*CITIES[city], 0.02)
        merchants.append({"_id": oid(datetime(2025, 6, 1, tzinfo=UTC)), "merchant_code": f"MER-{i:03d}",
                          "name": name, "category": cat, "city": city, "location": point(lat, lng)})


def merchants_in(city: str) -> list[dict]:
    return [m for m in merchants if m["city"] == city] or merchants


# --------------------------------------------------------------------------------------
# 2. Activité normale
# --------------------------------------------------------------------------------------
def build_normal_activity() -> None:
    normals = [u for k, u in users.items() if k.startswith("N")]
    for u in normals:
        contacts = rng.sample([c for c in normals if c is not u], 3)
        days = sorted(rng.sample(range(0, 49), rng.randint(9, 14)))
        for d in days:
            day = PERIOD_START + timedelta(days=d)
            city = u.home_city if rng.random() > 0.1 else rng.choice([c for c in HOME_CITIES if c != u.home_city])
            hour = rng.choice([9, 10, 12, 13, 14, 17, 18, 19, 20, 21])
            for j in range(rng.choice([1, 1, 1, 2, 2, 3])):
                at = local(day, hour, rng.randint(0, 59)) + timedelta(hours=2 * j)
                device = u.devices[0]["device_id"] if len(u.devices) == 1 or rng.random() < 0.85 or \
                    u.devices[1]["first_seen"] > at else u.devices[1]["device_id"]
                kind = rng.choices(["PAYMENT", "TRANSFER", "TOPUP", "WITHDRAWAL"], [50, 25, 15, 10])[0]
                if kind == "PAYMENT":
                    tx(u, kind, rng.lognormvariate(math.log(u.typical), 0.45), at, city, device,
                       merchant=rng.choice(merchants_in(city)))
                elif kind == "TRANSFER":
                    tx(u, kind, rng.lognormvariate(math.log(u.typical * 1.2), 0.5), at, city, device,
                       counterparty=rng.choice(contacts))
                elif kind == "TOPUP":
                    tx(u, kind, rng.choice([200, 300, 500, 1000]) * (2 if u.typical > 300 else 1), at, city, device)
                else:
                    tx(u, kind, rng.choice([200, 300, 500]) * (2 if u.typical > 300 else 1), at, city, device)
        # quelques connexions réussies dans le journal
        for d in rng.sample(days, min(3, len(days))):
            log(u, "LOGIN_SUCCESS", local(PERIOD_START + timedelta(days=d), 8, rng.randint(0, 59)),
                device=u.devices[0]["device_id"])


# --------------------------------------------------------------------------------------
# 3. Scénarios de fraude (vérité terrain connue)
# --------------------------------------------------------------------------------------
def build_fraud_scenarios() -> None:
    u = users
    dec = lambda d: datetime(2026, 12, d, tzinfo=UTC)  # noqa: E731
    nov = lambda d: datetime(2026, 11, d, tzinfo=UTC)  # noqa: E731

    # S0 — Fraudeur historique F0 : activité en novembre, confirmé et suspendu le 20/11.
    for d, amt in ((8, 300), (11, 450), (14, 9000)):
        tx(u["F0"], "TOPUP" if amt < 1000 else "TRANSFER", amt, local(nov(d), 15), "Casablanca",
           counterparty=u["F1"] if amt >= 1000 else None, truth="FRAUD_HISTORY" if amt >= 1000 else None)
    tx(u["F1"], "TOPUP", 300, local(nov(9), 11), "Casablanca")
    tx(u["F1"], "WITHDRAWAL", 8500, local(nov(15), 10), "Casablanca", truth="FRAUD_HISTORY")

    # S1 — Prise de contrôle de compte (account takeover) de la nuit du 19/12.
    victim, attacker_ip, ato_dev = u["N4"], "185.220.101.47", "DEV-ATO-7731"
    for m in range(4):
        log(victim, "LOGIN_FAILED", local(dec(19), 2, 20 + 2 * m), success=False, ip=attacker_ip,
            device=ato_dev, details={"reason": "INVALID_PASSWORD"})
    log(victim, "LOGIN_SUCCESS", local(dec(19), 2, 29), ip=attacker_ip, device=ato_dev,
        details={"new_device": True})
    tx(victim, "TRANSFER", 7500, local(dec(19), 2, 34), "Oujda", ato_dev, attacker_ip, counterparty=u["M1"],
       truth="ACCOUNT_TAKEOVER")
    tx(victim, "TRANSFER", 4000, local(dec(19), 2, 37), "Oujda", ato_dev, attacker_ip, counterparty=u["M1"],
       truth="ACCOUNT_TAKEOVER")

    # S2 — Voyage impossible : Casablanca puis Laâyoune (≈ 1 000 km) en 20 minutes.
    traveller = u["N7"]
    tx(traveller, "PAYMENT", 220, local(dec(17), 14, 5), traveller.home_city,
       merchant=merchants_in(traveller.home_city)[0])
    tx(traveller, "PAYMENT", 1800, local(dec(17), 14, 25), "Laâyoune", "DEV-CLONE-4410", "102.50.12.9",
       merchant=merchants_in("Laâyoune")[0], truth="IMPOSSIBLE_TRAVEL")

    # S3 — Téléphone volé : rafale de 7 paiements en 8 minutes avec l'appareil du client.
    stolen = u["N10"]
    for i in range(7):
        tx(stolen, "PAYMENT", rng.choice([350, 480, 620, 790, 900]), local(dec(18), 22, 10 + i), stolen.home_city,
           merchant=rng.choice(merchants_in(stolen.home_city)), truth="STOLEN_PHONE")

    # S4 — Réseau d'appareil partagé : 4 comptes récents sur le même téléphone, rechargés
    #      puis vidés vers F1 (complice du fraudeur confirmé F0).
    for i, k in enumerate(("R1", "R2", "R3", "R4")):
        day = dec(15 + i // 2)
        tx(u[k], "TOPUP", 2500, local(day, 10 + i, 5), "Casablanca", truth="SHARED_DEVICE_RING")
        tx(u[k], "TRANSFER", 2400, local(day, 10 + i, 40), "Casablanca", counterparty=u["F1"],
           truth="SHARED_DEVICE_RING")

    # S5 — Compte mule M1 : 6 victimes d'une fausse annonce lui envoient de l'argent le 16/12,
    #      puis retrait en espèces le soir même.
    mule = u["M1"]
    tx(mule, "TOPUP", 200, local(dec(3), 12), "Fès")
    tx(mule, "PAYMENT", 150, local(dec(6), 13), "Fès", merchant=merchants_in("Fès")[0])
    tx(mule, "PAYMENT", 90, local(dec(9), 18), "Fès", merchant=merchants_in("Fès")[1])
    for i, k in enumerate(("N0", "N3", "N5", "N9", "N12", "N14")):
        victim_u = u[k]
        tx(victim_u, "TRANSFER", rng.choice([650, 800, 950, 1200, 1500]), local(dec(16), 11 + i, 15),
           victim_u.home_city, counterparty=mule, truth="SCAM_TO_MULE")
    tx(mule, "WITHDRAWAL", 5600, local(dec(16), 20, 30), "Fès", truth="MULE_CASH_OUT")

    # S6 — Boucle de blanchiment L1 -> L2 -> L3 -> L1, deux tours.
    for d in (12, 13):
        tx(u["L1"], "TOPUP", 5000, local(dec(d), 9), "Tanger")
        tx(u["L1"], "TRANSFER", 4900, local(dec(d), 10), "Tanger", counterparty=u["L2"], truth="LAUNDERING_CYCLE")
        tx(u["L2"], "TRANSFER", 4850, local(dec(d), 10, 40), "Tanger", counterparty=u["L3"], truth="LAUNDERING_CYCLE")
        tx(u["L3"], "TRANSFER", 4800, local(dec(d), 11, 20), "Tanger", counterparty=u["L1"], truth="LAUNDERING_CYCLE")
    for k in ("L1", "L2", "L3"):
        tx(u[k], "PAYMENT", 120, local(nov(20), 13), "Tanger", merchant=merchants_in("Tanger")[0])
        tx(u[k], "PAYMENT", 260, local(nov(27), 18), "Tanger", merchant=merchants_in("Tanger")[1])

    # S7 — Faux positif : achat de billets d'avion la nuit, depuis un nouveau téléphone.
    fp = u["N15"]
    tx(fp, "PAYMENT", 4500, local(dec(14), 23, 40), fp.home_city, "DEV-NEWPHONE-2201",
       merchant=next(m for m in merchants if m["category"] == "TRAVEL"))  # achat en ligne

    # S8 — Force brute : 5 échecs de connexion puis verrouillage du compte N6.
    brute = u["N6"]
    for m in range(5):
        log(brute, "LOGIN_FAILED", local(dec(20), 3, 2 + m), success=False, ip="45.141.84.12",
            details={"reason": "INVALID_PASSWORD"})
    log(brute, "ACCOUNT_LOCKED", local(dec(20), 3, 7), ip="45.141.84.12",
        details={"failed_attempts": 5, "policy": "5 échecs consécutifs"})
    brute.doc["status"], brute.doc["failed_login_attempts"] = "LOCKED", 5


# --------------------------------------------------------------------------------------
# 4. Rejeu chronologique à travers le moteur de score
# --------------------------------------------------------------------------------------
class GraphState:
    """Équivalent en mémoire des requêtes Neo4j utilisées par l'API."""

    def __init__(self) -> None:
        self.device_users: dict[str, list[tuple[datetime, str]]] = defaultdict(list)
        self.out_edges: dict[str, list[tuple[datetime, str]]] = defaultdict(list)
        self.in_edges: dict[str, list[tuple[datetime, str]]] = defaultdict(list)
        self.amount_edges: dict[str, list[tuple[datetime, str, float]]] = defaultdict(list)
        self.flagged: dict[str, datetime] = {}  # wallet -> date de confirmation de fraude

    def signals(self, t: SimTx) -> GraphSignals:
        w = t.user.wallet["_id"]
        users_on_device = {uid for at, uid in self.device_users[t.device_id] if at <= t.at} | {t.user.key}

        target = t.counterparty.wallet["_id"] if t.type == "TRANSFER" else w if t.type == "WITHDRAWAL" else None
        senders = set()
        if target:
            senders = {src for at, src in self.in_edges[target] if t.at - at <= timedelta(hours=24)}
            if t.type == "TRANSFER":
                senders.add(w)

        flagged = {fw for fw, since in self.flagged.items() if since <= t.at}
        hops = self._hops(w, flagged)
        if t.type == "TRANSFER":
            c = t.counterparty.wallet["_id"]
            via = 1 if c in flagged else (1 + h if (h := self._hops(c, flagged)) is not None else None)
            hops = min(x for x in (hops, via) if x is not None) if (hops or via) else hops
        closes_cycle = t.type == "TRANSFER" and self._path_exists(t.counterparty.wallet["_id"], w, t.at, t.amount)
        return GraphSignals(len(users_on_device), len(senders) if target else 0,
                            hops if hops is not None and hops <= 3 else None, closes_cycle)

    def _hops(self, start: str, flagged: set[str], max_depth: int = 3) -> int | None:
        """Nb de transferts d'une chaîne fraudeur -> ... -> start (on remonte le sens de l'argent)."""
        if start in flagged:
            return 0
        seen, queue = {start}, deque([(start, 0)])
        while queue:
            node, d = queue.popleft()
            if d == max_depth:
                continue
            for _, nxt in self.in_edges[node]:
                if nxt in flagged:
                    return d + 1
                if nxt not in seen:
                    seen.add(nxt)
                    queue.append((nxt, d + 1))
        return None

    def _path_exists(self, src: str, dst: str, now: datetime, amount: float, max_len: int = 3) -> bool:
        """Chemin orienté src -> ... -> dst de 2 à `max_len` transferts, sur 7 jours, de montants
        comparables (≥ 50 % du montant courant). Un remboursement direct B -> A n'est PAS un
        cycle suspect : il faut au moins un intermédiaire."""
        frontier = {src}
        for depth in range(1, max_len + 1):
            frontier = {n for f in frontier for at, n, amt in self.amount_edges[f]
                        if now - at <= timedelta(days=7) and amt >= 0.5 * amount}
            if depth >= 2 and dst in frontier:
                return True
        return False

    def record(self, t: SimTx) -> None:
        if t.type == "TRANSFER":
            a, b = t.user.wallet["_id"], t.counterparty.wallet["_id"]
            self.out_edges[a].append((t.at, b))
            self.in_edges[b].append((t.at, a))
            self.amount_edges[a].append((t.at, b, t.amount))


def score_all() -> dict:
    txs.sort(key=lambda t: t.at)
    graph = GraphState()
    for u in users.values():
        for d in u.devices:
            graph.device_users[d["device_id"]].append((d["first_seen"], u.key))
    graph.flagged[users["F0"].wallet["_id"]] = datetime(2026, 11, 20, tzinfo=UTC)

    history: dict[str, list[PastTx]] = defaultdict(list)
    known_devices = {k: {d["device_id"] for d in u.devices} for k, u in users.items()}

    feats = []
    for t in txs:
        u = t.user
        home = u.doc["home_location"]["coordinates"]
        profile = UserProfile({d for d in known_devices[u.key]
                               if next((x["first_seen"] for x in u.devices if x["device_id"] == d), t.at) <= t.at},
                              home[1], home[0], u.doc["created_at"])
        tin = TxInput(u.key, u.wallet["_id"], t.type, t.amount, t.at, t.device_id, t.ip, t.lat, t.lng,
                      t.counterparty.key if t.counterparty else None, t.merchant["_id"] if t.merchant else None)
        f = extract_features(tin, profile, history[u.key], graph.signals(t))
        feats.append(f)
        history[u.key].append(PastTx(t.type, t.amount, t.at, t.lat, t.lng, t.device_id, tin.counterparty_wallet_id))
        if t.device_id not in known_devices[u.key]:
            known_devices[u.key].add(t.device_id)
            add_device(u, t.device_id, t.at, trusted=False)
            graph.device_users[t.device_id].append((t.at, u.key))
        graph.record(t)

    # Entraînement du modèle d'anomalies sur l'historique antérieur au 10/12.
    train = [f for f, t in zip(feats, txs) if t.at < TRAINING_END]
    bundle = train_anomaly_model(train, version="iforest-2026.12.10")
    MODEL_PATH.parent.mkdir(parents=True, exist_ok=True)
    joblib.dump(bundle, MODEL_PATH)
    model = AnomalyModel(bundle)

    # Deuxième passe, chronologique : la décision de chaque opération alimente l'historique
    # (règle RECENT_ALERT), exactement comme dans l'API où transactions.fraud.decision est lu.
    alerts: dict[str, list[datetime]] = defaultdict(list)
    results = []
    for f, t in zip(feats, txs):
        f.recent_alert_1h = any(t.at - at <= timedelta(hours=1) for at in alerts[t.user.key])
        res = evaluate(f, t.type, model)
        if res.decision != "APPROVE":
            alerts[t.user.key].append(t.at)
        results.append(res)
    return {"features": feats, "results": results, "model": bundle}


# --------------------------------------------------------------------------------------
# 5. Documents finaux : transactions, dossiers de fraude, soldes, journal
# --------------------------------------------------------------------------------------
ANALYST_NOTES_FRAUD = [
    "Client joint par téléphone : il ne reconnaît pas l'opération.",
    "Appareil et localisation incohérents avec l'historique du client. Fraude confirmée.",
    "Lien établi avec un réseau déjà identifié (graphe). Fraude confirmée.",
]
ANALYST_NOTES_FP = [
    "Client joint par téléphone : opération légitime confirmée (achat prévu).",
    "Changement de téléphone déclaré par le client. Faux positif.",
]


def build_documents(scored: dict) -> dict:
    analysts = [u for u in users.values() if u.doc["role"] == "ANALYST"]
    admin = users["ADM-001"]
    tx_docs, cases = [], []
    balances = defaultdict(Decimal)
    lowest = defaultdict(Decimal)  # point le plus bas du solde cumulé (sans solde d'ouverture)
    eval_rows = []

    for i, (t, res) in enumerate(zip(txs, scored["results"]), 1):
        status = {"APPROVE": "COMPLETED", "REVIEW": "PENDING_REVIEW", "BLOCK": "BLOCKED"}[res.decision]
        fraud_doc = res.to_document(evaluated_at=t.at)
        d = {
            "_id": oid(t.at), "reference": f"TX-{i:08d}", "type": t.type,
            "user_id": t.user.doc["_id"], "wallet_id": t.user.wallet["_id"],
            "counterparty_wallet_id": t.counterparty.wallet["_id"] if t.counterparty else None,
            "merchant_id": t.merchant["_id"] if t.merchant else None,
            "amount": money(t.amount), "currency": "MAD", "status": status,
            "context": {"device_id": t.device_id, "ip": t.ip, "channel": "APP",
                        "location": point(t.lat, t.lng), "city": t.city},
            "fraud": fraud_doc, "created_at": t.at,
        }
        t.doc = d

        if res.decision != "APPROVE":
            opened = t.at
            prio = "HIGH" if res.decision == "BLOCK" else "MEDIUM" if res.score >= 55 else "LOW"
            analyst = analysts[len(cases) % len(analysts)]
            case = {
                "_id": oid(opened), "case_number": f"FC-{len(cases) + 1:04d}", "transaction_id": d["_id"],
                "user_id": t.user.doc["_id"], "wallet_id": t.user.wallet["_id"], "score": res.score,
                "reason_codes": [r.code for r in res.reasons], "status": "OPEN", "priority": prio,
                "assigned_to": None, "opened_at": opened, "resolved_at": None,
                "notes": [{"author_id": None, "action": "OPENED",
                           "text": f"Dossier ouvert automatiquement (score {res.score}, décision {res.decision}).",
                           "created_at": opened}],
            }
            if opened < RESOLUTION_CUTOFF or rng.random() < 0.4:
                assigned_at = opened + timedelta(minutes=rng.randint(10, 90))
                case["assigned_to"], case["status"] = analyst.doc["_id"], "IN_REVIEW"
                case["notes"].append({"author_id": analyst.doc["_id"], "action": "ASSIGNED",
                                      "text": f"Pris en charge par {analyst.doc['full_name']}.",
                                      "created_at": assigned_at})
                log(analyst, "CASE_ASSIGNED", assigned_at, details={"case_number": case["case_number"]})
            if opened < RESOLUTION_CUTOFF:
                resolved_at = opened + timedelta(hours=rng.randint(2, 20))
                is_fraud = t.truth is not None
                case["status"] = "CONFIRMED_FRAUD" if is_fraud else "FALSE_POSITIVE"
                case["resolved_at"] = resolved_at
                case["notes"].append({"author_id": analyst.doc["_id"], "action": case["status"],
                                      "text": rng.choice(ANALYST_NOTES_FRAUD if is_fraud else ANALYST_NOTES_FP),
                                      "created_at": resolved_at})
                log(analyst, "CASE_RESOLVED", resolved_at,
                    details={"case_number": case["case_number"], "resolution": case["status"]})
                fraud_doc["label"] = case["status"]
                d["status"] = "REJECTED" if is_fraud else "COMPLETED"
            cases.append(case)

        # Les mouvements d'argent ne concernent que les opérations exécutées.
        if d["status"] == "COMPLETED":
            amt, w = d["amount"], t.user.wallet["_id"]
            if t.type == "TOPUP":
                balances[w] += amt
            else:
                balances[w] -= amt
                lowest[w] = min(lowest[w], balances[w])
                if t.type == "TRANSFER":
                    balances[t.counterparty.wallet["_id"]] += amt

        eval_rows.append((t.truth is not None, res.decision, res.score))

    # Soldes : le solde d'ouverture (au 01/11) couvre le point le plus bas de l'historique,
    # pour qu'aucun solde ne soit jamais passé en négatif ; solde final = ouverture + flux.
    for u in users.values():
        if u.wallet:
            w = u.wallet["_id"]
            opening = max(Decimal(rng.randint(5, 40) * 100), -lowest[w] + Decimal(rng.randint(2, 15) * 100))
            u.wallet["balance"] = money(float(opening + balances[w]))
            u.wallet["updated_at"] = NOW

    # Mesures de sécurité prises après les fraudes confirmées.
    for k, at in (("F0", datetime(2026, 11, 20, 10, tzinfo=UTC)), ("F1", datetime(2026, 12, 17, 9, tzinfo=UTC)),
                  ("M1", datetime(2026, 12, 17, 9, 30, tzinfo=UTC)), ("R1", datetime(2026, 12, 17, 10, tzinfo=UTC)),
                  ("R2", datetime(2026, 12, 17, 10, tzinfo=UTC)), ("R3", datetime(2026, 12, 17, 10, tzinfo=UTC)),
                  ("R4", datetime(2026, 12, 17, 10, tzinfo=UTC)), ("L1", datetime(2026, 12, 14, 9, tzinfo=UTC)),
                  ("L2", datetime(2026, 12, 14, 9, tzinfo=UTC)), ("L3", datetime(2026, 12, 14, 9, tzinfo=UTC))):
        u = users[k]
        u.doc["status"], u.wallet["status"] = "SUSPENDED", "FROZEN"
        log(admin, "WALLET_FROZEN", at, details={"wallet_number": u.wallet["wallet_number"],
                                                  "reason": "Fraude confirmée"})
        log(admin, "USER_SUSPENDED", at, details={"user_code": u.doc["user_code"]})

    # Connexions du personnel
    for u in users.values():
        if u.doc["role"] != "CLIENT":
            for d in range(12, 21, 2):
                log(u, "LOGIN_SUCCESS", local(datetime(2026, 12, d, tzinfo=UTC), 8, rng.randint(30, 59)),
                    device=u.devices[0]["device_id"])
    log(None, "LOGIN_FAILED", local(datetime(2026, 12, 20, tzinfo=UTC), 4, 12), success=False,
        ip="45.141.84.12", email="admin@walletguard.ma", details={"reason": "UNKNOWN_EMAIL"})

    # Dernière connexion et appareils
    for u in users.values():
        logins = [a["timestamp"] for a in audit if a["user_id"] == u.doc["_id"] and a["action"] == "LOGIN_SUCCESS"]
        u.doc["last_login_at"] = max(logins) if logins else None
        u.doc["devices"] = u.devices
        for dev in u.devices:
            seen = [t.at for t in txs if t.user is u and t.device_id == dev["device_id"]]
            dev["last_seen"] = max(seen) if seen else dev["first_seen"]

    audit.sort(key=lambda a: a["timestamp"])
    return {"transactions": tx_docs or [t.doc for t in txs], "fraud_cases": cases, "eval": eval_rows}


def evaluation_report(rows: list[tuple[bool, str, int]]) -> dict:
    flagged = [(truth, dec != "APPROVE") for truth, dec, _ in rows]
    tp = sum(1 for t, f in flagged if t and f)
    fp = sum(1 for t, f in flagged if not t and f)
    fn = sum(1 for t, f in flagged if t and not f)
    tn = sum(1 for t, f in flagged if not t and not f)
    precision = tp / (tp + fp) if tp + fp else 0
    recall = tp / (tp + fn) if tp + fn else 0
    by_scenario = defaultdict(lambda: {"total": 0, "detected": 0})
    for t in txs:
        if t.truth:
            by_scenario[t.truth]["total"] += 1
            by_scenario[t.truth]["detected"] += t.doc["fraud"]["decision"] != "APPROVE"
    return {"transactions": len(rows), "fraud_truth": tp + fn, "flagged": tp + fp,
            "true_positives": tp, "false_positives": fp, "false_negatives": fn, "true_negatives": tn,
            "precision": round(precision, 3), "recall": round(recall, 3),
            "f1": round(2 * precision * recall / (precision + recall), 3) if precision + recall else 0,
            "by_scenario": dict(by_scenario)}


# --------------------------------------------------------------------------------------
# 6. Émission des scripts
# --------------------------------------------------------------------------------------
def js(v, indent: int = 0) -> str:
    """Sérialise une valeur Python en littéral mongosh (ObjectId, Decimal128, ISODate, Int32)."""
    if isinstance(v, Oid):
        return f'ObjectId("{v}")'
    if isinstance(v, bool) or v is None:
        return json.dumps(v)
    if isinstance(v, Decimal):
        return f'NumberDecimal("{v}")'
    if isinstance(v, datetime):
        return f'ISODate("{v.astimezone(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")}")'
    if isinstance(v, int):
        return f"NumberInt({v})"
    if isinstance(v, float):
        return repr(v)
    if isinstance(v, str):
        return json.dumps(v, ensure_ascii=False)
    if isinstance(v, (list, tuple)):
        return "[" + ", ".join(js(x) for x in v) + "]"
    if isinstance(v, dict):
        return "{" + ", ".join(f"{json.dumps(k) if not k.isidentifier() else k}: {js(x)}" for k, x in v.items()) + "}"
    raise TypeError(type(v))


def schema_js(v) -> str:
    """Les schémas sont du JSON pur (pas de NumberInt dans un $jsonSchema)."""
    return json.dumps(v, ensure_ascii=False, indent=2)


def write_mongo_script(collections: dict[str, list[dict]], report: dict) -> Path:
    out = ROOT / "mongo" / "donnees_test.js"
    lines = [
        "// =====================================================================================",
        "// donnees_test.js — Base « fraud_wallet » : portefeuille mobile avec détection de fraude",
        "// Généré par generator/generate_test_data.py (ne pas modifier à la main).",
        "// Exécution :  mongosh \"mongodb://localhost:27017/?directConnection=true\" donnees_test.js",
        f"// Mot de passe de tous les comptes de démonstration : {DEMO_PASSWORD}",
        "// =====================================================================================",
        "",
        'db = db.getSiblingDB("fraud_wallet");',
        "db.dropDatabase();",
        "",
        "// ---------- 1. Collections et règles de validation ($jsonSchema) ----------",
    ]
    for name, schema in VALIDATORS.items():
        lines.append(f'db.createCollection("{name}", {{\n  validator: {{ $jsonSchema: {schema_js(schema)} }},\n'
                     f'  validationLevel: "strict",\n  validationAction: "error"\n}});')
    lines += ["", "// ---------- 2. Index prévus en conception ----------"]
    for name, idx in INDEXES.items():
        for keys, opts in idx:
            lines.append(f"db.{name}.createIndex({json.dumps(keys)}{', ' + json.dumps(opts) if opts else ''});")
    lines += ["", "// ---------- 3. Données de test ----------"]
    for name, docs in collections.items():
        lines.append(f"db.{name}.insertMany([")
        lines += [f"  {js(d)}," for d in docs]
        lines.append("]);")
        lines.append("")
    lines.append("// ---------- 4. Contrôle ----------")
    for name in collections:
        lines.append(f'print("{name.ljust(14)} : " + db.{name}.countDocuments());')
    out.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return out


def cy(v) -> str:
    if isinstance(v, bool):
        return "true" if v else "false"
    if v is None:
        return "null"
    if isinstance(v, datetime):
        return f'datetime("{v.astimezone(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")}")'
    if isinstance(v, Decimal):
        return str(float(v))
    if isinstance(v, (int, float)):
        return str(v)
    if isinstance(v, str):
        return json.dumps(v, ensure_ascii=False)
    if isinstance(v, dict):
        return "{" + ", ".join(f"{k}: {cy(x)}" for k, x in v.items()) + "}"
    if isinstance(v, list):
        return "[" + ", ".join(cy(x) for x in v) + "]"
    raise TypeError(type(v))


def write_neo4j_script() -> Path:
    out = ROOT / "neo4j" / "donnees_test.cypher"
    clients = [u for u in users.values() if u.doc["role"] == "CLIENT"]
    flagged_codes = {"F0"} | {k for k in ("F1", "M1", "R1", "R2", "R3", "R4", "L1", "L2", "L3")}
    user_rows = [{"user_id": str(u.doc["_id"]), "code": u.doc["user_code"], "city": u.home_city,
                  "status": u.doc["status"], "flagged": u.key in flagged_codes,
                  "created_at": u.doc["created_at"]} for u in clients]
    wallet_rows = [{"wallet_id": str(u.wallet["_id"]), "number": u.wallet["wallet_number"],
                    "user_id": str(u.doc["_id"]), "status": u.wallet["status"]} for u in clients]
    device_rows = [{"user_id": str(u.doc["_id"]), "device_id": d["device_id"], "model": d["model"],
                    "first_seen": d["first_seen"], "last_seen": d["last_seen"], "trusted": d["trusted"]}
                   for u in clients for d in u.devices]
    merchant_rows = [{"merchant_id": str(m["_id"]), "code": m["merchant_code"], "name": m["name"],
                      "category": m["category"], "city": m["city"]} for m in merchants]
    transfer_rows, payment_rows = [], []
    for t in txs:
        base = {"tx_id": str(t.doc["_id"]), "ref": t.doc["reference"], "amount": t.amount, "at": t.at,
                "status": t.doc["status"], "score": t.doc["fraud"]["score"], "src": str(t.user.wallet["_id"])}
        if t.type == "TRANSFER":
            transfer_rows.append({**base, "dst": str(t.counterparty.wallet["_id"])})
        elif t.type == "PAYMENT":
            payment_rows.append({**base, "dst": str(t.merchant["_id"])})
    card_rows = [{"wallet_id": str(u.wallet["_id"]), "fingerprint": pm["fingerprint"], "last4": pm["last4"],
                  "type": pm["type"]} for u in clients for pm in u.wallet["payment_methods"]]

    def unwind(rows: list[dict], body: str) -> str:
        return f"UNWIND {cy(rows)} AS row\n{body};\n"

    parts = [
        "// =====================================================================================",
        "// donnees_test.cypher — Projection graphe de la base fraud_wallet (Neo4j 5)",
        "// Généré par generator/generate_test_data.py à partir de la MÊME simulation que MongoDB.",
        "// Exécution : cypher-shell -u neo4j -p <mdp> -f donnees_test.cypher",
        "// Les identifiants (user_id, wallet_id...) sont les ObjectId MongoDB : lien entre les deux bases.",
        "// Aucune donnée personnelle (nom, e-mail, téléphone) ni solde n'est copiée dans le graphe.",
        "// =====================================================================================",
        "",
        "MATCH (n) DETACH DELETE n;",
        "",
        "CREATE CONSTRAINT user_id IF NOT EXISTS FOR (u:User) REQUIRE u.user_id IS UNIQUE;",
        "CREATE CONSTRAINT wallet_id IF NOT EXISTS FOR (w:Wallet) REQUIRE w.wallet_id IS UNIQUE;",
        "CREATE CONSTRAINT device_id IF NOT EXISTS FOR (d:Device) REQUIRE d.device_id IS UNIQUE;",
        "CREATE CONSTRAINT merchant_id IF NOT EXISTS FOR (m:Merchant) REQUIRE m.merchant_id IS UNIQUE;",
        "CREATE CONSTRAINT card_fp IF NOT EXISTS FOR (c:PaymentMethod) REQUIRE c.fingerprint IS UNIQUE;",
        "CREATE INDEX transfer_at IF NOT EXISTS FOR ()-[t:TRANSFERRED]-() ON (t.at);",
        "",
        unwind(user_rows, "CREATE (:User {user_id: row.user_id, code: row.code, city: row.city, status: row.status, "
                          "flagged: row.flagged, created_at: row.created_at})"),
        unwind(wallet_rows, "MATCH (u:User {user_id: row.user_id})\n"
                            "CREATE (u)-[:OWNS]->(:Wallet {wallet_id: row.wallet_id, number: row.number, status: row.status})"),
        unwind(device_rows, "MATCH (u:User {user_id: row.user_id})\n"
                            "MERGE (d:Device {device_id: row.device_id}) ON CREATE SET d.model = row.model\n"
                            "CREATE (u)-[:USES {first_seen: row.first_seen, last_seen: row.last_seen, trusted: row.trusted}]->(d)"),
        unwind(card_rows, "MATCH (w:Wallet {wallet_id: row.wallet_id})\n"
                          "MERGE (c:PaymentMethod {fingerprint: row.fingerprint}) ON CREATE SET c.last4 = row.last4, c.type = row.type\n"
                          "CREATE (w)-[:FUNDED_BY]->(c)"),
        unwind(merchant_rows, "CREATE (:Merchant {merchant_id: row.merchant_id, code: row.code, name: row.name, "
                              "category: row.category, city: row.city})"),
        unwind(transfer_rows, "MATCH (a:Wallet {wallet_id: row.src}), (b:Wallet {wallet_id: row.dst})\n"
                              "CREATE (a)-[:TRANSFERRED {tx_id: row.tx_id, ref: row.ref, amount: row.amount, at: row.at, "
                              "status: row.status, score: row.score}]->(b)"),
        unwind(payment_rows, "MATCH (a:Wallet {wallet_id: row.src}), (m:Merchant {merchant_id: row.dst})\n"
                             "CREATE (a)-[:PAID {tx_id: row.tx_id, ref: row.ref, amount: row.amount, at: row.at, "
                             "status: row.status, score: row.score}]->(m)"),
        "MATCH (n) RETURN labels(n)[0] AS type, count(*) AS total ORDER BY type;",
    ]
    out.write_text("\n".join(parts), encoding="utf-8")
    return out


DEMO_ACCOUNTS = [
    ("N3", "Client — profil habituel"), ("N11", "Client — profil habituel"),
    ("N15", "Client — faux positif du 14/12"), ("N4", "Client — victime du piratage du 19/12"),
    ("N6", "Client — compte verrouillé (force brute)"),
    ("ANA-001", "Analyste fraude"), ("ANA-002", "Analyste fraude"), ("ADM-001", "Administrateur"),
]


def write_demo_accounts() -> None:
    """Comptes proposés sur l'écran de connexion de la démo (mot de passe commun documenté)."""
    out = ROOT / "static" / "demo_accounts.json"
    out.parent.mkdir(exist_ok=True)
    rows = [{"code": users[k].doc["user_code"], "email": users[k].doc["email"], "role": users[k].doc["role"],
             "name": users[k].doc["full_name"], "description": d} for k, d in DEMO_ACCOUNTS]
    out.write_text(json.dumps(rows, ensure_ascii=False, indent=2), encoding="utf-8")


def main() -> None:
    build_population()
    build_normal_activity()
    build_fraud_scenarios()
    scored = score_all()
    docs = build_documents(scored)
    report = evaluation_report(docs["eval"])

    collections = {
        "users": [u.doc for u in users.values()],
        "wallets": [u.wallet for u in users.values() if u.wallet],
        "merchants": merchants,
        "transactions": docs["transactions"],
        "fraud_cases": docs["fraud_cases"],
        "audit_logs": audit,
    }
    mongo_path = write_mongo_script(collections, report)
    neo_path = write_neo4j_script()
    write_demo_accounts()
    (ROOT / "generator" / "evaluation.json").write_text(json.dumps(report, indent=2, ensure_ascii=False),
                                                         encoding="utf-8")
    print(f"MongoDB : {mongo_path}")
    for k, v in collections.items():
        print(f"  {k:14} {len(v)}")
    print(f"Neo4j   : {neo_path}")
    print(json.dumps(report, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
