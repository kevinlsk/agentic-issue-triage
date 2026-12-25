from __future__ import annotations

import math
from collections.abc import Iterator, Sequence
from typing import Any

import psycopg
from pgvector.psycopg import register_vector
from psycopg import Connection
from psycopg.rows import dict_row

from issue_triage.corpus.chunking import chunk_markdown
from issue_triage.corpus.sources import DocumentRecord, IssueRecord
from issue_triage.embeddings import DeterministicEmbeddingProvider


class InMemoryCorpusSource:
    def __init__(
        self,
        issues: Sequence[IssueRecord] = (),
        documents: Sequence[DocumentRecord] = (),
    ) -> None:
        self._issues = list(issues)
        self._documents = list(documents)

    def closed_issues(self) -> Iterator[IssueRecord]:
        yield from self._issues

    def markdown_documents(self) -> Iterator[DocumentRecord]:
        yield from self._documents


class FailOnSecondTextEmbeddingProvider:
    def __init__(self) -> None:
        self.dimensions = 1024
        self._inner = DeterministicEmbeddingProvider()
        self._seen = 0

    def embed(self, texts: Sequence[str]) -> list[list[float]]:
        vectors: list[list[float]] = []
        for text in texts:
            self._seen += 1
            if self._seen >= 2:
                raise RuntimeError("embedding failed on the second text")
            vectors.extend(self._inner.embed([text]))
        return vectors


def make_issue(
    number: int,
    *,
    title: str = "Title",
    body: str = "Body text.",
    html_url: str | None = None,
    closed_at: str | None = "2024-01-02T03:04:05Z",
    labels: Sequence[str] = (),
) -> IssueRecord:
    return IssueRecord(
        number=number,
        title=title,
        body=body,
        html_url=html_url or f"https://github.com/pydantic/pydantic/issues/{number}",
        closed_at=closed_at,
        labels=tuple(labels),
    )


def markdown_with_chunk_count(count: int, *, token_prefix: str) -> str:
    if count == 0:
        return "   \n\t  \n"
    sections = [
        f"## {token_prefix}-{index}\n\n{token_prefix} body {index} uniquetoken{token_prefix}{index}"
        for index in range(count)
    ]
    return "\n\n".join(sections)


def make_document(
    source_path: str,
    chunk_count: int,
    *,
    token_prefix: str | None = None,
) -> DocumentRecord:
    prefix = token_prefix if token_prefix is not None else source_path.replace("/", "-")
    text = markdown_with_chunk_count(chunk_count, token_prefix=prefix)
    chunks = chunk_markdown(source_path, text)
    if len(chunks) != chunk_count:
        raise AssertionError(f"{source_path} produced {len(chunks)} chunks, expected {chunk_count}")
    return DocumentRecord(source_path=source_path, text=text)


def connect_ingest(url: str) -> Connection:
    connection = psycopg.connect(url, autocommit=False)
    register_vector(connection)
    return connection


def embedding_list(value: Any) -> list[float]:
    if hasattr(value, "to_list"):
        converted = value.to_list()
        return [float(item) for item in converted]
    if hasattr(value, "tolist"):
        converted = value.tolist()
        return [float(item) for item in converted]
    return [float(item) for item in value]


def cosine_similarity(left: Sequence[float], right: Sequence[float]) -> float:
    numerator = sum(a * b for a, b in zip(left, right, strict=True))
    left_norm = math.sqrt(sum(value * value for value in left))
    right_norm = math.sqrt(sum(value * value for value in right))
    return numerator / (left_norm * right_norm)


def count_rows(conn: Connection, table: str) -> int:
    row = conn.execute(f"SELECT count(*) FROM {table}").fetchone()
    assert row is not None
    return int(row[0])


def fetch_issue(conn: Connection, github_issue_number: int) -> dict[str, Any]:
    with conn.cursor(row_factory=dict_row) as cur:
        cur.execute(
            "SELECT * FROM historical_issues WHERE github_issue_number = %s",
            (github_issue_number,),
        )
        row = cur.fetchone()
    assert row is not None
    return row


def fetch_document(conn: Connection, source_path: str, chunk_index: int) -> dict[str, Any]:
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


def fetch_documents_for_path(conn: Connection, source_path: str) -> list[dict[str, Any]]:
    with conn.cursor(row_factory=dict_row) as cur:
        cur.execute(
            """
            SELECT * FROM documents
            WHERE source_path = %s
            ORDER BY chunk_index
            """,
            (source_path,),
        )
        return list(cur.fetchall())


def snapshot_issues(conn: Connection) -> list[tuple[Any, ...]]:
    rows = conn.execute(
        """
        SELECT id, github_issue_number, title, body, raw_labels, triage_category,
               resolution_summary, embedding, metadata, created_at, updated_at
        FROM historical_issues
        ORDER BY github_issue_number
        """
    ).fetchall()
    return [tuple(row) for row in rows]


def snapshot_documents(conn: Connection) -> list[tuple[Any, ...]]:
    rows = conn.execute(
        """
        SELECT id, source_path, chunk_index, title, content, embedding, metadata,
               created_at, updated_at
        FROM documents
        ORDER BY source_path, chunk_index
        """
    ).fetchall()
    return [tuple(row) for row in rows]


def duplicate_issue_numbers(conn: Connection) -> int:
    row = conn.execute(
        """
        SELECT count(*) FROM (
            SELECT github_issue_number
            FROM historical_issues
            GROUP BY github_issue_number
            HAVING count(*) > 1
        ) duplicates
        """
    ).fetchone()
    assert row is not None
    return int(row[0])


def duplicate_document_keys(conn: Connection) -> int:
    row = conn.execute(
        """
        SELECT count(*) FROM (
            SELECT source_path, chunk_index
            FROM documents
            GROUP BY source_path, chunk_index
            HAVING count(*) > 1
        ) duplicates
        """
    ).fetchone()
    assert row is not None
    return int(row[0])
