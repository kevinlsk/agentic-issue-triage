from __future__ import annotations

import psycopg
from pgvector.psycopg import register_vector


def sqlalchemy_url(database_url: str) -> str:
    if "+psycopg://" in database_url or "+psycopg2://" in database_url:
        return database_url
    if database_url.startswith("postgresql://"):
        return "postgresql+psycopg://" + database_url.removeprefix("postgresql://")
    if database_url.startswith("postgres://"):
        return "postgresql+psycopg://" + database_url.removeprefix("postgres://")
    return database_url


def connect(database_url: str) -> psycopg.Connection:
    connection = psycopg.connect(database_url)
    register_vector(connection)
    return connection
