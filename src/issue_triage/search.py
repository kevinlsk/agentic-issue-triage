from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from typing import Any
from uuid import UUID

from pgvector import Vector
from pgvector.psycopg import register_vector
from psycopg import Connection
from psycopg.rows import dict_row
from psycopg.types.json import Jsonb

from issue_triage.telemetry import record_retrieval_hits, start_span

EMBEDDING_DIMENSIONS = 1024
SEARCHABLE_TABLES = {
    "historical_issues": "body",
    "documents": "content",
}


class SearchError(Exception):
    pass


@dataclass(frozen=True)
class SearchHit:
    id: UUID
    title: str
    content: str
    rrf_score: float
    vector_rank: int | None
    text_rank: int | None
    cosine_distance: float | None
    ts_rank: float | None
    metadata: dict[str, Any]


@dataclass
class _Candidate:
    id: UUID
    title: str
    content: str
    metadata: dict[str, Any]
    vector_rank: int | None = None
    text_rank: int | None = None
    cosine_distance: float | None = None
    ts_rank: float | None = None


def hybrid_search(
    conn: Connection,
    *,
    table: str,
    query_text: str,
    query_embedding: Sequence[float],
    metadata_filter: dict[str, Any] | None = None,
    limit: int = 10,
    candidate_k: int = 50,
    rrf_k: int = 60,
) -> list[SearchHit]:
    _require_searchable_table(table)
    _require_positive_limit(limit)
    embedding = _require_query_embedding(query_embedding)
    with start_span("triage.search", {"db.table": table, "db.system": "postgresql"}) as span:
        register_vector(conn)
        vector_rows = _vector_candidates(
            conn,
            table=table,
            query_embedding=embedding,
            metadata_filter=metadata_filter,
            candidate_k=candidate_k,
        )
        text_rows = _text_candidates(
            conn,
            table=table,
            query_text=query_text,
            metadata_filter=metadata_filter,
            candidate_k=candidate_k,
        )
        fused = _fuse_candidates(vector_rows, text_rows, rrf_k=rrf_k)
        fused.sort(key=lambda hit: (-hit.rrf_score, hit.id))
        hits = fused[:limit]
        span.set_attribute("retrieval.hit_count", len(hits))
        record_retrieval_hits(len(hits))
        return hits


def _require_searchable_table(table: str) -> str:
    content_column = SEARCHABLE_TABLES.get(table)
    if content_column is None:
        raise SearchError(
            "table must be 'historical_issues' or 'documents'"
        )
    return content_column


def _require_positive_limit(limit: int) -> None:
    if limit < 1:
        raise SearchError("limit must be at least 1")


def _require_query_embedding(query_embedding: Sequence[float]) -> list[float]:
    embedding = [float(value) for value in query_embedding]
    if len(embedding) != EMBEDDING_DIMENSIONS:
        raise SearchError(
            "query_embedding must have "
            f"{EMBEDDING_DIMENSIONS} dimensions, got {len(embedding)}"
        )
    return embedding


def vector_candidates_sql(
    table: str,
    *,
    metadata_filter: dict[str, Any] | None = None,
) -> str:
    content_column = _require_searchable_table(table)
    filter_sql, _filter_params = _metadata_clause(metadata_filter)
    return f"""
        SELECT id, title, {content_column} AS content, metadata,
               embedding <=> %s AS cosine_distance
        FROM {table}
        {filter_sql}
        ORDER BY embedding <=> %s
        LIMIT %s
    """


def vector_candidates_params(
    query_embedding: Sequence[float],
    *,
    metadata_filter: dict[str, Any] | None = None,
    candidate_k: int = 50,
) -> list[Any]:
    _filter_sql, filter_params = _metadata_clause(metadata_filter)
    bound = Vector(list(query_embedding))
    return [bound, *filter_params, bound, candidate_k]


def text_candidates_sql(
    table: str,
    *,
    metadata_filter: dict[str, Any] | None = None,
) -> str:
    content_column = _require_searchable_table(table)
    filter_sql, _filter_params = _metadata_clause(metadata_filter, prefix="AND")
    return f"""
        SELECT id, title, {content_column} AS content, metadata,
               ts_rank_cd(tsv, plainto_tsquery('english', %s)) AS ts_rank
        FROM {table}
        WHERE tsv @@ plainto_tsquery('english', %s)
        {filter_sql}
        ORDER BY ts_rank_cd(tsv, plainto_tsquery('english', %s)) DESC, id
        LIMIT %s
    """


def text_candidates_params(
    query_text: str,
    *,
    metadata_filter: dict[str, Any] | None = None,
    candidate_k: int = 50,
) -> list[Any]:
    _filter_sql, filter_params = _metadata_clause(metadata_filter, prefix="AND")
    return [query_text, query_text, *filter_params, query_text, candidate_k]


def _vector_candidates(
    conn: Connection,
    *,
    table: str,
    query_embedding: Sequence[float],
    metadata_filter: dict[str, Any] | None,
    candidate_k: int,
) -> list[dict[str, Any]]:
    sql = vector_candidates_sql(table, metadata_filter=metadata_filter)
    params = vector_candidates_params(
        query_embedding,
        metadata_filter=metadata_filter,
        candidate_k=candidate_k,
    )
    with conn.cursor(row_factory=dict_row) as cur:
        cur.execute(sql, params)
        return list(cur.fetchall())


def _text_candidates(
    conn: Connection,
    *,
    table: str,
    query_text: str,
    metadata_filter: dict[str, Any] | None,
    candidate_k: int,
) -> list[dict[str, Any]]:
    sql = text_candidates_sql(table, metadata_filter=metadata_filter)
    params = text_candidates_params(
        query_text,
        metadata_filter=metadata_filter,
        candidate_k=candidate_k,
    )
    with conn.cursor(row_factory=dict_row) as cur:
        cur.execute(sql, params)
        return list(cur.fetchall())


def _metadata_clause(
    metadata_filter: dict[str, Any] | None,
    *,
    prefix: str = "WHERE",
) -> tuple[str, list[Any]]:
    if metadata_filter is None:
        return "", []
    return f"{prefix} metadata @> %s", [Jsonb(metadata_filter)]


def _fuse_candidates(
    vector_rows: Sequence[dict[str, Any]],
    text_rows: Sequence[dict[str, Any]],
    *,
    rrf_k: int,
) -> list[SearchHit]:
    fused: dict[UUID, _Candidate] = {}
    for rank, row in enumerate(vector_rows, start=1):
        candidate = _candidate_from_row(row)
        candidate.vector_rank = rank
        candidate.cosine_distance = float(row["cosine_distance"])
        fused[candidate.id] = candidate
    for rank, row in enumerate(text_rows, start=1):
        existing = fused.get(row["id"])
        if existing is None:
            existing = _candidate_from_row(row)
            fused[existing.id] = existing
        existing.text_rank = rank
        existing.ts_rank = float(row["ts_rank"])
    hits: list[SearchHit] = []
    for candidate in fused.values():
        hits.append(
            SearchHit(
                id=candidate.id,
                title=candidate.title,
                content=candidate.content,
                rrf_score=_rrf_score(candidate, rrf_k),
                vector_rank=candidate.vector_rank,
                text_rank=candidate.text_rank,
                cosine_distance=candidate.cosine_distance,
                ts_rank=candidate.ts_rank,
                metadata=candidate.metadata,
            )
        )
    return hits


def _candidate_from_row(row: dict[str, Any]) -> _Candidate:
    metadata = row["metadata"]
    if not isinstance(metadata, dict):
        raise SearchError("search metadata must be an object")
    return _Candidate(
        id=row["id"],
        title=row["title"],
        content=row["content"],
        metadata=metadata,
    )


def _rrf_score(candidate: _Candidate, rrf_k: int) -> float:
    score = 0.0
    if candidate.vector_rank is not None:
        score += 1.0 / (rrf_k + candidate.vector_rank)
    if candidate.text_rank is not None:
        score += 1.0 / (rrf_k + candidate.text_rank)
    return score
