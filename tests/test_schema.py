from __future__ import annotations

from alembic import command
from alembic.config import Config
from psycopg import Connection

EXPECTED_TABLES = {"documents", "historical_issues", "tickets", "triage_jobs"}
TAXONOMY = {
    "bug",
    "feature_request",
    "documentation",
    "json_schema",
    "type_checking",
    "performance",
    "serialization",
    "other",
}
JOB_STATUSES = {"pending", "in_progress", "completed", "failed", "dead_letter"}


def _relation_names(conn: Connection) -> set[str]:
    rows = conn.execute(
        """
        SELECT relname
        FROM pg_class
        WHERE relkind = 'r'
          AND relnamespace = 'public'::regnamespace
        """
    ).fetchall()
    return {row[0] for row in rows}


def _index_defs(conn: Connection, table: str) -> dict[str, str]:
    rows = conn.execute(
        """
        SELECT indexname, indexdef
        FROM pg_indexes
        WHERE schemaname = 'public' AND tablename = %s
        """,
        (table,),
    ).fetchall()
    return {row[0]: row[1] for row in rows}


def _generated_flag(conn: Connection, table: str, column: str) -> str:
    row = conn.execute(
        """
        SELECT a.attgenerated
        FROM pg_attribute a
        JOIN pg_class c ON c.oid = a.attrelid
        JOIN pg_namespace n ON n.oid = c.relnamespace
        WHERE n.nspname = 'public'
          AND c.relname = %s
          AND a.attname = %s
        """,
        (table, column),
    ).fetchone()
    assert row is not None
    return row[0]


def _format_type(conn: Connection, table: str, column: str) -> str:
    row = conn.execute(
        """
        SELECT format_type(a.atttypid, a.atttypmod)
        FROM pg_attribute a
        JOIN pg_class c ON c.oid = a.attrelid
        JOIN pg_namespace n ON n.oid = c.relnamespace
        WHERE n.nspname = 'public'
          AND c.relname = %s
          AND a.attname = %s
        """,
        (table, column),
    ).fetchone()
    assert row is not None
    return row[0]


def _check_clause(conn: Connection, name: str) -> str:
    row = conn.execute(
        """
        SELECT pg_get_constraintdef(oid)
        FROM pg_constraint
        WHERE conname = %s
        """,
        (name,),
    ).fetchone()
    assert row is not None
    return row[0]


def test_vector_extension_is_installed(conn: Connection) -> None:
    row = conn.execute(
        "SELECT extname, extversion FROM pg_extension WHERE extname = 'vector'"
    ).fetchone()
    assert row is not None
    assert row[0] == "vector"


def test_upgrade_creates_required_tables_and_types(conn: Connection) -> None:
    assert EXPECTED_TABLES.issubset(_relation_names(conn))
    assert _format_type(conn, "documents", "embedding") == "vector(1024)"
    assert _format_type(conn, "historical_issues", "embedding") == "vector(1024)"
    assert _generated_flag(conn, "documents", "tsv") == "s"
    assert _generated_flag(conn, "historical_issues", "tsv") == "s"


def test_unique_keys_exist(conn: Connection) -> None:
    rows = conn.execute(
        """
        SELECT con.conname
        FROM pg_constraint con
        JOIN pg_class rel ON rel.oid = con.conrelid
        JOIN pg_namespace nsp ON nsp.oid = rel.relnamespace
        WHERE con.contype = 'u'
          AND nsp.nspname = 'public'
          AND rel.relname IN ('documents', 'historical_issues', 'tickets', 'triage_jobs')
        """
    ).fetchall()
    names = {row[0] for row in rows}
    assert "documents_source_chunk_key" in names
    assert "historical_issues_github_issue_number_key" in names
    assert "tickets_idempotency_key_key" in names
    assert "triage_jobs_ticket_id_key" in names


def test_hnsw_and_gin_indexes(conn: Connection) -> None:
    documents = _index_defs(conn, "documents")
    issues = _index_defs(conn, "historical_issues")
    jobs = _index_defs(conn, "triage_jobs")
    assert "hnsw" in documents["documents_embedding_hnsw"].lower()
    assert "vector_cosine_ops" in documents["documents_embedding_hnsw"]
    assert "gin" in documents["documents_tsv_gin"].lower()
    assert "gin" in documents["documents_metadata_gin"].lower()
    assert "jsonb_path_ops" in documents["documents_metadata_gin"]
    assert "hnsw" in issues["historical_issues_embedding_hnsw"].lower()
    assert "gin" in issues["historical_issues_tsv_gin"].lower()
    assert "gin" in issues["historical_issues_metadata_gin"].lower()
    assert "triage_jobs_claim_idx" in jobs
    assert "available_at" in jobs["triage_jobs_claim_idx"]


def test_check_constraints_encode_taxonomy_and_job_status(conn: Connection) -> None:
    category = _check_clause(conn, "historical_issues_triage_category_check").lower()
    status = _check_clause(conn, "triage_jobs_status_check").lower()
    for value in TAXONOMY:
        assert value in category
    for value in JOB_STATUSES:
        assert value in status


def test_generated_tsv_weights_title_over_body(conn: Connection) -> None:
    conn.execute(
        """
        INSERT INTO historical_issues (
            github_issue_number, title, body, raw_labels, triage_category, embedding, metadata
        ) VALUES (
            1, 'alpha unique-title-token', 'beta unique-body-token', '[]'::jsonb, 'other',
            %s, '{}'::jsonb
        )
        """,
        ([0.0] * 1023 + [1.0],),
    )
    conn.commit()
    title_rank = conn.execute(
        """
        SELECT ts_rank_cd(tsv, plainto_tsquery('english', 'unique-title-token'))
        FROM historical_issues WHERE github_issue_number = 1
        """
    ).fetchone()
    body_rank = conn.execute(
        """
        SELECT ts_rank_cd(tsv, plainto_tsquery('english', 'unique-body-token'))
        FROM historical_issues WHERE github_issue_number = 1
        """
    ).fetchone()
    assert title_rank is not None and body_rank is not None
    assert title_rank[0] > body_rank[0]


def test_alembic_downgrade_and_upgrade_round_trip(alembic_cfg: Config, conn: Connection) -> None:
    command.downgrade(alembic_cfg, "base")
    remaining = _relation_names(conn)
    assert not EXPECTED_TABLES.intersection(remaining)
    command.upgrade(alembic_cfg, "head")
    assert EXPECTED_TABLES.issubset(_relation_names(conn))
