"""Règles de validation ($jsonSchema) et index de chaque collection MongoDB.

Source unique : ces définitions sont écrites dans donnees_test.js par le générateur.
"""

OID = {"bsonType": "objectId"}
OID_OR_NULL = {"bsonType": ["objectId", "null"]}
DATE = {"bsonType": "date"}
DATE_OR_NULL = {"bsonType": ["date", "null"]}
MONEY = {"bsonType": "decimal", "description": "montant en Decimal128 (jamais de double pour de l'argent)"}
GEO_POINT = {
    "bsonType": "object",
    "required": ["type", "coordinates"],
    "properties": {
        "type": {"enum": ["Point"]},
        "coordinates": {"bsonType": "array", "minItems": 2, "maxItems": 2, "items": {"bsonType": "number"}},
    },
}
EMAIL_PATTERN = r"^[^@\s]+@[^@\s]+\.[a-z]{2,}$"

VALIDATORS = {
    "users": {
        "bsonType": "object",
        "required": ["user_code", "full_name", "email", "password_hash", "role", "status",
                     "failed_login_attempts", "created_at"],
        "properties": {
            "user_code": {"bsonType": "string", "pattern": r"^(CLI|ANA|ADM)-\d{3}$"},
            "full_name": {"bsonType": "string", "minLength": 3},
            "email": {"bsonType": "string", "pattern": EMAIL_PATTERN},
            "phone": {"bsonType": "string", "pattern": r"^\+212[67]\d{8}$"},
            "password_hash": {"bsonType": "string", "pattern": r"^\$2[aby]\$\d{2}\$.{53}$",
                              "description": "hash bcrypt uniquement, jamais de mot de passe en clair"},
            "role": {"enum": ["CLIENT", "ANALYST", "ADMIN"]},
            "status": {"enum": ["ACTIVE", "LOCKED", "SUSPENDED"]},
            "failed_login_attempts": {"bsonType": "int", "minimum": 0},
            "kyc_level": {"bsonType": "int", "minimum": 0, "maximum": 3},
            "address": {"bsonType": "object", "properties": {
                "city": {"bsonType": "string"}, "country": {"bsonType": "string"}}},
            "home_location": GEO_POINT,
            "devices": {
                "bsonType": "array", "maxItems": 10,
                "items": {
                    "bsonType": "object",
                    "required": ["device_id", "model", "first_seen", "trusted"],
                    "properties": {
                        "device_id": {"bsonType": "string"},
                        "model": {"bsonType": "string"},
                        "os": {"bsonType": "string"},
                        "first_seen": DATE,
                        "last_seen": DATE,
                        "trusted": {"bsonType": "bool"},
                    },
                },
            },
            "created_at": DATE,
            "last_login_at": DATE_OR_NULL,
        },
    },
    "wallets": {
        "bsonType": "object",
        "required": ["wallet_number", "user_id", "balance", "currency", "status", "limits", "created_at"],
        "properties": {
            "wallet_number": {"bsonType": "string", "pattern": r"^MW-\d{6}$"},
            "user_id": OID,
            "balance": MONEY,
            "currency": {"enum": ["MAD"]},
            "status": {"enum": ["ACTIVE", "FROZEN", "CLOSED"]},
            "limits": {
                "bsonType": "object", "required": ["daily", "per_transaction"],
                "properties": {"daily": MONEY, "per_transaction": MONEY},
            },
            "payment_methods": {
                "bsonType": "array",
                "items": {
                    "bsonType": "object",
                    "required": ["type", "number_encrypted", "last4", "fingerprint", "added_at"],
                    "properties": {
                        "type": {"enum": ["CARD", "BANK_ACCOUNT"]},
                        "label": {"bsonType": "string"},
                        "number_encrypted": {"bsonType": "string", "pattern": r"^v\d+:",
                                             "description": "AES-256-GCM, format version:base64"},
                        "last4": {"bsonType": "string", "pattern": r"^\d{4}$"},
                        "fingerprint": {"bsonType": "string", "minLength": 64, "maxLength": 64},
                        "added_at": DATE,
                    },
                },
            },
            "created_at": DATE,
            "updated_at": DATE,
        },
    },
    "merchants": {
        "bsonType": "object",
        "required": ["merchant_code", "name", "category", "city", "location"],
        "properties": {
            "merchant_code": {"bsonType": "string", "pattern": r"^MER-\d{3}$"},
            "name": {"bsonType": "string"},
            "category": {"enum": ["GROCERY", "RESTAURANT", "TELECOM", "TRANSPORT", "PHARMACY",
                                  "ELECTRONICS", "FUEL", "CLOTHING", "TRAVEL", "UTILITIES"]},
            "city": {"bsonType": "string"},
            "location": GEO_POINT,
        },
    },
    "transactions": {
        "bsonType": "object",
        "required": ["reference", "type", "user_id", "wallet_id", "amount", "currency", "status",
                     "context", "fraud", "created_at"],
        "properties": {
            "reference": {"bsonType": "string", "pattern": r"^TX-\d{8}$"},
            "type": {"enum": ["TRANSFER", "PAYMENT", "TOPUP", "WITHDRAWAL"]},
            "user_id": OID,
            "wallet_id": OID,
            "counterparty_wallet_id": OID_OR_NULL,
            "merchant_id": OID_OR_NULL,
            "amount": MONEY,
            "currency": {"enum": ["MAD"]},
            "status": {"enum": ["COMPLETED", "PENDING_REVIEW", "BLOCKED", "REJECTED"]},
            "context": {
                "bsonType": "object",
                "required": ["device_id", "ip", "location", "city"],
                "properties": {
                    "device_id": {"bsonType": "string"},
                    "ip": {"bsonType": "string"},
                    "channel": {"enum": ["APP", "USSD", "WEB"]},
                    "location": GEO_POINT,
                    "city": {"bsonType": "string"},
                },
            },
            "fraud": {
                "bsonType": "object",
                "required": ["score", "decision", "reasons", "engine_version"],
                "properties": {
                    "score": {"bsonType": "int", "minimum": 0, "maximum": 100},
                    "decision": {"enum": ["APPROVE", "REVIEW", "BLOCK"]},
                    "reasons": {"bsonType": "array", "items": {
                        "bsonType": "object", "required": ["code", "points", "source"],
                        "properties": {"code": {"bsonType": "string"}, "label": {"bsonType": "string"},
                                       "points": {"bsonType": "int"},
                                       "source": {"enum": ["RULE", "MODEL", "GRAPH"]}}}},
                    "anomaly_score": {"bsonType": "number", "minimum": 0, "maximum": 1},
                    "label": {"enum": [None, "CONFIRMED_FRAUD", "FALSE_POSITIVE"]},
                },
            },
            "created_at": DATE,
        },
    },
    "fraud_cases": {
        "bsonType": "object",
        "required": ["case_number", "transaction_id", "user_id", "wallet_id", "score", "status",
                     "priority", "notes", "opened_at"],
        "properties": {
            "case_number": {"bsonType": "string", "pattern": r"^FC-\d{4}$"},
            "transaction_id": OID,
            "user_id": OID,
            "wallet_id": OID,
            "score": {"bsonType": "int", "minimum": 0, "maximum": 100},
            "reason_codes": {"bsonType": "array", "items": {"bsonType": "string"}},
            "status": {"enum": ["OPEN", "IN_REVIEW", "CONFIRMED_FRAUD", "FALSE_POSITIVE"]},
            "priority": {"enum": ["HIGH", "MEDIUM", "LOW"]},
            "assigned_to": OID_OR_NULL,
            "notes": {"bsonType": "array", "items": {
                "bsonType": "object", "required": ["author_id", "action", "text", "created_at"],
                "properties": {"author_id": OID_OR_NULL, "action": {"bsonType": "string"},
                               "text": {"bsonType": "string"}, "created_at": DATE}}},
            "opened_at": DATE,
            "resolved_at": DATE_OR_NULL,
        },
    },
    "audit_logs": {
        "bsonType": "object",
        "required": ["action", "success", "ip", "timestamp"],
        "properties": {
            "user_id": OID_OR_NULL,
            "email": {"bsonType": "string"},
            "role": {"enum": ["CLIENT", "ANALYST", "ADMIN", None]},
            "action": {"bsonType": "string"},
            "success": {"bsonType": "bool"},
            "ip": {"bsonType": "string"},
            "device_id": {"bsonType": ["string", "null"]},
            "details": {"bsonType": "object"},
            "timestamp": DATE,
        },
    },
}

# (clé, options). L'index { user_id: 1, created_at: -1 } sur transactions est volontairement
# ABSENT : il est créé dans requetes_metier.js pour la démonstration explain() avant / après.
INDEXES = {
    "users": [
        ({"email": 1}, {"unique": True}),
        ({"user_code": 1}, {"unique": True}),
        ({"role": 1, "status": 1}, {}),
        ({"devices.device_id": 1}, {}),
    ],
    "wallets": [
        ({"wallet_number": 1}, {"unique": True}),
        ({"user_id": 1}, {"unique": True}),
        ({"payment_methods.fingerprint": 1}, {}),
    ],
    "merchants": [
        ({"merchant_code": 1}, {"unique": True}),
        ({"location": "2dsphere"}, {}),
    ],
    "transactions": [
        ({"reference": 1}, {"unique": True}),
        ({"wallet_id": 1, "created_at": -1}, {}),          # historique + vélocité (règle ESR)
        ({"status": 1, "fraud.score": -1}, {}),             # file des analystes
        ({"context.device_id": 1, "created_at": -1}, {}),   # enquête par appareil
        ({"context.location": "2dsphere"}, {}),             # requêtes géographiques
    ],
    "fraud_cases": [
        ({"case_number": 1}, {"unique": True}),
        ({"transaction_id": 1}, {"unique": True}),
        ({"status": 1, "priority": 1, "opened_at": 1}, {}),
        ({"assigned_to": 1, "status": 1}, {}),
    ],
    "audit_logs": [
        ({"user_id": 1, "timestamp": -1}, {}),
        ({"action": 1, "timestamp": -1}, {}),
    ],
}
