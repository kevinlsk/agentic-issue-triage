from __future__ import annotations

from uuid import UUID, uuid4

import psycopg
import pytest
from alembic import command
from alembic.config import Config
from psycopg import Connection
from psycopg.errors import CheckViolation, DataError, ForeignKeyViolation, UniqueViolation

EXPECTED_TABLES = {"documents", "historical_issues", "tickets", "triage_jobs"}
UNIT_EMBEDDING = [0.0] * 1023 + [1.0]


def insert_document(
    conn: Connection,
    *,
    source_path: str,
    chunk_index: int,
    title: str = "title",
    content: str = "content",
) -> None:
    conn.execute(
        """
        INSERT INTO documents (source_path, chunk_index, title, content, embedding)
        VALUES (%s, %s, %s, %s, %s)
        """,
        (source_path, chunk_index, title, content, UNIT_EMBEDDING),
    )


def insert_historical_issue(
    conn: Connection,
    *,
    github_issue_number: int,
    title: str = "title",
    body: str = "body",
    triage_category: str = "other",
) -> None:
    conn.execute(
        """
        INSERT INTO historical_issues (
            github_issue_number, title, body, raw_labels, triage_category, embedding, metadata
        ) VALUES (
            %s, %s, %s, '[]'::jsonb, %s, %s, '{}'::jsonb
        )
        """,
        (github_issue_number, title, body, triage_category, UNIT_EMBEDDING),
    )


def insert_ticket(conn: Connection, *, idempotency_key: str) -> UUID:
    row = conn.execute(
        """
        INSERT INTO tickets (idempotency_key, title, body)
        VALUES (%s, 'title', 'body')
        RETURNING id
        """,
        (idempotency_key,),
    ).fetchone()
    assert row is not None
    return row[0]


def insert_triage_job(
    conn: Connection,
    *,
    ticket_id: UUID,
    status: str = "pending",
    retry_count: int = 0,
    max_retries: int = 3,
) -> UUID:
    row = conn.execute(
        """
        INSERT INTO triage_jobs (ticket_id, status, retry_count, max_retries)
        VALUES (%s, %s, %s, %s)
        RETURNING id
        """,
        (ticket_id, status, retry_count, max_retries),
    ).fetchone()
    assert row is not None
    return row[0]


def _public_table_names(conn: Connection) -> set[str]:
    rows = conn.execute(
        """
        SELECT table_name
        FROM information_schema.tables
        WHERE table_schema = 'public' AND table_type = 'BASE TABLE'
        """
    ).fetchall()
    return {row[0] for row in rows}


def test_clean_migration_round_trip(alembic_cfg: Config, migrated_database: str) -> None:
    try:
        command.downgrade(alembic_cfg, "base")
        with psycopg.connect(migrated_database) as conn:
            remaining = _public_table_names(conn)
        assert EXPECTED_TABLES.isdisjoint(remaining)
        command.upgrade(alembic_cfg, "head")
        with psycopg.connect(migrated_database) as conn:
            assert EXPECTED_TABLES.issubset(_public_table_names(conn))
    finally:
        command.upgrade(alembic_cfg, "head")


def _apply_invalid_field_value(
    field: str,
    operation: str,
    value: str | int,
    conn: Connection,
) -> None:
    if field == "historical_issues.triage_category" and operation == "INSERT":
        insert_historical_issue(
            conn,
            github_issue_number=1,
            triage_category=str(value),
        )
        return
    if field == "triage_jobs.status" and operation == "INSERT":
        ticket_id = insert_ticket(conn, idempotency_key="status-insert")
        insert_triage_job(conn, ticket_id=ticket_id, status=str(value))
        return
    if field == "triage_jobs.status" and operation == "UPDATE":
        ticket_id = insert_ticket(conn, idempotency_key="status-update")
        insert_triage_job(conn, ticket_id=ticket_id, status="pending")
        conn.execute(
            "UPDATE triage_jobs SET status = %s WHERE ticket_id = %s",
            (str(value), ticket_id),
        )
        return
    if field == "documents.chunk_index" and operation == "INSERT":
        insert_document(conn, source_path="docs/a.md", chunk_index=int(value))
        return
    if field == "triage_jobs.retry_count" and operation == "INSERT":
        ticket_id = insert_ticket(conn, idempotency_key="retry-count-insert")
        insert_triage_job(conn, ticket_id=ticket_id, retry_count=int(value))
        return
    if field == "triage_jobs.max_retries" and operation == "INSERT":
        ticket_id = insert_ticket(conn, idempotency_key="max-retries-insert")
        insert_triage_job(conn, ticket_id=ticket_id, max_retries=int(value))
        return
    raise AssertionError(f"unhandled case: {field} {operation}")


@pytest.mark.parametrize(
    ("field", "operation", "value"),
    [
        ("historical_issues.triage_category", "INSERT", "unknown_category"),
        ("triage_jobs.status", "INSERT", "unknown_status"),
        ("triage_jobs.status", "UPDATE", "unknown_status"),
        ("documents.chunk_index", "INSERT", -1),
        ("triage_jobs.retry_count", "INSERT", -1),
        ("triage_jobs.max_retries", "INSERT", 0),
    ],
)
def test_invalid_field_values_rejected_by_database_constraints(
    field: str,
    operation: str,
    value: str | int,
    conn: Connection,
) -> None:
    with pytest.raises(CheckViolation):
        _apply_invalid_field_value(field, operation, value, conn)
    conn.rollback()


def _insert_duplicate_unique_key(table: str, conn: Connection) -> None:
    if table == "documents":
        insert_document(conn, source_path="docs/a.md", chunk_index=0)
        insert_document(conn, source_path="docs/a.md", chunk_index=0)
        return
    if table == "historical_issues":
        insert_historical_issue(conn, github_issue_number=42)
        insert_historical_issue(conn, github_issue_number=42)
        return
    if table == "tickets":
        insert_ticket(conn, idempotency_key="same-key")
        insert_ticket(conn, idempotency_key="same-key")
        return
    ticket_id = insert_ticket(conn, idempotency_key="job-ticket")
    insert_triage_job(conn, ticket_id=ticket_id)
    insert_triage_job(conn, ticket_id=ticket_id)


@pytest.mark.parametrize(
    "table",
    ["documents", "historical_issues", "tickets", "triage_jobs"],
)
def test_duplicate_unique_keys_rejected(table: str, conn: Connection) -> None:
    with pytest.raises(UniqueViolation):
        _insert_duplicate_unique_key(table, conn)
    conn.rollback()


def test_deleting_a_ticket_cascades_to_its_triage_job(conn: Connection) -> None:
    ticket_id = insert_ticket(conn, idempotency_key="cascade-ticket")
    job_id = insert_triage_job(conn, ticket_id=ticket_id)
    conn.commit()
    conn.execute("DELETE FROM tickets WHERE id = %s", (ticket_id,))
    conn.commit()
    remaining = conn.execute(
        "SELECT id FROM triage_jobs WHERE id = %s",
        (job_id,),
    ).fetchone()
    assert remaining is None


def test_title_tokens_rank_higher_than_body_content_tokens_in_generated_tsvector(
    conn: Connection,
) -> None:
    insert_historical_issue(
        conn,
        github_issue_number=1,
        title="alpha xylophone",
        body="beta quetzal",
    )
    insert_document(
        conn,
        source_path="docs/a.md",
        chunk_index=0,
        title="alpha xylophone",
        content="beta quetzal",
    )
    conn.commit()
    queries = (
        """
        SELECT
            ts_rank_cd(tsv, plainto_tsquery('english', 'xylophone')),
            ts_rank_cd(tsv, plainto_tsquery('english', 'quetzal'))
        FROM historical_issues
        WHERE github_issue_number = 1
        """,
        """
        SELECT
            ts_rank_cd(tsv, plainto_tsquery('english', 'xylophone')),
            ts_rank_cd(tsv, plainto_tsquery('english', 'quetzal'))
        FROM documents
        WHERE source_path = 'docs/a.md'
        """,
    )
    for sql in queries:
        row = conn.execute(sql).fetchone()
        assert row is not None
        title_rank, body_rank = row
        assert title_rank > body_rank


def test_orphan_triage_jobs_rejected(conn: Connection) -> None:
    with pytest.raises(ForeignKeyViolation):
        insert_triage_job(conn, ticket_id=uuid4())
    conn.rollback()


def _insert_wrong_embedding_dimensions(table: str, conn: Connection) -> None:
    short_embedding = [0.0, 1.0, 0.0]
    if table == "documents":
        conn.execute(
            """
            INSERT INTO documents (source_path, chunk_index, title, content, embedding)
            VALUES (%s, %s, %s, %s, %s)
            """,
            ("docs/a.md", 0, "title", "content", short_embedding),
        )
        return
    conn.execute(
        """
        INSERT INTO historical_issues (
            github_issue_number, title, body, raw_labels,
            triage_category, embedding, metadata
        ) VALUES (
            %s, %s, %s, '[]'::jsonb, %s, %s, '{}'::jsonb
        )
        """,
        (1, "title", "body", "other", short_embedding),
    )


@pytest.mark.parametrize("table", ["documents", "historical_issues"])
def test_wrong_embedding_dimensions_rejected(table: str, conn: Connection) -> None:
    with pytest.raises(DataError):
        _insert_wrong_embedding_dimensions(table, conn)
    conn.rollback()
