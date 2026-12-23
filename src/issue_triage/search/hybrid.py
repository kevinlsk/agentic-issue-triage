from __future__ import annotations

from dataclasses import dataclass
from typing import Any
from uuid import UUID

from psycopg import Connection, sql
from psycopg.rows import dict_row
from psycopg.types.json import Json

ALLOWED_TABLES = {
    "historical_issues": "body",
    "documents": "content",
}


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


def hybrid_search(
    conn: Connection,
    *,
    table: str,
    query_text: str,
    query_embedding: list[float],
    metadata_filter: dict[str, Any] | None = None,
    limit: int = 10,
    candidate_k: int = 50,
    rrf_k: int = 60,
) -> list[SearchHit]:
    query, params = hybrid_search_query(
        table=table,
        query_text=query_text,
        query_embedding=query_embedding,
        metadata_filter=metadata_filter,
        limit=limit,
        candidate_k=candidate_k,
        rrf_k=rrf_k,
    )
    with conn.cursor(row_factory=dict_row) as cursor:
        cursor.execute(query, params)
        rows = cursor.fetchall()
    return [_hit_from_row(row) for row in rows]


def hybrid_search_query(
    *,
    table: str,
    query_text: str,
    query_embedding: list[float],
    metadata_filter: dict[str, Any] | None = None,
    limit: int = 10,
    candidate_k: int = 50,
    rrf_k: int = 60,
) -> tuple[sql.Composed, tuple[Any, ...]]:
    if table not in ALLOWED_TABLES:
        raise ValueError(f"unsupported search table: {table}")
    content_column = sql.Identifier(ALLOWED_TABLES[table])
    table_ident = sql.Identifier(table)
    filter_value = Json(metadata_filter) if metadata_filter is not None else None
    query = sql.SQL(
        """
        WITH vector_hits AS (
            SELECT
                id,
                title,
                content,
                metadata,
                cosine_distance,
                row_number() OVER (ORDER BY cosine_distance, id) AS vector_rank
            FROM (
                SELECT
                    id,
                    title,
                    {content} AS content,
                    metadata,
                    embedding <=> %s::vector AS cosine_distance
                FROM {table}
                WHERE (%s::jsonb IS NULL OR metadata @> %s::jsonb)
                ORDER BY embedding <=> %s::vector
                LIMIT %s
            ) nearest
        ),
        text_hits AS (
            SELECT
                id,
                title,
                content,
                metadata,
                ts_rank,
                row_number() OVER (ORDER BY ts_rank DESC, id) AS text_rank
            FROM (
                SELECT
                    id,
                    title,
                    {content} AS content,
                    metadata,
                    ts_rank_cd(tsv, plainto_tsquery('english', %s)) AS ts_rank
                FROM {table}
                WHERE tsv @@ plainto_tsquery('english', %s)
                  AND (%s::jsonb IS NULL OR metadata @> %s::jsonb)
                ORDER BY ts_rank_cd(tsv, plainto_tsquery('english', %s)) DESC
                LIMIT %s
            ) matches
        )
        SELECT
            COALESCE(v.id, t.id) AS id,
            COALESCE(v.title, t.title) AS title,
            COALESCE(v.content, t.content) AS content,
            COALESCE(v.metadata, t.metadata) AS metadata,
            COALESCE(1.0 / (%s + v.vector_rank), 0)
                + COALESCE(1.0 / (%s + t.text_rank), 0) AS rrf_score,
            v.vector_rank,
            t.text_rank,
            v.cosine_distance,
            t.ts_rank
        FROM vector_hits v
        FULL OUTER JOIN text_hits t ON v.id = t.id
        ORDER BY rrf_score DESC, id ASC
        LIMIT %s
        """
    ).format(content=content_column, table=table_ident)
    params = (
        query_embedding,
        filter_value,
        filter_value,
        query_embedding,
        candidate_k,
        query_text,
        query_text,
        filter_value,
        filter_value,
        query_text,
        candidate_k,
        rrf_k,
        rrf_k,
        limit,
    )
    return query, params


def _hit_from_row(row: dict[str, Any]) -> SearchHit:
    metadata = row["metadata"]
    if not isinstance(metadata, dict):
        metadata = {}
    return SearchHit(
        id=row["id"],
        title=row["title"],
        content=row["content"],
        rrf_score=float(row["rrf_score"]),
        vector_rank=int(row["vector_rank"]) if row["vector_rank"] is not None else None,
        text_rank=int(row["text_rank"]) if row["text_rank"] is not None else None,
        cosine_distance=(
            float(row["cosine_distance"]) if row["cosine_distance"] is not None else None
        ),
        ts_rank=float(row["ts_rank"]) if row["ts_rank"] is not None else None,
        metadata=metadata,
    )
