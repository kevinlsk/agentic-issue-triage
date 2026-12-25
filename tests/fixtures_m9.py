from __future__ import annotations

import socket
import threading
import time
from collections.abc import Iterator
from datetime import datetime
from typing import Any
from uuid import UUID

import psycopg
import pytest
import uvicorn
from fastapi.testclient import TestClient
from httpx import Response
from psycopg import Connection
from psycopg.rows import dict_row

UNKNOWN_TICKET_ID = "00000000-0000-0000-0000-000000000001"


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


def post_ticket(
    client: TestClient,
    *,
    idempotency_key: str,
    payload: dict[str, Any],
) -> Response:
    return client.post(
        "/tickets",
        headers={"Idempotency-Key": idempotency_key},
        json=payload,
    )


def count_tickets(conn: Connection) -> int:
    row = conn.execute("SELECT count(*) FROM tickets").fetchone()
    assert row is not None
    return int(row[0])


def count_jobs(conn: Connection) -> int:
    row = conn.execute("SELECT count(*) FROM triage_jobs").fetchone()
    assert row is not None
    return int(row[0])


def count_jobs_for_ticket(conn: Connection, ticket_id: UUID | str) -> int:
    row = conn.execute(
        "SELECT count(*) FROM triage_jobs WHERE ticket_id = %s",
        (ticket_id,),
    ).fetchone()
    assert row is not None
    return int(row[0])


def fetch_ticket(conn: Connection, ticket_id: UUID | str) -> dict[str, Any]:
    with conn.cursor(row_factory=dict_row) as cur:
        cur.execute("SELECT * FROM tickets WHERE id = %s", (ticket_id,))
        row = cur.fetchone()
    assert row is not None
    return row


def fetch_job_by_ticket(conn: Connection, ticket_id: UUID | str) -> dict[str, Any]:
    with conn.cursor(row_factory=dict_row) as cur:
        cur.execute("SELECT * FROM triage_jobs WHERE ticket_id = %s", (ticket_id,))
        row = cur.fetchone()
    assert row is not None
    return row


def set_job_status(conn: Connection, ticket_id: UUID | str, status: str) -> None:
    conn.execute(
        """
        UPDATE triage_jobs
        SET status = %s,
            claimed_at = CASE WHEN %s = 'pending' THEN NULL ELSE now() END,
            claimed_by = CASE WHEN %s = 'pending' THEN NULL ELSE 'worker-m9' END,
            updated_at = now()
        WHERE ticket_id = %s
        """,
        (status, status, status, ticket_id),
    )


def set_ticket_created_at(conn: Connection, ticket_id: UUID | str, created_at: datetime) -> None:
    conn.execute(
        "UPDATE tickets SET created_at = %s, updated_at = %s WHERE id = %s",
        (created_at, created_at, ticket_id),
    )


def unused_local_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.bind(("127.0.0.1", 0))
        return int(sock.getsockname()[1])


def wait_for_port(port: int, attempts: int = 50) -> None:
    for _ in range(attempts):
        try:
            with socket.create_connection(("127.0.0.1", port), timeout=0.1):
                return
        except OSError:
            time.sleep(0.05)
    raise RuntimeError(f"server did not start on port {port}")


@pytest.fixture
def live_api_url(api_db: Connection) -> Iterator[str]:
    from issue_triage.api.app import app

    port = unused_local_port()
    config = uvicorn.Config(app, host="127.0.0.1", port=port, log_level="error")
    server = uvicorn.Server(config)
    thread = threading.Thread(target=server.run, daemon=True)
    thread.start()
    wait_for_port(port)
    try:
        yield f"http://127.0.0.1:{port}"
    finally:
        server.should_exit = True
        thread.join(timeout=5)


def parse_iso8601(value: str) -> datetime:
    return datetime.fromisoformat(value)


def assert_error_envelope(payload: dict[str, Any], *, code: str) -> None:
    assert set(payload) == {"error"}
    error = payload["error"]
    assert isinstance(error, dict)
    assert error["code"] == code
    assert isinstance(error["message"], str)
    assert error["message"]
    assert "field" in error
    assert error["field"] is None or isinstance(error["field"], str)


def assert_ticket_payload(ticket: dict[str, Any]) -> None:
    UUID(str(ticket["id"]))
    assert isinstance(ticket["title"], str)
    assert isinstance(ticket["body"], str)
    assert isinstance(ticket["idempotency_key"], str)
    assert isinstance(ticket["metadata"], dict)
    parse_iso8601(ticket["created_at"])
    parse_iso8601(ticket["updated_at"])


def assert_job_payload(job: dict[str, Any], ticket_id: str) -> None:
    UUID(str(job["id"]))
    assert job["ticket_id"] == ticket_id
    assert job["status"] in {
        "pending",
        "in_progress",
        "completed",
        "failed",
        "dead_letter",
    }
    assert isinstance(job["retry_count"], int)
    assert isinstance(job["max_retries"], int)
    parse_iso8601(job["available_at"])
    assert job["last_error"] is None or isinstance(job["last_error"], str)
    if job["claimed_at"] is not None:
        parse_iso8601(job["claimed_at"])
    assert job["claimed_by"] is None or isinstance(job["claimed_by"], str)
