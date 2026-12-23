from __future__ import annotations

from dataclasses import dataclass
from typing import Any
from uuid import UUID

from psycopg import Connection
from psycopg.rows import dict_row
from psycopg.types.json import Json


@dataclass(frozen=True)
class Ticket:
    id: UUID
    idempotency_key: str
    title: str
    body: str
    metadata: dict[str, Any]


def submit_ticket(
    conn: Connection,
    *,
    idempotency_key: str,
    title: str,
    body: str,
    metadata: dict[str, Any] | None = None,
) -> Ticket:
    payload = metadata or {}
    with conn.cursor(row_factory=dict_row) as cursor:
        cursor.execute(
            """
            INSERT INTO tickets (idempotency_key, title, body, metadata)
            VALUES (%s, %s, %s, %s)
            ON CONFLICT (idempotency_key) DO NOTHING
            RETURNING id, idempotency_key, title, body, metadata
            """,
            (idempotency_key, title, body, Json(payload)),
        )
        row = cursor.fetchone()
        if row is None:
            cursor.execute(
                """
                SELECT id, idempotency_key, title, body, metadata
                FROM tickets
                WHERE idempotency_key = %s
                """,
                (idempotency_key,),
            )
            row = cursor.fetchone()
        if row is None:
            raise RuntimeError(f"ticket missing for idempotency_key={idempotency_key}")
        cursor.execute(
            """
            INSERT INTO triage_jobs (ticket_id)
            VALUES (%s)
            ON CONFLICT (ticket_id) DO NOTHING
            """,
            (row["id"],),
        )
    return Ticket(
        id=row["id"],
        idempotency_key=row["idempotency_key"],
        title=row["title"],
        body=row["body"],
        metadata=row["metadata"] if isinstance(row["metadata"], dict) else {},
    )
