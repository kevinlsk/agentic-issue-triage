from __future__ import annotations

from collections.abc import Sequence
from typing import Any
from uuid import UUID

from pgvector import Vector
from psycopg import Connection
from psycopg.rows import dict_row
from psycopg.types.json import Jsonb

from issue_triage.corpus.sources import DocumentRecord, IssueRecord
from issue_triage.embeddings import DeterministicEmbeddingProvider

DIMENSIONS = 1024
EMBEDDINGS = DeterministicEmbeddingProvider()
SEARCH_TABLES = ("historical_issues", "documents")


def embed_text(text: str) -> list[float]:
    return EMBEDDINGS.embed([text])[0]


def embed_issue(title: str, body: str) -> list[float]:
    return embed_text(f"{title}\n{body}")


def axis_vector(index: int, weight: float = 1.0) -> list[float]:
    vector = [0.0] * DIMENSIONS
    vector[index] = weight
    return vector


def mixed_vector(primary: int, secondary: int, primary_weight: float) -> list[float]:
    vector = [0.0] * DIMENSIONS
    vector[primary] = primary_weight
    vector[secondary] = 1.0 - primary_weight
    return vector


def make_issue(
    number: int,
    *,
    title: str,
    body: str,
    labels: Sequence[str] = (),
) -> IssueRecord:
    return IssueRecord(
        number=number,
        title=title,
        body=body,
        html_url=f"https://github.com/pydantic/pydantic/issues/{number}",
        closed_at="2024-01-02T03:04:05Z",
        labels=tuple(labels),
    )


def make_document(source_path: str, text: str) -> DocumentRecord:
    return DocumentRecord(source_path=source_path, text=text)


def insert_issue(
    conn: Connection,
    *,
    github_issue_number: int,
    title: str,
    body: str,
    embedding: Sequence[float],
    metadata: dict[str, Any] | None = None,
    row_id: UUID | None = None,
    triage_category: str = "other",
) -> UUID:
    stored_metadata = {} if metadata is None else metadata
    if row_id is None:
        row = conn.execute(
            """
            INSERT INTO historical_issues (
                github_issue_number, title, body, raw_labels, triage_category,
                embedding, metadata
            ) VALUES (%s, %s, %s, '[]'::jsonb, %s, %s, %s)
            RETURNING id
            """,
            (
                github_issue_number,
                title,
                body,
                triage_category,
                list(embedding),
                Jsonb(stored_metadata),
            ),
        ).fetchone()
    else:
        row = conn.execute(
            """
            INSERT INTO historical_issues (
                id, github_issue_number, title, body, raw_labels, triage_category,
                embedding, metadata
            ) VALUES (%s, %s, %s, %s, '[]'::jsonb, %s, %s, %s)
            RETURNING id
            """,
            (
                row_id,
                github_issue_number,
                title,
                body,
                triage_category,
                list(embedding),
                Jsonb(stored_metadata),
            ),
        ).fetchone()
    assert row is not None
    return row[0]


def insert_document(
    conn: Connection,
    *,
    source_path: str,
    chunk_index: int,
    title: str,
    content: str,
    embedding: Sequence[float],
    metadata: dict[str, Any] | None = None,
    row_id: UUID | None = None,
) -> UUID:
    stored_metadata = {} if metadata is None else metadata
    if row_id is None:
        row = conn.execute(
            """
            INSERT INTO documents (
                source_path, chunk_index, title, content, embedding, metadata
            ) VALUES (%s, %s, %s, %s, %s, %s)
            RETURNING id
            """,
            (
                source_path,
                chunk_index,
                title,
                content,
                list(embedding),
                Jsonb(stored_metadata),
            ),
        ).fetchone()
    else:
        row = conn.execute(
            """
            INSERT INTO documents (
                id, source_path, chunk_index, title, content, embedding, metadata
            ) VALUES (%s, %s, %s, %s, %s, %s, %s)
            RETURNING id
            """,
            (
                row_id,
                source_path,
                chunk_index,
                title,
                content,
                list(embedding),
                Jsonb(stored_metadata),
            ),
        ).fetchone()
    assert row is not None
    return row[0]


def fetch_issue_by_number(conn: Connection, github_issue_number: int) -> dict[str, Any]:
    with conn.cursor(row_factory=dict_row) as cur:
        cur.execute(
            "SELECT * FROM historical_issues WHERE github_issue_number = %s",
            (github_issue_number,),
        )
        row = cur.fetchone()
    assert row is not None
    return row


def fetch_document_by_path(
    conn: Connection,
    source_path: str,
    chunk_index: int = 0,
) -> dict[str, Any]:
    with conn.cursor(row_factory=dict_row) as cur:
        cur.execute(
            """
            SELECT * FROM documents
            WHERE source_path = %s AND chunk_index = %s
            """,
            (source_path, chunk_index),
        )
        row = cur.fetchone()
    assert row is not None
    return row


def vector_candidate_ranks(
    conn: Connection,
    table: str,
    query_embedding: Sequence[float],
    *,
    metadata_filter: dict[str, Any] | None = None,
    candidate_k: int = 50,
) -> dict[UUID, tuple[int, float]]:
    bound = Vector(list(query_embedding))
    filter_sql = ""
    params: list[Any] = [bound]
    if metadata_filter is not None:
        filter_sql = "WHERE metadata @> %s"
        params.append(Jsonb(metadata_filter))
    params.extend([bound, candidate_k])
    rows = conn.execute(
        f"""
        SELECT id, embedding <=> %s AS cosine_distance
        FROM {table}
        {filter_sql}
        ORDER BY embedding <=> %s, id
        LIMIT %s
        """,
        params,
    ).fetchall()
    ranked: dict[UUID, tuple[int, float]] = {}
    for index, row in enumerate(rows, start=1):
        ranked[row[0]] = (index, float(row[1]))
    return ranked


def text_candidate_ranks(
    conn: Connection,
    table: str,
    query_text: str,
    *,
    metadata_filter: dict[str, Any] | None = None,
    candidate_k: int = 50,
) -> dict[UUID, tuple[int, float]]:
    filter_sql = ""
    params: list[Any] = [query_text, query_text]
    if metadata_filter is not None:
        filter_sql = "AND metadata @> %s"
        params.append(Jsonb(metadata_filter))
    params.extend([query_text, candidate_k])
    rows = conn.execute(
        f"""
        SELECT id, ts_rank_cd(tsv, plainto_tsquery('english', %s)) AS ts_rank
        FROM {table}
        WHERE tsv @@ plainto_tsquery('english', %s)
        {filter_sql}
        ORDER BY ts_rank_cd(tsv, plainto_tsquery('english', %s)) DESC, id
        LIMIT %s
        """,
        params,
    ).fetchall()
    ranked: dict[UUID, tuple[int, float]] = {}
    for index, row in enumerate(rows, start=1):
        ranked[row[0]] = (index, float(row[1]))
    return ranked


def hit_ids(hits: Sequence[Any]) -> list[UUID]:
    return [hit.id for hit in hits]


def seed_ranked_issue_corpus(conn: Connection) -> dict[str, UUID]:
    query_embedding = embed_text("xylophone calibration")
    target = insert_issue(
        conn,
        github_issue_number=1,
        title="xylophone calibration",
        body="xylophone calibration procedure",
        embedding=query_embedding,
        metadata={"repo": "pydantic/pydantic", "kind": "issue"},
    )
    near = insert_issue(
        conn,
        github_issue_number=2,
        title="xylophone overview",
        body="overview of xylophone parts",
        embedding=mixed_vector(0, 1, 0.8),
        metadata={"repo": "pydantic/pydantic", "kind": "issue"},
    )
    far = insert_issue(
        conn,
        github_issue_number=3,
        title="banana smoothie",
        body="blend banana and milk",
        embedding=axis_vector(2),
        metadata={"repo": "other/other", "kind": "issue"},
    )
    return {"target": target, "near": near, "far": far}


def seed_ranked_document_corpus(conn: Connection) -> dict[str, UUID]:
    query_embedding = embed_text("xylophone calibration")
    target = insert_document(
        conn,
        source_path="docs/target.md",
        chunk_index=0,
        title="xylophone calibration",
        content="xylophone calibration procedure",
        embedding=query_embedding,
        metadata={"repo": "pydantic/pydantic", "kind": "markdown"},
    )
    near = insert_document(
        conn,
        source_path="docs/near.md",
        chunk_index=0,
        title="xylophone overview",
        content="overview of xylophone parts",
        embedding=mixed_vector(0, 1, 0.8),
        metadata={"repo": "pydantic/pydantic", "kind": "markdown"},
    )
    far = insert_document(
        conn,
        source_path="docs/far.md",
        chunk_index=0,
        title="banana smoothie",
        content="blend banana and milk",
        embedding=axis_vector(2),
        metadata={"repo": "other/other", "kind": "markdown"},
    )
    return {"target": target, "near": near, "far": far}
