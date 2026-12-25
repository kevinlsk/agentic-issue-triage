from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from typing import Any, Literal
from uuid import UUID

from psycopg import Connection
from psycopg.rows import dict_row
from psycopg.types.json import Jsonb

DEFAULT_CLAIM_TIMEOUT_SECONDS = 300
CLAIM_CANDIDATES_SQL = """
WITH pending AS (
    SELECT *
    FROM triage_jobs
    WHERE status IN ('pending', 'failed')
      AND available_at <= now()
      AND retry_count < max_retries
    ORDER BY available_at ASC, created_at ASC
    LIMIT %s
    FOR UPDATE SKIP LOCKED
),
stale AS (
    SELECT *
    FROM triage_jobs
    WHERE status = 'in_progress'
      AND claimed_at IS NOT NULL
      AND claimed_at <= now() - make_interval(secs => %s)
    ORDER BY available_at ASC, created_at ASC
    LIMIT %s
    FOR UPDATE SKIP LOCKED
)
SELECT *
FROM (
    SELECT * FROM pending
    UNION ALL
    SELECT * FROM stale
) AS candidates
ORDER BY available_at ASC, created_at ASC
LIMIT %s
"""

SubmitOutcome = Literal["created", "replayed", "conflict"]


class QueueError(Exception):
    pass


@dataclass(frozen=True)
class Ticket:
    id: UUID
    idempotency_key: str
    title: str
    body: str
    metadata: dict[str, Any]
    created_at: datetime
    updated_at: datetime


@dataclass(frozen=True)
class Job:
    id: UUID
    ticket_id: UUID
    status: str
    retry_count: int
    max_retries: int
    available_at: datetime
    last_error: str | None
    claimed_at: datetime | None
    claimed_by: str | None
    created_at: datetime
    updated_at: datetime


@dataclass(frozen=True)
class SubmitResult:
    ticket: Ticket
    job: Job
    outcome: SubmitOutcome


def submit_ticket(
    conn: Connection,
    *,
    idempotency_key: str,
    title: str,
    body: str,
    metadata: dict[str, Any] | None = None,
) -> SubmitResult:
    stored_metadata = {} if metadata is None else metadata
    with conn.cursor(row_factory=dict_row) as cur:
        cur.execute(
            """
            INSERT INTO tickets (idempotency_key, title, body, metadata)
            VALUES (%s, %s, %s, %s)
            ON CONFLICT (idempotency_key) DO NOTHING
            RETURNING *
            """,
            (idempotency_key, title, body, Jsonb(stored_metadata)),
        )
        inserted = cur.fetchone()
        if inserted is not None:
            cur.execute(
                """
                INSERT INTO triage_jobs (ticket_id)
                VALUES (%s)
                RETURNING *
                """,
                (inserted["id"],),
            )
            job_row = cur.fetchone()
            if job_row is None:
                raise QueueError("failed to create triage job")
            return SubmitResult(_ticket_from_row(inserted), _job_from_row(job_row), "created")
        cur.execute(
            "SELECT * FROM tickets WHERE idempotency_key = %s",
            (idempotency_key,),
        )
        existing = cur.fetchone()
        if existing is None:
            raise QueueError("idempotency key conflict could not be resolved")
        cur.execute(
            "SELECT * FROM triage_jobs WHERE ticket_id = %s",
            (existing["id"],),
        )
        job_row = cur.fetchone()
        if job_row is None:
            raise QueueError("existing ticket is missing its triage job")
        same_payload = (
            existing["title"] == title
            and existing["body"] == body
            and existing["metadata"] == stored_metadata
        )
        outcome: SubmitOutcome = "replayed" if same_payload else "conflict"
        return SubmitResult(_ticket_from_row(existing), _job_from_row(job_row), outcome)


def claim_jobs(
    conn: Connection,
    *,
    worker_id: str,
    batch_size: int,
    claim_timeout_seconds: int = DEFAULT_CLAIM_TIMEOUT_SECONDS,
) -> list[Job]:
    if batch_size < 1:
        raise QueueError("batch_size must be at least 1")
    claimed: list[Job] = []
    with conn.cursor(row_factory=dict_row) as cur:
        cur.execute(
            CLAIM_CANDIDATES_SQL,
            (batch_size, claim_timeout_seconds, batch_size, batch_size),
        )
        rows = cur.fetchall()
        for row in rows:
            if row["status"] == "in_progress":
                if row["retry_count"] >= row["max_retries"]:
                    cur.execute(
                        """
                        UPDATE triage_jobs
                        SET status = 'dead_letter',
                            updated_at = now()
                        WHERE id = %s
                        RETURNING *
                        """,
                        (row["id"],),
                    )
                    continue
                cur.execute(
                    """
                    UPDATE triage_jobs
                    SET status = 'in_progress',
                        retry_count = retry_count + 1,
                        claimed_at = now(),
                        claimed_by = %s,
                        updated_at = now()
                    WHERE id = %s
                    RETURNING *
                    """,
                    (worker_id, row["id"]),
                )
            else:
                cur.execute(
                    """
                    UPDATE triage_jobs
                    SET status = 'in_progress',
                        claimed_at = now(),
                        claimed_by = %s,
                        updated_at = now()
                    WHERE id = %s
                    RETURNING *
                    """,
                    (worker_id, row["id"]),
                )
            updated = cur.fetchone()
            if updated is None:
                raise QueueError("claimed job disappeared")
            claimed.append(_job_from_row(updated))
    return claimed


def complete_job(conn: Connection, job_id: UUID, worker_id: str) -> Job:
    row = _lock_owned_in_progress_job(conn, job_id, worker_id)
    with conn.cursor(row_factory=dict_row) as cur:
        cur.execute(
            """
            UPDATE triage_jobs
            SET status = 'completed',
                last_error = NULL,
                updated_at = now()
            WHERE id = %s
            RETURNING *
            """,
            (row["id"],),
        )
        updated = cur.fetchone()
    if updated is None:
        raise QueueError("job could not be completed")
    return _job_from_row(updated)


def fail_job(
    conn: Connection,
    job_id: UUID,
    worker_id: str,
    error: str,
    *,
    backoff_seconds: int,
) -> Job:
    row = _lock_owned_in_progress_job(conn, job_id, worker_id)
    next_retry_count = int(row["retry_count"]) + 1
    next_status = "dead_letter" if next_retry_count >= int(row["max_retries"]) else "failed"
    with conn.cursor(row_factory=dict_row) as cur:
        cur.execute(
            """
            UPDATE triage_jobs
            SET status = %s,
                retry_count = %s,
                last_error = %s,
                available_at = now() + make_interval(secs => %s),
                updated_at = now()
            WHERE id = %s
            RETURNING *
            """,
            (next_status, next_retry_count, error, backoff_seconds, row["id"]),
        )
        updated = cur.fetchone()
    if updated is None:
        raise QueueError("job could not be failed")
    return _job_from_row(updated)


def _lock_owned_in_progress_job(
    conn: Connection,
    job_id: UUID,
    worker_id: str,
) -> dict[str, Any]:
    with conn.cursor(row_factory=dict_row) as cur:
        cur.execute(
            "SELECT * FROM triage_jobs WHERE id = %s FOR UPDATE",
            (job_id,),
        )
        row = cur.fetchone()
    if row is None:
        raise QueueError("job not found")
    if row["status"] != "in_progress" or row["claimed_by"] != worker_id:
        raise QueueError("job is not owned by this worker")
    return row


def _ticket_from_row(row: dict[str, Any]) -> Ticket:
    metadata = row["metadata"]
    if not isinstance(metadata, dict):
        raise QueueError("ticket metadata must be an object")
    return Ticket(
        id=row["id"],
        idempotency_key=row["idempotency_key"],
        title=row["title"],
        body=row["body"],
        metadata=metadata,
        created_at=row["created_at"],
        updated_at=row["updated_at"],
    )


def _job_from_row(row: dict[str, Any]) -> Job:
    return Job(
        id=row["id"],
        ticket_id=row["ticket_id"],
        status=row["status"],
        retry_count=row["retry_count"],
        max_retries=row["max_retries"],
        available_at=row["available_at"],
        last_error=row["last_error"],
        claimed_at=row["claimed_at"],
        claimed_by=row["claimed_by"],
        created_at=row["created_at"],
        updated_at=row["updated_at"],
    )
