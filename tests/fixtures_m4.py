from __future__ import annotations

from collections.abc import Iterator
from datetime import datetime
from typing import Any
from uuid import UUID

import psycopg
import pytest
from psycopg import Connection
from psycopg.rows import dict_row
from psycopg.types.json import Jsonb


def truncate_queue_tables(url: str) -> None:
    with psycopg.connect(url, autocommit=True) as admin:
        admin.execute("TRUNCATE triage_jobs, tickets RESTART IDENTITY CASCADE")


def connect_queue(url: str) -> Connection:
    return psycopg.connect(url, autocommit=False)


@pytest.fixture
def queue_conn(migrated_database: str) -> Iterator[Connection]:
    truncate_queue_tables(migrated_database)
    connection = connect_queue(migrated_database)
    try:
        yield connection
    finally:
        connection.close()


def fetch_ticket(conn: Connection, ticket_id: UUID) -> dict[str, Any]:
    with conn.cursor(row_factory=dict_row) as cur:
        cur.execute("SELECT * FROM tickets WHERE id = %s", (ticket_id,))
        row = cur.fetchone()
    assert row is not None
    return row


def fetch_job(conn: Connection, job_id: UUID) -> dict[str, Any]:
    with conn.cursor(row_factory=dict_row) as cur:
        cur.execute("SELECT * FROM triage_jobs WHERE id = %s", (job_id,))
        row = cur.fetchone()
    assert row is not None
    return row


def fetch_job_by_ticket(conn: Connection, ticket_id: UUID) -> dict[str, Any]:
    with conn.cursor(row_factory=dict_row) as cur:
        cur.execute("SELECT * FROM triage_jobs WHERE ticket_id = %s", (ticket_id,))
        row = cur.fetchone()
    assert row is not None
    return row


def count_tickets(conn: Connection) -> int:
    row = conn.execute("SELECT count(*) FROM tickets").fetchone()
    assert row is not None
    return int(row[0])


def count_jobs(conn: Connection) -> int:
    row = conn.execute("SELECT count(*) FROM triage_jobs").fetchone()
    assert row is not None
    return int(row[0])


def count_tickets_for_key(conn: Connection, idempotency_key: str) -> int:
    row = conn.execute(
        "SELECT count(*) FROM tickets WHERE idempotency_key = %s",
        (idempotency_key,),
    ).fetchone()
    assert row is not None
    return int(row[0])


def insert_ticket_and_job(
    conn: Connection,
    *,
    idempotency_key: str,
    title: str = "title",
    body: str = "body",
    metadata: dict[str, Any] | None = None,
    status: str = "pending",
    retry_count: int = 0,
    max_retries: int = 3,
    available_at_sql: str = "now()",
    last_error: str | None = None,
    claimed_at_sql: str | None = None,
    claimed_by: str | None = None,
    created_at_sql: str = "now()",
) -> tuple[UUID, UUID]:
    stored_metadata = {} if metadata is None else metadata
    ticket_row = conn.execute(
        """
        INSERT INTO tickets (idempotency_key, title, body, metadata)
        VALUES (%s, %s, %s, %s)
        RETURNING id
        """,
        (idempotency_key, title, body, Jsonb(stored_metadata)),
    ).fetchone()
    assert ticket_row is not None
    ticket_id = ticket_row[0]
    claimed_at_expr = "NULL" if claimed_at_sql is None else claimed_at_sql
    job_row = conn.execute(
        f"""
        INSERT INTO triage_jobs (
            ticket_id, status, retry_count, max_retries, available_at,
            last_error, claimed_at, claimed_by, created_at, updated_at
        ) VALUES (
            %s, %s, %s, %s, {available_at_sql},
            %s, {claimed_at_expr}, %s, {created_at_sql}, now()
        )
        RETURNING id
        """,
        (ticket_id, status, retry_count, max_retries, last_error, claimed_by),
    ).fetchone()
    assert job_row is not None
    return ticket_id, job_row[0]


def db_now(conn: Connection) -> datetime:
    row = conn.execute("SELECT now()").fetchone()
    assert row is not None
    return row[0]


def job_snapshot(conn: Connection, job_id: UUID) -> dict[str, Any]:
    job = fetch_job(conn, job_id)
    return {
        "status": job["status"],
        "retry_count": job["retry_count"],
        "last_error": job["last_error"],
        "claimed_by": job["claimed_by"],
        "claimed_at": job["claimed_at"],
        "available_at": job["available_at"],
        "updated_at": job["updated_at"],
    }
