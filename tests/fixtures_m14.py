from __future__ import annotations

import socket
from collections.abc import Iterator
from typing import Any

import psycopg
import pytest
from fastapi.testclient import TestClient
from httpx import Response
from psycopg import Connection

FIELD_UNSET = object()


def truncate_ticket_tables(url: str) -> None:
    with psycopg.connect(url, autocommit=True) as admin:
        admin.execute("TRUNCATE triage_jobs, tickets RESTART IDENTITY CASCADE")


def connect_api_db(url: str) -> Connection:
    return psycopg.connect(url, autocommit=True)


@pytest.fixture
def api_db(migrated_database: str) -> Iterator[Connection]:
    truncate_ticket_tables(migrated_database)
    connection = connect_api_db(migrated_database)
    try:
        yield connection
    finally:
        connection.close()


@pytest.fixture
def api_client(api_db: Connection) -> Iterator[TestClient]:
    from issue_triage.api.app import app

    with TestClient(app) as client:
        yield client


@pytest.fixture
def health_client() -> Iterator[TestClient]:
    from issue_triage.api.app import app

    with TestClient(app) as client:
        yield client


def unused_local_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.bind(("127.0.0.1", 0))
        return int(sock.getsockname()[1])


def closed_port_database_url() -> str:
    port = unused_local_port()
    return f"postgresql://triage:triage@127.0.0.1:{port}/triage"


def post_ticket(
    client: TestClient,
    *,
    payload: dict[str, Any],
    idempotency_key: str | None = None,
) -> Response:
    headers = {} if idempotency_key is None else {"Idempotency-Key": idempotency_key}
    return client.post("/tickets", headers=headers, json=payload)


def count_tickets(conn: Connection) -> int:
    row = conn.execute("SELECT count(*) FROM tickets").fetchone()
    assert row is not None
    return int(row[0])


def assert_error_envelope(
    payload: dict[str, Any],
    *,
    code: str,
    field: object = FIELD_UNSET,
) -> dict[str, Any]:
    assert set(payload) == {"error"}
    error = payload["error"]
    assert isinstance(error, dict)
    assert set(error) == {"code", "message", "field"}
    assert error["code"] == code
    assert isinstance(error["message"], str)
    assert error["message"]
    assert error["field"] is None or isinstance(error["field"], str)
    if field is not FIELD_UNSET:
        assert error["field"] == field
    return error


def recorded_connects(monkeypatch: pytest.MonkeyPatch) -> list[str]:
    calls: list[str] = []
    original_connect = psycopg.connect

    def tracking_connect(*args: Any, **kwargs: Any) -> Any:
        target = args[0] if args else kwargs.get("conninfo", "")
        calls.append(str(target))
        return original_connect(*args, **kwargs)

    monkeypatch.setattr(psycopg, "connect", tracking_connect)
    return calls


def recorded_sql(monkeypatch: pytest.MonkeyPatch) -> list[str]:
    statements: list[str] = []
    original_execute = Connection.execute

    def tracking_execute(
        connection: Connection,
        query: Any,
        params: Any = None,
        **kwargs: Any,
    ) -> Any:
        statements.append(str(query))
        return original_execute(connection, query, params, **kwargs)

    monkeypatch.setattr(Connection, "execute", tracking_execute)
    return statements


def executed_connectivity_check(statements: list[str]) -> bool:
    normalized = [" ".join(statement.lower().split()) for statement in statements]
    return any(
        statement == "select 1" or statement.startswith("select 1 ")
        for statement in normalized
    )
