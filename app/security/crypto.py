"""Protection des données bancaires sensibles (numéros de carte, RIB).

- Chiffrement : AES-256-GCM (chiffrement authentifié : toute altération du texte chiffré
  est détectée au déchiffrement). Un nonce aléatoire de 12 octets par valeur.
- Format stocké : "<version>:<base64(nonce || ciphertext || tag)>". La version de clé
  permet la rotation des clés sans re-chiffrer immédiatement toute la base.
- Empreinte (blind index) : HMAC-SHA256 du numéro en clair. Elle permet de retrouver
  la même carte enregistrée sur plusieurs portefeuilles (signal de fraude) sans jamais
  déchiffrer ni stocker le numéro en clair.
- Mots de passe : bcrypt (hachage lent et salé, irréversible) — à ne pas confondre avec
  le chiffrement réversible ci-dessus.
"""
import base64
import hashlib
import hmac
import os

import bcrypt
from cryptography.hazmat.primitives.ciphers.aead import AESGCM

from app.config import get_settings

NONCE_SIZE = 12
BCRYPT_ROUNDS = 12


def _keys() -> dict[str, bytes]:
    s = get_settings()
    key = base64.b64decode(s.data_encryption_key_v1)
    if len(key) != 32:
        raise ValueError("DATA_ENCRYPTION_KEY_V1 doit faire 32 octets (AES-256)")
    return {"v1": key}


def encrypt_field(plaintext: str) -> str:
    version = get_settings().data_encryption_active_version
    key = _keys()[version]
    nonce = os.urandom(NONCE_SIZE)
    ciphertext = AESGCM(key).encrypt(nonce, plaintext.encode(), version.encode())
    return f"{version}:{base64.b64encode(nonce + ciphertext).decode()}"


def decrypt_field(token: str) -> str:
    version, payload = token.split(":", 1)
    raw = base64.b64decode(payload)
    nonce, ciphertext = raw[:NONCE_SIZE], raw[NONCE_SIZE:]
    # La version est passée en "associated data" : un jeton ne peut pas être
    # déchiffré en prétendant une autre version de clé.
    return AESGCM(_keys()[version]).decrypt(nonce, ciphertext, version.encode()).decode()


def fingerprint(value: str) -> str:
    """Empreinte déterministe et non réversible d'un numéro (blind index)."""
    fp_key = hashlib.sha256(b"fingerprint|" + _keys()["v1"]).digest()
    normalized = "".join(ch for ch in value if ch.isdigit())
    return hmac.new(fp_key, normalized.encode(), hashlib.sha256).hexdigest()


def hash_password(password: str) -> str:
    return bcrypt.hashpw(password.encode(), bcrypt.gensalt(BCRYPT_ROUNDS)).decode()


def verify_password(password: str, password_hash: str) -> bool:
    return bcrypt.checkpw(password.encode(), password_hash.encode())
