"""Moteur de score de fraude hybride et explicable.

score (0-100) = points des règles métier + points du modèle d'anomalies + points du graphe

Chaque point attribué est accompagné d'un motif lisible : l'analyste sait POURQUOI une
transaction est suspecte, et peut contester chaque motif. Un score opaque ne serait pas
vérifiable, ce qui est inacceptable pour une décision qui bloque l'argent d'un client.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path

import joblib
import numpy as np

from app.fraud.features import FEATURE_NAMES, Features, to_vector

ENGINE_VERSION = "hybrid-1.0"
MODEL_PATH = Path(__file__).resolve().parent / "model" / "iforest.joblib"

# Seuils de décision
REVIEW_THRESHOLD = 40   # à partir de 40 : vérification par un analyste
BLOCK_THRESHOLD = 70    # à partir de 70 : blocage immédiat

ANOMALY_MAX_POINTS = 20
ANOMALY_MIN_TO_REPORT = 0.5


@dataclass
class Reason:
    code: str
    label: str
    points: int
    source: str  # RULE | MODEL | GRAPH

    def to_dict(self) -> dict:
        return {"code": self.code, "label": self.label, "points": self.points, "source": self.source}


@dataclass
class FraudResult:
    score: int
    decision: str               # APPROVE | REVIEW | BLOCK
    reasons: list[Reason] = field(default_factory=list)
    anomaly_score: float = 0.0  # 0 (normal) -> 1 (très anormal)
    model_version: str = ""

    def to_document(self, evaluated_at: datetime | None = None) -> dict:
        """Sous-document stocké dans transactions.fraud."""
        return {
            "score": self.score,
            "decision": self.decision,
            "reasons": [r.to_dict() for r in self.reasons],
            "rule_points": sum(r.points for r in self.reasons if r.source == "RULE"),
            "graph_points": sum(r.points for r in self.reasons if r.source == "GRAPH"),
            "anomaly_score": round(self.anomaly_score, 3),
            "engine_version": ENGINE_VERSION,
            "model_version": self.model_version,
            "evaluated_at": evaluated_at or datetime.now(timezone.utc),
            "label": None,  # rempli par l'analyste : CONFIRMED_FRAUD | FALSE_POSITIVE
        }


def apply_rules(f: Features, tx_type: str) -> list[Reason]:
    r: list[Reason] = []

    if f.amount_ratio >= 5:
        r.append(Reason("HIGH_AMOUNT", f"Montant {f.amount_ratio:.1f}x supérieur aux habitudes", 25, "RULE"))
    elif f.amount_ratio >= 3:
        r.append(Reason("UNUSUAL_AMOUNT", f"Montant {f.amount_ratio:.1f}x supérieur aux habitudes", 12, "RULE"))

    if f.is_new_device:
        r.append(Reason("NEW_DEVICE", "Opération depuis un appareil jamais utilisé", 15, "RULE"))

    if f.is_night:
        r.append(Reason("NIGHT_HOUR", f"Opération nocturne ({f.local_hour} h)", 10, "RULE"))

    if f.velocity_10min >= 4:
        r.append(Reason("VELOCITY_BURST", f"{f.velocity_10min + 1} opérations en moins de 10 min", 25, "RULE"))
    elif f.velocity_1h >= 6:
        r.append(Reason("HIGH_VELOCITY", f"{f.velocity_1h + 1} opérations en moins d'1 h", 15, "RULE"))

    if f.travel_distance_km > 100 and f.travel_speed_kmh > 500:
        r.append(Reason("IMPOSSIBLE_TRAVEL",
                        f"{f.travel_distance_km:.0f} km depuis l'opération précédente "
                        f"({f.travel_speed_kmh:.0f} km/h)", 35, "RULE"))
    elif f.distance_from_home_km > 300:
        r.append(Reason("FAR_FROM_HOME", f"À {f.distance_from_home_km:.0f} km du domicile", 8, "RULE"))

    if f.account_age_days < 7 and f.amount >= 2000:
        r.append(Reason("NEW_ACCOUNT_HIGH_AMOUNT", "Compte de moins de 7 jours et montant élevé", 10, "RULE"))

    # Propagation du risque : une attaque (vol de téléphone, prise de contrôle) produit une
    # SÉRIE d'opérations. Sans cette règle, l'historique « contaminé » par les premières
    # opérations frauduleuses fait paraître les suivantes normales.
    if f.recent_alert_1h:
        r.append(Reason("RECENT_ALERT", "Une opération de ce compte a été signalée il y a moins d'1 h", 30, "RULE"))

    if tx_type == "TRANSFER" and f.is_new_counterparty and f.amount_ratio >= 3:
        r.append(Reason("NEW_BENEFICIARY_HIGH_AMOUNT", "Montant élevé vers un bénéficiaire inconnu", 10, "RULE"))

    return r


def apply_graph_rules(f: Features) -> list[Reason]:
    g, r = f.graph, []
    if g.device_user_count >= 3:
        r.append(Reason("SHARED_DEVICE", f"Appareil partagé par {g.device_user_count} comptes", 25, "GRAPH"))
    if g.counterparty_senders_24h >= 5:
        r.append(Reason("MULE_PATTERN",
                        f"Compte alimenté par {g.counterparty_senders_24h} comptes distincts en 24 h", 20, "GRAPH"))
    if g.hops_to_fraudster is not None and g.hops_to_fraudster <= 2:
        label = ("Bénéficiaire : fraudeur confirmé" if g.hops_to_fraudster <= 1
                 else f"Lien financier avec un fraudeur confirmé ({g.hops_to_fraudster} transferts)")
        r.append(Reason("FRAUD_PROXIMITY", label, 20, "GRAPH"))
    if g.closes_cycle:
        # Signal très spécifique (≥ 3 comptes, montants comparables, 7 jours) : il suffit
        # à lui seul à déclencher une vérification par un analyste.
        r.append(Reason("CIRCULAR_FLOW", "Flux circulaire : l'argent revient vers l'émetteur", 40, "GRAPH"))
    return r


class AnomalyModel:
    """Isolation Forest : modèle NON supervisé. Il apprend la forme des transactions
    normales sans avoir besoin d'exemples de fraude étiquetés (qu'on n'a pas au départ)."""

    def __init__(self, bundle: dict | None):
        self.bundle = bundle

    @classmethod
    def load(cls, path: Path = MODEL_PATH) -> "AnomalyModel":
        return cls(joblib.load(path) if path.exists() else None)

    @property
    def version(self) -> str:
        return self.bundle["version"] if self.bundle else "none"

    def score(self, f: Features) -> float:
        if not self.bundle:
            return 0.0
        decision = self.bundle["model"].decision_function(np.array([to_vector(f)]))[0]
        # decision_function > 0 : normal ; < 0 : anomalie. On ramène à [0, 1].
        return float(np.clip(-decision / self.bundle["scale"], 0.0, 1.0))


def train_anomaly_model(features: list[Features], version: str, seed: int = 42) -> dict:
    from sklearn.ensemble import IsolationForest

    x = np.array([to_vector(f) for f in features])
    model = IsolationForest(n_estimators=200, contamination=0.03, random_state=seed).fit(x)
    decisions = model.decision_function(x)
    scale = float(abs(np.percentile(decisions, 0.5))) or 0.1
    return {
        "model": model, "scale": scale, "version": version,
        "feature_names": FEATURE_NAMES, "trained_on": len(features),
        "trained_at": datetime.now(timezone.utc).isoformat(),
    }


def evaluate(f: Features, tx_type: str, model: AnomalyModel) -> FraudResult:
    reasons = apply_rules(f, tx_type) + apply_graph_rules(f)

    anomaly = model.score(f)
    if anomaly >= ANOMALY_MIN_TO_REPORT:
        reasons.append(Reason("ANOMALY_MODEL",
                              f"Profil statistiquement atypique (anomalie {anomaly:.2f})",
                              round(ANOMALY_MAX_POINTS * anomaly), "MODEL"))

    score = min(100, sum(r.points for r in reasons))
    decision = "BLOCK" if score >= BLOCK_THRESHOLD else "REVIEW" if score >= REVIEW_THRESHOLD else "APPROVE"
    reasons.sort(key=lambda x: -x.points)
    return FraudResult(score, decision, reasons, anomaly, model.version)
