from __future__ import annotations

import os
import time
from collections.abc import Iterator
from pathlib import Path

import psycopg
import pytest
from alembic import command
from alembic.config import Config
from pgvector.psycopg import register_vector

ROOT = Path(__file__).resolve().parents[1]
FIXTURES = ROOT / "tests" / "fixtures"


def pytest_configure() -> None:
    os.environ.setdefault(
        "DATABASE_URL",
        "postgresql://triage:triage@localhost:5432/triage_test",
    )


def database_url() -> str:
    return os.environ["DATABASE_URL"]


def _wait_for_postgres(url: str, attempts: int = 30) -> None:
    last_error: Exception | None = None
    for _ in range(attempts):
        try:
            with psycopg.connect(url, connect_timeout=2) as conn:
                conn.execute("SELECT 1")
            return
        except Exception as exc:
            last_error = exc
            time.sleep(1)
    raise RuntimeError(f"postgres was not reachable at {url}") from last_error


@pytest.fixture(scope="session")
def alembic_cfg() -> Config:
    cfg = Config(str(ROOT / "alembic.ini"))
    cfg.set_main_option("sqlalchemy.url", database_url())
    cfg.set_main_option("script_location", str(ROOT / "alembic"))
    return cfg


@pytest.fixture(scope="session")
def migrated_database(alembic_cfg: Config) -> Iterator[str]:
    url = database_url()
    _wait_for_postgres(url)
    command.upgrade(alembic_cfg, "head")
    yield url


@pytest.fixture
def conn(migrated_database: str) -> Iterator[psycopg.Connection]:
    with psycopg.connect(migrated_database, autocommit=True) as admin:
        admin.execute(
            "TRUNCATE historical_issues, documents, triage_jobs, tickets RESTART IDENTITY CASCADE"
        )
    connection = psycopg.connect(migrated_database, autocommit=False)
    register_vector(connection)
    try:
        yield connection
    finally:
        connection.close()


@pytest.fixture
def conn_factory(migrated_database: str):
    created: list[psycopg.Connection] = []

    def factory() -> psycopg.Connection:
        connection = psycopg.connect(migrated_database, autocommit=False)
        register_vector(connection)
        created.append(connection)
        return connection

    yield factory
    for connection in created:
        connection.close()


@pytest.fixture
def fixtures_root() -> Path:
    return FIXTURES
