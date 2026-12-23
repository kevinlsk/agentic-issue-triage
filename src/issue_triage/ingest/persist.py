from __future__ import annotations

from collections.abc import Iterator
from dataclasses import dataclass
from typing import Protocol

from psycopg import Connection
from psycopg.types.json import Json

from issue_triage.embeddings.protocol import EmbeddingProvider
from issue_triage.ingest.chunking import chunk_markdown
from issue_triage.ingest.sources import DocumentRecord, IssueRecord
from issue_triage.ingest.taxonomy import map_triage_category

DEFAULT_REPO = "pydantic/pydantic"


@dataclass(frozen=True)
class IngestStats:
    issues_upserted: int
    documents_upserted: int


class CorpusSource(Protocol):
    def closed_issues(self) -> Iterator[IssueRecord]: ...

    def markdown_documents(self) -> Iterator[DocumentRecord]: ...


def ingest_corpus(
    conn: Connection,
    source: CorpusSource,
    embeddings: EmbeddingProvider,
    repo: str = DEFAULT_REPO,
) -> IngestStats:
    issues = list(source.closed_issues())
    documents = list(source.markdown_documents())
    issues_upserted = _upsert_issues(conn, issues, embeddings, repo)
    documents_upserted = _upsert_documents(conn, documents, embeddings, repo)
    return IngestStats(issues_upserted=issues_upserted, documents_upserted=documents_upserted)


def _upsert_issues(
    conn: Connection,
    issues: list[IssueRecord],
    embeddings: EmbeddingProvider,
    repo: str,
) -> int:
    if not issues:
        return 0
    vectors = embeddings.embed([f"{issue.title}\n{issue.body}" for issue in issues])
    written = 0
    for issue, vector in zip(issues, vectors, strict=True):
        category = map_triage_category(issue.labels)
        conn.execute(
            """
            INSERT INTO historical_issues (
                github_issue_number, title, body, raw_labels, triage_category,
                resolution_summary, embedding, metadata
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
                updated_at = now()
            """,
            (
                issue.number,
                issue.title,
                issue.body,
                Json(list(issue.labels)),
                category,
                _resolution_summary(issue.body),
                vector,
                Json(
                    {
                        "repo": repo,
                        "html_url": issue.html_url,
                        "closed_at": issue.closed_at,
                        "triage_category": category,
                    }
                ),
            ),
        )
        written += 1
    return written


def _upsert_documents(
    conn: Connection,
    documents: list[DocumentRecord],
    embeddings: EmbeddingProvider,
    repo: str,
) -> int:
    chunks = [
        chunk
        for document in documents
        for chunk in chunk_markdown(document.source_path, document.text)
    ]
    if not chunks:
        return 0
    vectors = embeddings.embed([chunk.content for chunk in chunks])
    written = 0
    for chunk, vector in zip(chunks, vectors, strict=True):
        conn.execute(
            """
            INSERT INTO documents (
                source_path, chunk_index, title, content, embedding, metadata
            ) VALUES (
                %s, %s, %s, %s, %s, %s
            )
            ON CONFLICT (source_path, chunk_index) DO UPDATE SET
                title = EXCLUDED.title,
                content = EXCLUDED.content,
                embedding = EXCLUDED.embedding,
                metadata = EXCLUDED.metadata,
                updated_at = now()
            """,
            (
                chunk.source_path,
                chunk.chunk_index,
                chunk.title,
                chunk.content,
                vector,
                Json(
                    {
                        "repo": repo,
                        "kind": "markdown",
                        "source_path": chunk.source_path,
                    }
                ),
            ),
        )
        written += 1
    return written


def _resolution_summary(body: str) -> str:
    for line in body.split("\n"):
        stripped = line.strip()
        if stripped:
            return stripped[:240]
    return ""
