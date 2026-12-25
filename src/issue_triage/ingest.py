from __future__ import annotations

from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from typing import Protocol

from pgvector.psycopg import register_vector
from psycopg import Connection
from psycopg.types.json import Jsonb

from issue_triage.corpus.chunking import Chunk, chunk_markdown
from issue_triage.corpus.sources import DocumentRecord, IssueRecord
from issue_triage.corpus.taxonomy import extract_resolution_summary, map_triage_category
from issue_triage.embeddings import EmbeddingProvider


class CorpusSource(Protocol):
    def closed_issues(self) -> Iterable[IssueRecord]: ...

    def markdown_documents(self) -> Iterable[DocumentRecord]: ...


@dataclass(frozen=True)
class IngestStats:
    issues_upserted: int
    documents_upserted: int
    documents_deleted: int


def ingest_corpus(
    conn: Connection,
    source: CorpusSource,
    embeddings: EmbeddingProvider,
    *,
    repo: str = "pydantic/pydantic",
) -> IngestStats:
    register_vector(conn)
    try:
        issues = list(source.closed_issues())
        documents = list(source.markdown_documents())
        chunks_by_path = _chunk_documents(documents)
        issue_vectors = _embed_texts(
            embeddings,
            [f"{issue.title}\n{issue.body}" for issue in issues],
        )
        flat_chunks = [chunk for chunks in chunks_by_path.values() for chunk in chunks]
        chunk_vectors = _embed_texts(
            embeddings,
            [f"{chunk.title}\n{chunk.content}" for chunk in flat_chunks],
        )
        for issue, vector in zip(issues, issue_vectors, strict=True):
            _upsert_issue(conn, issue, vector, repo)
        for chunk, vector in zip(flat_chunks, chunk_vectors, strict=True):
            _upsert_chunk(conn, chunk, vector, repo)
        documents_deleted = 0
        for source_path, chunks in chunks_by_path.items():
            documents_deleted += _delete_stale_chunks(conn, source_path, len(chunks))
        return IngestStats(
            issues_upserted=len(issues),
            documents_upserted=len(flat_chunks),
            documents_deleted=documents_deleted,
        )
    except Exception:
        conn.rollback()
        raise


def _chunk_documents(documents: Sequence[DocumentRecord]) -> dict[str, list[Chunk]]:
    chunks_by_path: dict[str, list[Chunk]] = {}
    for document in documents:
        chunks_by_path[document.source_path] = chunk_markdown(
            document.source_path,
            document.text,
        )
    return chunks_by_path


def _embed_texts(embeddings: EmbeddingProvider, texts: Sequence[str]) -> list[list[float]]:
    if not texts:
        return []
    vectors = embeddings.embed(texts)
    if len(vectors) != len(texts):
        raise ValueError("embedding provider returned the wrong number of vectors")
    return vectors


def _upsert_issue(
    conn: Connection,
    issue: IssueRecord,
    embedding: Sequence[float],
    repo: str,
) -> None:
    category = map_triage_category(issue.labels)
    conn.execute(
        """
        INSERT INTO historical_issues (
            github_issue_number,
            title,
            body,
            raw_labels,
            triage_category,
            resolution_summary,
            embedding,
            metadata
        ) VALUES (
            %s, %s, %s, %s, %s, %s, %s, %s
        )
        ON CONFLICT (github_issue_number) DO UPDATE SET
            title = EXCLUDED.title,
            body = EXCLUDED.body,
            raw_labels = EXCLUDED.raw_labels,
            triage_category = EXCLUDED.triage_category,
            resolution_summary = EXCLUDED.resolution_summary,
            embedding = EXCLUDED.embedding,
            metadata = EXCLUDED.metadata,
            updated_at = clock_timestamp()
        """,
        (
            issue.number,
            issue.title,
            issue.body,
            Jsonb(list(issue.labels)),
            category,
            extract_resolution_summary(issue.body),
            list(embedding),
            Jsonb(
                {
                    "repo": repo,
                    "html_url": issue.html_url,
                    "closed_at": issue.closed_at,
                    "triage_category": category,
                }
            ),
        ),
    )


def _upsert_chunk(
    conn: Connection,
    chunk: Chunk,
    embedding: Sequence[float],
    repo: str,
) -> None:
    conn.execute(
        """
        INSERT INTO documents (
            source_path,
            chunk_index,
            title,
            content,
            embedding,
            metadata
        ) VALUES (
            %s, %s, %s, %s, %s, %s
        )
        ON CONFLICT (source_path, chunk_index) DO UPDATE SET
            title = EXCLUDED.title,
            content = EXCLUDED.content,
            embedding = EXCLUDED.embedding,
            metadata = EXCLUDED.metadata,
            updated_at = clock_timestamp()
        """,
        (
            chunk.source_path,
            chunk.chunk_index,
            chunk.title,
            chunk.content,
            list(embedding),
            Jsonb({"repo": repo, "kind": "markdown"}),
        ),
    )


def _delete_stale_chunks(conn: Connection, source_path: str, keep_count: int) -> int:
    deleted = conn.execute(
        """
        DELETE FROM documents
        WHERE source_path = %s AND chunk_index >= %s
        """,
        (source_path, keep_count),
    ).rowcount
    if deleted is None or deleted < 0:
        return 0
    return deleted
