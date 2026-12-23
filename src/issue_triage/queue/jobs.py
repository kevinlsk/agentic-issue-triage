from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Any, cast
from uuid import UUID

from psycopg import Connection
from psycopg.rows import dict_row

CLAIM_SQL = """
WITH picked AS (
    SELECT id
    FROM triage_jobs
    WHERE status IN ('pending', 'failed')
      AND available_at <= now()
      AND retry_count < max_retries
    ORDER BY available_at ASC, created_at ASC
    LIMIT %s
    FOR UPDATE SKIP LOCKED
)
UPDATE triage_jobs AS job
SET status = 'in_progress',
    claimed_at = now(),
    claimed_by = %s,
    updated_at = now()
FROM picked
WHERE job.id = picked.id
RETURNING job.id, job.ticket_id, job.status, job.retry_count, job.max_retries,
          job.available_at, job.last_error, job.claimed_at, job.claimed_by
"""

SELECT_CLAIM_SQL = """
SELECT id
FROM triage_jobs
WHERE status IN ('pending', 'failed')
  AND available_at <= now()
  AND retry_count < max_retries
ORDER BY available_at ASC, created_at ASC
LIMIT %s
FOR UPDATE SKIP LOCKED
"""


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


def claim_jobs(conn: Connection, *, worker_id: str, batch_size: int = 1) -> list[Job]:
    with conn.cursor(row_factory=dict_row) as cursor:
        cursor.execute(CLAIM_SQL, (batch_size, worker_id))
        rows = cursor.fetchall()
    conn.commit()
    return [_job_from_row(row) for row in rows]


def complete_job(conn: Connection, job_id: UUID) -> None:
    conn.execute(
        """
        UPDATE triage_jobs
        SET status = 'completed',
            last_error = NULL,
            updated_at = now()
        WHERE id = %s
        """,
        (job_id,),
    )


def fail_job(
    conn: Connection,
    job_id: UUID,
    error: str,
    backoff: timedelta,
) -> None:
    with conn.cursor(row_factory=dict_row) as cursor:
        cursor.execute(
            """
            SELECT retry_count, max_retries
            FROM triage_jobs
            WHERE id = %s
            FOR UPDATE
            """,
            (job_id,),
        )
        row = cursor.fetchone()
        if row is None:
            raise RuntimeError(f"job not found: {job_id}")
        retry_count = int(row["retry_count"]) + 1
        if retry_count >= int(row["max_retries"]):
            cursor.execute(
                """
                UPDATE triage_jobs
                SET status = 'dead_letter',
                    retry_count = %s,
                    last_error = %s,
                    updated_at = now()
                WHERE id = %s
                """,
                (retry_count, error, job_id),
            )
            return
        cursor.execute(
            """
            UPDATE triage_jobs
            SET status = 'failed',
                retry_count = %s,
                last_error = %s,
                available_at = now() + %s,
                updated_at = now()
            WHERE id = %s
            """,
            (retry_count, error, backoff, job_id),
        )


def _job_from_row(row: dict[str, Any]) -> Job:
    last_error = row["last_error"]
    claimed_by = row["claimed_by"]
    return Job(
        id=cast(UUID, row["id"]),
        ticket_id=cast(UUID, row["ticket_id"]),
        status=str(row["status"]),
        retry_count=int(cast(int, row["retry_count"])),
        max_retries=int(cast(int, row["max_retries"])),
        available_at=cast(datetime, row["available_at"]),
        last_error=None if last_error is None else str(last_error),
        claimed_at=cast(datetime | None, row["claimed_at"]),
        claimed_by=None if claimed_by is None else str(claimed_by),
    )
