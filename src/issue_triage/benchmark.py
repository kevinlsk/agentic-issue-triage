from __future__ import annotations

import argparse
import os
import random
import sys
from collections.abc import Sequence
from pathlib import Path
from typing import Any
from urllib.parse import parse_qs, urlparse, urlunparse

import psycopg
from alembic import command
from alembic.config import Config
from pgvector.psycopg import register_vector
from psycopg import Connection
from psycopg.types.json import Jsonb

from issue_triage.db import sqlalchemy_url
from issue_triage.embeddings import DeterministicEmbeddingProvider
from issue_triage.queue import (
    CLAIM_CANDIDATE_IDS_SQL,
    CLAIM_CANDIDATES_SQL,
    DEFAULT_CLAIM_TIMEOUT_SECONDS,
    submit_ticket,
)
from issue_triage.search import (
    hybrid_search,
    text_candidates_params,
    text_candidates_sql,
    vector_candidates_params,
    vector_candidates_sql,
)
from issue_triage.settings import Settings

DEFAULT_SEED = 42
DEFAULT_ISSUE_COUNT = 500
DEFAULT_DOCUMENT_COUNT = 200
DEFAULT_QUEUE_JOBS = 100
DEFAULT_OUTPUT = "benchmarks/m15-explain.md"
DEFAULT_DATABASE_URL = "postgresql://triage:triage@localhost:5432/triage"
QUERY_TEXT = "calibration procedure"
SEED_WORDS = (
    "validator",
    "schema",
    "serialization",
    "annotation",
    "benchmarktoken",
    "typing",
    "payload",
    "constraint",
)
SEARCH_TABLES = ("historical_issues", "documents")
CLAIM_BATCH_SIZE = 10
SEARCH_CANDIDATE_K = 50
TRUNCATE_TABLES = ("historical_issues", "documents", "tickets", "triage_jobs")
ANALYZE_TABLES = ("historical_issues", "documents", "triage_jobs")


class BenchmarkError(Exception):
    pass


def normalize_url(url: str) -> str:
    parsed = urlparse(url)
    return urlunparse(parsed._replace(path=parsed.path.rstrip("/"), fragment=""))


def database_name(url: str) -> str:
    return urlparse(url).path.lstrip("/")


def app_database_url() -> str:
    return os.environ.get("DATABASE_URL") or Settings().database_url or DEFAULT_DATABASE_URL


def benchmark_database_url() -> str | None:
    value = os.environ.get("BENCHMARK_DATABASE_URL")
    if value is None or value.strip() == "":
        return None
    return value


def target_database_url() -> str:
    dedicated = benchmark_database_url()
    if dedicated is not None:
        return dedicated
    return app_database_url()


def schema_from_url(url: str) -> str | None:
    query = parse_qs(urlparse(url).query)
    options = query.get("options", [])
    for option in options:
        compact = option.replace(" ", "")
        marker = "search_path="
        if marker in compact:
            return compact.split(marker, 1)[1].split(",", 1)[0]
    return None


def is_isolated_target(url: str) -> bool:
    name = database_name(url).lower()
    if "benchmark" in name:
        return True
    schema = schema_from_url(url)
    return schema is not None and "benchmark" in schema.lower()


def has_dedicated_benchmark_url() -> bool:
    dedicated = benchmark_database_url()
    if dedicated is None:
        return False
    return normalize_url(dedicated) != normalize_url(app_database_url())


def truncate_is_allowed(url: str, confirm_truncate: bool) -> bool:
    if is_isolated_target(url):
        return True
    dedicated = benchmark_database_url()
    return (
        confirm_truncate
        and dedicated is not None
        and has_dedicated_benchmark_url()
        and normalize_url(url) == normalize_url(dedicated)
    )


def project_root() -> Path:
    cwd = Path.cwd()
    if (cwd / "alembic.ini").is_file():
        return cwd
    for parent in Path(__file__).resolve().parents:
        if (parent / "alembic.ini").is_file():
            return parent
    raise BenchmarkError("alembic.ini was not found")


def migrate(database_url: str) -> None:
    root = project_root()
    os.environ["DATABASE_URL"] = database_url
    config = Config(str(root / "alembic.ini"))
    config.set_main_option("sqlalchemy.url", sqlalchemy_url(database_url))
    config.set_main_option("script_location", str(root / "alembic"))
    command.upgrade(config, "head")


def connect(database_url: str) -> Connection:
    connection = psycopg.connect(database_url)
    register_vector(connection)
    return connection


def truncate_benchmark_tables(conn: Connection) -> None:
    tables = ", ".join(TRUNCATE_TABLES)
    conn.execute(f"TRUNCATE {tables} RESTART IDENTITY CASCADE")


def seed_issues(
    conn: Connection,
    rng: random.Random,
    embeddings: DeterministicEmbeddingProvider,
    issue_count: int,
) -> None:
    records: list[tuple[int, str, str]] = []
    for index in range(issue_count):
        number = index + 1
        word = SEED_WORDS[rng.randrange(len(SEED_WORDS))]
        title = f"benchmark issue {number} {word}"
        body = (
            f"{title} discusses {word} calibration procedure "
            f"token {rng.randrange(1_000_000)}"
        )
        records.append((number, title, body))
    vectors = embeddings.embed([f"{title}\n{body}" for _number, title, body in records])
    for (number, title, body), vector in zip(records, vectors, strict=True):
        conn.execute(
            """
            INSERT INTO historical_issues (
                github_issue_number, title, body, raw_labels, triage_category,
                embedding, metadata
            ) VALUES (%s, %s, %s, %s, %s, %s, %s)
            """,
            (
                number,
                title,
                body,
                Jsonb(["bug"]),
                "bug",
                list(vector),
                Jsonb({"repo": "pydantic/pydantic", "kind": "issue"}),
            ),
        )


def seed_documents(
    conn: Connection,
    rng: random.Random,
    embeddings: DeterministicEmbeddingProvider,
    document_count: int,
) -> None:
    records: list[tuple[str, int, str, str]] = []
    for index in range(document_count):
        word = SEED_WORDS[rng.randrange(len(SEED_WORDS))]
        source_path = f"docs/benchmark/doc_{index:04d}.md"
        title = f"benchmark document {index} {word}"
        content = (
            f"{title} discusses {word} calibration procedure "
            f"token {rng.randrange(1_000_000)}"
        )
        records.append((source_path, 0, title, content))
    vectors = embeddings.embed(
        [f"{title}\n{content}" for _path, _chunk, title, content in records]
    )
    for (source_path, chunk_index, title, content), vector in zip(records, vectors, strict=True):
        conn.execute(
            """
            INSERT INTO documents (
                source_path, chunk_index, title, content, embedding, metadata
            ) VALUES (%s, %s, %s, %s, %s, %s)
            """,
            (
                source_path,
                chunk_index,
                title,
                content,
                list(vector),
                Jsonb({"repo": "pydantic/pydantic", "kind": "markdown"}),
            ),
        )


def seed_jobs(conn: Connection, seed: int, queue_jobs: int) -> None:
    for index in range(queue_jobs):
        submit_ticket(
            conn,
            idempotency_key=f"benchmark-{seed}-{index}",
            title=f"benchmark ticket {index}",
            body=f"benchmark ticket body {index} calibration procedure",
            metadata={"source": "benchmark", "seed": seed},
        )


def seed_corpus(
    conn: Connection,
    *,
    seed: int,
    issue_count: int,
    document_count: int,
    queue_jobs: int,
) -> None:
    rng = random.Random(seed)
    embeddings = DeterministicEmbeddingProvider()
    seed_issues(conn, rng, embeddings, issue_count)
    seed_documents(conn, rng, embeddings, document_count)
    seed_jobs(conn, seed, queue_jobs)


def analyze_tables(conn: Connection) -> None:
    for table in ANALYZE_TABLES:
        conn.execute(f"ANALYZE {table}")


def explain_query(conn: Connection, sql: str, params: Sequence[Any]) -> str:
    rows = conn.execute(f"EXPLAIN (ANALYZE, BUFFERS) {sql}", params).fetchall()
    return "\n".join(str(row[0]) for row in rows)


def query_embedding() -> list[float]:
    return DeterministicEmbeddingProvider().embed([QUERY_TEXT])[0]


def explain_hybrid_search(conn: Connection) -> str:
    embedding = query_embedding()
    sections: list[str] = []
    for table in SEARCH_TABLES:
        vector_plan = explain_query(
            conn,
            vector_candidates_sql(table),
            vector_candidates_params(embedding, candidate_k=SEARCH_CANDIDATE_K),
        )
        text_plan = explain_query(
            conn,
            text_candidates_sql(table),
            text_candidates_params(QUERY_TEXT, candidate_k=SEARCH_CANDIDATE_K),
        )
        sections.append(f"### {table} vector\n\n```\n{vector_plan}\n```")
        sections.append(f"### {table} text\n\n```\n{text_plan}\n```")
    return "\n\n".join(sections)


def explain_claim_query(conn: Connection) -> str:
    excluded: list[Any] = []
    candidate_params = (
        excluded,
        CLAIM_BATCH_SIZE,
        DEFAULT_CLAIM_TIMEOUT_SECONDS,
        excluded,
        CLAIM_BATCH_SIZE,
        CLAIM_BATCH_SIZE,
    )
    candidate_plan = explain_query(conn, CLAIM_CANDIDATE_IDS_SQL, candidate_params)
    candidate_rows = conn.execute(CLAIM_CANDIDATE_IDS_SQL, candidate_params).fetchall()
    candidate_ids = [row[0] for row in candidate_rows]
    lock_plan = explain_query(
        conn,
        CLAIM_CANDIDATES_SQL,
        (candidate_ids, DEFAULT_CLAIM_TIMEOUT_SECONDS),
    )
    return f"{candidate_plan}\n{lock_plan}"


def collect_plans(conn: Connection, *, disable_seqscan: bool) -> tuple[str, str]:
    with conn.transaction():
        if disable_seqscan:
            conn.execute("SET LOCAL enable_seqscan = off")
        hybrid_plan = explain_hybrid_search(conn)
        claim_plan = explain_claim_query(conn)
        raise psycopg.Rollback
    return hybrid_plan, claim_plan


def fetch_versions(conn: Connection) -> tuple[str, str]:
    version_row = conn.execute("SELECT version()").fetchone()
    extension_row = conn.execute(
        "SELECT extversion FROM pg_extension WHERE extname = 'vector'"
    ).fetchone()
    if version_row is None or extension_row is None:
        raise BenchmarkError("could not read PostgreSQL or pgvector version")
    return str(version_row[0]), str(extension_row[0])


def fetch_counts(conn: Connection) -> tuple[int, int, int]:
    issues = conn.execute("SELECT count(*) FROM historical_issues").fetchone()
    documents = conn.execute("SELECT count(*) FROM documents").fetchone()
    jobs = conn.execute("SELECT count(*) FROM triage_jobs").fetchone()
    if issues is None or documents is None or jobs is None:
        raise BenchmarkError("could not read seeded row counts")
    return int(issues[0]), int(documents[0]), int(jobs[0])


def render_report(
    *,
    postgres_version: str,
    pgvector_version: str,
    seed: int,
    issue_count: int,
    document_count: int,
    job_count: int,
    hybrid_plan: str,
    claim_plan: str,
    seqscan_hybrid_plan: str,
    seqscan_claim_plan: str,
) -> str:
    return "\n".join(
        [
            "# M15 Query Benchmarks",
            "",
            f"- PostgreSQL version: {postgres_version}",
            f"- pgvector extension version: {pgvector_version}",
            f"- seed: {seed}",
            f"- issues: {issue_count}",
            f"- documents: {document_count}",
            f"- jobs: {job_count}",
            "",
            "## Hybrid search EXPLAIN (ANALYZE, BUFFERS)",
            "",
            hybrid_plan,
            "",
            "## Claim query EXPLAIN (ANALYZE, BUFFERS)",
            "",
            "```",
            claim_plan,
            "```",
            "",
            "## Seqscan-disabled plans",
            "",
            "SET LOCAL enable_seqscan = off",
            "",
            "### Hybrid search",
            "",
            seqscan_hybrid_plan,
            "",
            "### Claim query",
            "",
            "```",
            seqscan_claim_plan,
            "```",
            "",
        ]
    )


def write_report(path: Path, content: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8")


def run_benchmark(
    *,
    seed: int,
    issue_count: int,
    document_count: int,
    queue_jobs: int,
    output: Path,
    confirm_truncate: bool,
) -> None:
    database_url = target_database_url()
    if not truncate_is_allowed(database_url, confirm_truncate):
        raise BenchmarkError(
            "refusing to truncate the default DATABASE_URL without "
            "--confirm-truncate and a dedicated BENCHMARK_DATABASE_URL"
        )
    migrate(database_url)
    with connect(database_url) as conn:
        truncate_benchmark_tables(conn)
        seed_corpus(
            conn,
            seed=seed,
            issue_count=issue_count,
            document_count=document_count,
            queue_jobs=queue_jobs,
        )
        conn.commit()
        analyze_tables(conn)
        conn.commit()
        hybrid_search(
            conn,
            table="historical_issues",
            query_text=QUERY_TEXT,
            query_embedding=query_embedding(),
        )
        hybrid_search(
            conn,
            table="documents",
            query_text=QUERY_TEXT,
            query_embedding=query_embedding(),
        )
        postgres_version, pgvector_version = fetch_versions(conn)
        issues, documents, jobs = fetch_counts(conn)
        hybrid_plan, claim_plan = collect_plans(conn, disable_seqscan=False)
        seqscan_hybrid_plan, seqscan_claim_plan = collect_plans(conn, disable_seqscan=True)
        write_report(
            output,
            render_report(
                postgres_version=postgres_version,
                pgvector_version=pgvector_version,
                seed=seed,
                issue_count=issues,
                document_count=documents,
                job_count=jobs,
                hybrid_plan=hybrid_plan,
                claim_plan=claim_plan,
                seqscan_hybrid_plan=seqscan_hybrid_plan,
                seqscan_claim_plan=seqscan_claim_plan,
            ),
        )


def parse_args(argv: Sequence[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(prog="python -m issue_triage.benchmark")
    parser.add_argument("--seed", type=int, default=DEFAULT_SEED)
    parser.add_argument("--issue-count", type=int, default=DEFAULT_ISSUE_COUNT)
    parser.add_argument("--document-count", type=int, default=DEFAULT_DOCUMENT_COUNT)
    parser.add_argument("--queue-jobs", type=int, default=DEFAULT_QUEUE_JOBS)
    parser.add_argument("--output", default=DEFAULT_OUTPUT)
    parser.add_argument("--confirm-truncate", action="store_true")
    return parser.parse_args(argv)


def main(argv: Sequence[str] | None = None) -> int:
    args = parse_args(argv)
    try:
        run_benchmark(
            seed=args.seed,
            issue_count=args.issue_count,
            document_count=args.document_count,
            queue_jobs=args.queue_jobs,
            output=Path(args.output),
            confirm_truncate=args.confirm_truncate,
        )
    except BenchmarkError as exc:
        sys.stderr.write(f"{exc}\n")
        return 1
    sys.stdout.write(f"wrote {args.output}\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
