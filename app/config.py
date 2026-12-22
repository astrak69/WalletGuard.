"""Configuration centralisée, lue depuis les variables d'environnement / le fichier .env."""
from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

ROOT_DIR = Path(__file__).resolve().parent.parent


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=ROOT_DIR / ".env", extra="ignore")

    mongo_uri: str = "mongodb://localhost:27017/?replicaSet=rs0&directConnection=true"
    mongo_db: str = "fraud_wallet"

    neo4j_uri: str = "bolt://localhost:7687"
    neo4j_user: str = "neo4j"
    neo4j_password: str = "fraudgraph2026"

    jwt_secret: str
    jwt_algorithm: str = "HS256"
    jwt_expire_minutes: int = 30

    # Politique de verrouillage : après N échecs consécutifs, le compte passe à LOCKED.
    max_failed_logins: int = 5

    data_encryption_key_v1: str
    data_encryption_active_version: str = "v1"


@lru_cache
def get_settings() -> Settings:
    return Settings()
