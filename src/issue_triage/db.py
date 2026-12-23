from __future__ import annotations

import psycopg
from pgvector.psycopg import register_vector


def connect(database_url: str) -> psycopg.Connection:
    connection = psycopg.connect(database_url)
    register_vector(connection)
    return connection
