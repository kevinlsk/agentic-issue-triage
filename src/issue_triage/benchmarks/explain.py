from __future__ import annotations

import re
from pathlib import Path
from typing import Any

from alembic import command
from alembic.config import Config
from psycopg import Connection, sql
from psycopg.rows import dict_row

from issue_triage.db import connect
from issue_triage.embeddings.deterministic import DeterministicEmbeddingProvider
from issue_triage.queue.jobs import SELECT_CLAIM_SQL
from issue_triage.search.hybrid import hybrid_search_query
from issue_triage.tickets.persist import submit_ticket

TAXONOMY = (
    "bug",
    "feature_request",
    "documentation",
    "json_schema",
    "type_checking",
    "performance",
    "serialization",
    "other",
)


def run_benchmark(
    *,
    database_url: str,
    alembic_cfg: Config,
    output_path: Path,
    issue_count: int = 500,
    document_count: int = 200,
    queue_jobs: int = 100,
    seed: int = 42,
) -> None:
    command.upgrade(alembic_cfg, "head")
    conn = connect(database_url)
    try:
        _reset(conn)
        embeddings = DeterministicEmbeddingProvider()
        _seed_issues(conn, embeddings, issue_count, seed)
        _seed_documents(conn, embeddings, document_count, seed)
        _seed_jobs(conn, queue_jobs)
        conn.commit()
        conn.execute("ANALYZE historical_issues")
        conn.execute("ANALYZE documents")
        conn.execute("ANALYZE triage_jobs")
        conn.commit()
        environment = _environment(conn, issue_count, document_count, queue_jobs, seed)
        query = "json schema generation validation performance"
        query_embedding = embeddings.embed([query])[0]
        search_sql, search_params = hybrid_search_query(
            table="historical_issues",
            query_text=query,
            query_embedding=query_embedding,
            limit=10,
        )
        hybrid_default = _explain(conn, search_sql, search_params)
        hybrid_indexed = _explain(conn, search_sql, search_params, disable_seqscan=True)
        claim_default = _explain(conn, SELECT_CLAIM_SQL, (10,), rollback=True)
        claim_indexed = _explain(
            conn, SELECT_CLAIM_SQL, (10,), disable_seqscan=True, rollback=True
        )
        report = _render_report(
            environment=environment,
            hybrid_default=hybrid_default,
            hybrid_indexed=hybrid_indexed,
            claim_default=claim_default,
            claim_indexed=claim_indexed,
        )
        output_path.parent.mkdir(parents=True, exist_ok=True)
        output_path.write_text(report)
    finally:
        conn.close()


def _reset(conn: Connection) -> None:
    conn.execute(
        "TRUNCATE historical_issues, documents, triage_jobs, tickets RESTART IDENTITY CASCADE"
    )
    conn.commit()


def _seed_issues(
    conn: Connection,
    embeddings: DeterministicEmbeddingProvider,
    issue_count: int,
    seed: int,
) -> None:
    titles = [
        (
            f"Issue {index} {TAXONOMY[index % len(TAXONOMY)]} "
            "json schema generation validation performance"
        )
        for index in range(issue_count)
    ]
    bodies = [
        (
            f"Seed {seed} body {index} covering pydantic {TAXONOMY[index % len(TAXONOMY)]} "
            "json schema generation validation performance behaviour."
        )
        for index in range(issue_count)
    ]
    texts = [f"{title}\n{body}" for title, body in zip(titles, bodies, strict=True)]
    vectors = embeddings.embed(texts)
    for index, (title, body, vector) in enumerate(zip(titles, bodies, vectors, strict=True)):
        category = TAXONOMY[index % len(TAXONOMY)]
        conn.execute(
            """
            INSERT INTO historical_issues (
                github_issue_number, title, body, raw_labels, triage_category,
                resolution_summary, embedding, metadata
            ) VALUES (%s, %s, %s, %s::jsonb, %s, %s, %s, %s::jsonb)
            """,
            (
                index + 1,
                title,
                body,
                "[]",
                category,
                body[:240],
                vector,
                f'{{"repo": "pydantic/pydantic", "triage_category": "{category}", "seed": {seed}}}',
            ),
        )


def _seed_documents(
    conn: Connection,
    embeddings: DeterministicEmbeddingProvider,
    document_count: int,
    seed: int,
) -> None:
    contents = [
        f"Document chunk {index} seed {seed} about pydantic models json schema and serialization."
        for index in range(document_count)
    ]
    vectors = embeddings.embed(contents)
    for index, (content, vector) in enumerate(zip(contents, vectors, strict=True)):
        conn.execute(
            """
            INSERT INTO documents (
                source_path, chunk_index, title, content, embedding, metadata
            ) VALUES (%s, %s, %s, %s, %s, %s::jsonb)
            """,
            (
                f"docs/generated/chunk-{index}.md",
                0,
                f"Chunk {index}",
                content,
                vector,
                f'{{"repo": "pydantic/pydantic", "kind": "markdown", "seed": {seed}}}',
            ),
        )


def _seed_jobs(conn: Connection, queue_jobs: int) -> None:
    for index in range(queue_jobs):
        submit_ticket(
            conn,
            idempotency_key=f"bench-{index}",
            title=f"Ticket {index}",
            body="benchmark queue ticket",
        )


def _environment(
    conn: Connection,
    issue_count: int,
    document_count: int,
    queue_jobs: int,
    seed: int,
) -> dict[str, Any]:
    version = conn.execute("SHOW server_version").fetchone()
    pgvector = conn.execute(
        "SELECT extversion FROM pg_extension WHERE extname = 'vector'"
    ).fetchone()
    issues = conn.execute("SELECT count(*) FROM historical_issues").fetchone()
    documents = conn.execute("SELECT count(*) FROM documents").fetchone()
    jobs = conn.execute("SELECT count(*) FROM triage_jobs").fetchone()
    return {
        "postgres": version[0] if version else "",
        "pgvector": pgvector[0] if pgvector else "",
        "issues": issues[0] if issues else 0,
        "documents": documents[0] if documents else 0,
        "jobs": jobs[0] if jobs else 0,
        "issue_count": issue_count,
        "document_count": document_count,
        "queue_jobs": queue_jobs,
        "seed": seed,
    }


def _explain(
    conn: Connection,
    query: Any,
    params: tuple[Any, ...],
    *,
    disable_seqscan: bool = False,
    rollback: bool = False,
) -> str:
    conn.execute("BEGIN")
    try:
        if disable_seqscan:
            conn.execute("SET LOCAL enable_seqscan = off")
        explain_query = (
            sql.SQL("EXPLAIN (ANALYZE, BUFFERS) {}").format(query)
            if isinstance(query, sql.SQL) or isinstance(query, sql.Composed)
            else sql.SQL("EXPLAIN (ANALYZE, BUFFERS) " + str(query))
        )
        with conn.cursor(row_factory=dict_row) as cursor:
            cursor.execute(explain_query, params)
            rows = cursor.fetchall()
        lines = [str(next(iter(row.values()))) for row in rows]
        return _scrub_vectors("\n".join(lines))
    finally:
        conn.execute("ROLLBACK" if rollback or disable_seqscan else "COMMIT")


def _scrub_vectors(plan: str) -> str:
    return re.sub(
        r"'\[(?:-?\d+(?:\.\d+)?(?:,-?\d+(?:\.\d+)?)*)\]'::vector",
        "'[query-embedding]'::vector",
        plan,
    )


def _render_report(
    *,
    environment: dict[str, Any],
    hybrid_default: str,
    hybrid_indexed: str,
    claim_default: str,
    claim_indexed: str,
) -> str:
    return (
        "# Phase 1 EXPLAIN (ANALYZE, BUFFERS)\n\n"
        "## Environment\n\n"
        f"- PostgreSQL: {environment['postgres']}\n"
        f"- pgvector: {environment['pgvector']}\n"
        f"- seed: {environment['seed']}\n"
        f"- historical_issues: {environment['issues']} (requested {environment['issue_count']})\n"
        f"- documents: {environment['documents']} (requested {environment['document_count']})\n"
        f"- triage_jobs: {environment['jobs']} (requested {environment['queue_jobs']})\n\n"
        "## Hybrid search (planner defaults)\n\n"
        "```\n"
        "EXPLAIN (ANALYZE, BUFFERS)\n"
        f"{hybrid_default}\n"
        "```\n\n"
        "## Hybrid search (enable_seqscan = off)\n\n"
        "```\n"
        "EXPLAIN (ANALYZE, BUFFERS)\n"
        f"{hybrid_indexed}\n"
        "```\n\n"
        "## SKIP LOCKED claim (planner defaults)\n\n"
        "```\n"
        "EXPLAIN (ANALYZE, BUFFERS)\n"
        "SELECT ... FOR UPDATE SKIP LOCKED\n"
        f"{claim_default}\n"
        "```\n\n"
        "## SKIP LOCKED claim (enable_seqscan = off)\n\n"
        "```\n"
        "EXPLAIN (ANALYZE, BUFFERS)\n"
        "SELECT ... FOR UPDATE SKIP LOCKED\n"
        f"{claim_indexed}\n"
        "```\n"
    )
