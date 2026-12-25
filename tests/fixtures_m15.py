from __future__ import annotations

import os
import subprocess
import sys
from collections.abc import Sequence
from pathlib import Path
from typing import Any
from urllib.parse import urlparse, urlunparse

import psycopg
import pytest
from pgvector.psycopg import register_vector
from psycopg import Connection
from psycopg.types.json import Jsonb

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_APP_DATABASE_URL = "postgresql://triage:triage@localhost:5432/triage"
BENCHMARK_DATABASE_NAME = "triage_benchmark"
UNMIGRATED_DATABASE_NAME = "triage_benchmark_unmigrated"


def app_database_url() -> str:
    return os.environ.get("DATABASE_URL", DEFAULT_APP_DATABASE_URL)


def replace_database_name(url: str, database_name: str) -> str:
    parsed = urlparse(url)
    return urlunparse(parsed._replace(path=f"/{database_name}"))


def admin_database_url() -> str:
    return replace_database_name(app_database_url(), "postgres")


def benchmark_database_url() -> str:
    return replace_database_name(app_database_url(), BENCHMARK_DATABASE_NAME)


def unmigrated_database_url() -> str:
    return replace_database_name(app_database_url(), UNMIGRATED_DATABASE_NAME)


def ensure_database(database_name: str) -> None:
    with psycopg.connect(admin_database_url(), autocommit=True) as admin:
        row = admin.execute(
            "SELECT 1 FROM pg_database WHERE datname = %s",
            (database_name,),
        ).fetchone()
        if row is None:
            admin.execute(f'CREATE DATABASE "{database_name}"')


def drop_database(database_name: str) -> None:
    with psycopg.connect(admin_database_url(), autocommit=True) as admin:
        admin.execute(
            """
            SELECT pg_terminate_backend(pid)
            FROM pg_stat_activity
            WHERE datname = %s AND pid <> pg_backend_pid()
            """,
            (database_name,),
        )
        admin.execute(f'DROP DATABASE IF EXISTS "{database_name}"')


def recreate_database(database_name: str) -> str:
    drop_database(database_name)
    ensure_database(database_name)
    return replace_database_name(app_database_url(), database_name)


@pytest.fixture
def benchmark_database() -> str:
    ensure_database(BENCHMARK_DATABASE_NAME)
    return benchmark_database_url()


@pytest.fixture
def unmigrated_benchmark_database() -> str:
    return recreate_database(UNMIGRATED_DATABASE_NAME)


def run_benchmark(
    *args: str,
    benchmark_url: str | None = None,
    database_url: str | None = None,
    extra_env: dict[str, str] | None = None,
    unset_benchmark_url: bool = False,
) -> subprocess.CompletedProcess[str]:
    env = os.environ.copy()
    env["DATABASE_URL"] = database_url if database_url is not None else app_database_url()
    env.pop("AWS_ACCESS_KEY_ID", None)
    env.pop("AWS_SECRET_ACCESS_KEY", None)
    env.pop("AWS_SESSION_TOKEN", None)
    env.pop("AWS_PROFILE", None)
    if unset_benchmark_url:
        env.pop("BENCHMARK_DATABASE_URL", None)
    elif benchmark_url is not None:
        env["BENCHMARK_DATABASE_URL"] = benchmark_url
    if extra_env is not None:
        env.update(extra_env)
    return subprocess.run(
        [sys.executable, "-m", "issue_triage.benchmark", *args],
        cwd=ROOT,
        env=env,
        capture_output=True,
        text=True,
        check=False,
    )


def connect(url: str) -> Connection:
    connection = psycopg.connect(url)
    register_vector(connection)
    return connection


def count_rows(conn: Connection, table: str) -> int:
    row = conn.execute(f"SELECT count(*) FROM {table}").fetchone()
    assert row is not None
    return int(row[0])


def table_counts(url: str) -> dict[str, int]:
    with connect(url) as conn:
        return {
            "historical_issues": count_rows(conn, "historical_issues"),
            "documents": count_rows(conn, "documents"),
            "tickets": count_rows(conn, "tickets"),
            "triage_jobs": count_rows(conn, "triage_jobs"),
        }


def fetch_issue_numbers(conn: Connection) -> set[int]:
    rows = conn.execute("SELECT github_issue_number FROM historical_issues").fetchall()
    return {int(row[0]) for row in rows}


def fetch_document_keys(conn: Connection) -> set[tuple[str, int]]:
    rows = conn.execute("SELECT source_path, chunk_index FROM documents").fetchall()
    return {(str(row[0]), int(row[1])) for row in rows}


def fetch_issue_embedding_sample(conn: Connection) -> dict[str, Any]:
    row = conn.execute(
        """
        SELECT title, body, embedding
        FROM historical_issues
        ORDER BY github_issue_number
        LIMIT 1
        """
    ).fetchone()
    assert row is not None
    embedding = row[2]
    if hasattr(embedding, "to_list"):
        values = [float(value) for value in embedding.to_list()]
    else:
        values = [float(value) for value in list(embedding)]
    return {"title": str(row[0]), "body": str(row[1]), "embedding": values}


def last_analyze_times(url: str) -> dict[str, Any]:
    with connect(url) as conn:
        rows = conn.execute(
            """
            SELECT relname, last_analyze
            FROM pg_stat_user_tables
            WHERE relname IN ('historical_issues', 'documents', 'triage_jobs')
            """
        ).fetchall()
    return {str(row[0]): row[1] for row in rows}


def relation_exists(url: str, name: str) -> bool:
    with psycopg.connect(url) as conn:
        row = conn.execute("SELECT to_regclass(%s)", (name,)).fetchone()
    return row is not None and row[0] is not None


def seed_app_database_marker_rows(url: str) -> dict[str, int]:
    embedding = [0.0] * 1024
    embedding[0] = 1.0
    with connect(url) as conn:
        conn.execute(
            "TRUNCATE historical_issues, documents, triage_jobs, tickets RESTART IDENTITY CASCADE"
        )
        conn.execute(
            """
            INSERT INTO historical_issues (
                github_issue_number, title, body, raw_labels, triage_category,
                embedding, metadata
            ) VALUES (%s, %s, %s, '[]'::jsonb, 'other', %s, %s)
            """,
            (424242, "marker issue", "marker body", embedding, Jsonb({"marker": True})),
        )
        conn.execute(
            """
            INSERT INTO documents (
                source_path, chunk_index, title, content, embedding, metadata
            ) VALUES (%s, %s, %s, %s, %s, %s)
            """,
            (
                "docs/marker.md",
                0,
                "marker doc",
                "marker content",
                embedding,
                Jsonb({"marker": True}),
            ),
        )
        ticket = conn.execute(
            """
            INSERT INTO tickets (idempotency_key, title, body, metadata)
            VALUES (%s, %s, %s, %s)
            RETURNING id
            """,
            ("marker-key", "marker ticket", "marker ticket body", Jsonb({})),
        ).fetchone()
        assert ticket is not None
        conn.execute("INSERT INTO triage_jobs (ticket_id) VALUES (%s)", (ticket[0],))
        conn.commit()
        return {
            "historical_issues": count_rows(conn, "historical_issues"),
            "documents": count_rows(conn, "documents"),
            "tickets": count_rows(conn, "tickets"),
            "triage_jobs": count_rows(conn, "triage_jobs"),
        }


def embeddings_close(left: Sequence[float], right: Sequence[float], tol: float = 1e-6) -> bool:
    if len(left) != len(right):
        return False
    return all(abs(a - b) <= tol for a, b in zip(left, right, strict=True))


def seqscan_disabled_section(report: str) -> str:
    lowered = report.lower()
    marker = "seqscan-disabled"
    start = lowered.find(marker)
    assert start != -1
    rest = report[start:]
    next_heading = rest.find("\n## ", 1)
    if next_heading == -1:
        return rest
    return rest[:next_heading]
