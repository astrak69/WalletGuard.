"""Accès aux deux bases. Un seul client par processus : pymongo et le driver Neo4j gèrent
eux-mêmes un pool de connexions thread-safe."""
from __future__ import annotations

from functools import lru_cache
from typing import Callable, TypeVar

from neo4j import Driver, GraphDatabase
from pymongo import MongoClient
from pymongo.client_session import ClientSession
from pymongo.database import Database
from pymongo.read_concern import ReadConcern
from pymongo.write_concern import WriteConcern

from app.config import get_settings

T = TypeVar("T")


@lru_cache
def mongo_client() -> MongoClient:
    s = get_settings()
    # tz_aware : toutes les dates relues sont en UTC explicite (pas de dates "naïves").
    return MongoClient(s.mongo_uri, tz_aware=True, serverSelectionTimeoutMS=3000)


def mongo_db() -> Database:
    return mongo_client()[get_settings().mongo_db]


@lru_cache
def neo4j_driver() -> Driver:
    s = get_settings()
    return GraphDatabase.driver(s.neo4j_uri, auth=(s.neo4j_user, s.neo4j_password),
                                connection_timeout=3, max_transaction_retry_time=3)


def run_in_transaction(fn: Callable[[ClientSession], T]) -> T:
    """Exécute `fn` dans une transaction multi-documents ACID (replica set requis).
    with_transaction rejoue automatiquement la transaction en cas de conflit transitoire."""
    with mongo_client().start_session() as session:
        return session.with_transaction(
            fn,
            read_concern=ReadConcern("snapshot"),
            write_concern=WriteConcern("majority"),
        )
