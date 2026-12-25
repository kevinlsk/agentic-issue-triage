from __future__ import annotations

import threading
from concurrent.futures import ThreadPoolExecutor

import pytest
from psycopg import Connection
from psycopg.errors import UniqueViolation

from fixtures_m5 import (
    FailOnSecondTextEmbeddingProvider,
    InMemoryCorpusSource,
    connect_ingest,
    cosine_similarity,
    count_rows,
    duplicate_document_keys,
    duplicate_issue_numbers,
    embedding_list,
    fetch_document,
    fetch_documents_for_path,
    fetch_issue,
    make_document,
    make_issue,
    snapshot_documents,
    snapshot_issues,
)
from issue_triage.corpus.chunking import chunk_markdown
from issue_triage.corpus.taxonomy import extract_resolution_summary, map_triage_category
from issue_triage.embeddings import DeterministicEmbeddingProvider
from issue_triage.ingest import ingest_corpus


def test_re_ingesting_an_unchanged_corpus_keeps_row_counts_stable(conn: Connection) -> None:
    issues = [make_issue(1), make_issue(2, title="Second")]
    documents = [make_document("docs/a.md", 2), make_document("docs/b.md", 1)]
    source = InMemoryCorpusSource(issues, documents)
    embeddings = DeterministicEmbeddingProvider()
    expected_chunks = sum(len(chunk_markdown(doc.source_path, doc.text)) for doc in documents)
    first = ingest_corpus(conn, source, embeddings)
    conn.commit()
    second = ingest_corpus(conn, source, embeddings)
    conn.commit()
    assert count_rows(conn, "historical_issues") == len(issues)
    assert count_rows(conn, "documents") == expected_chunks
    assert duplicate_issue_numbers(conn) == 0
    assert duplicate_document_keys(conn) == 0
    assert first.issues_upserted == len(issues)
    assert second.issues_upserted == len(issues)


def test_existing_issue_and_chunk_primary_keys_are_preserved_on_upsert(conn: Connection) -> None:
    issue = make_issue(42, title="Original", body="Original body.")
    document = make_document("docs/a.md", 1, token_prefix="keep")
    source = InMemoryCorpusSource([issue], [document])
    embeddings = DeterministicEmbeddingProvider()
    ingest_corpus(conn, source, embeddings)
    conn.commit()
    issue_row = fetch_issue(conn, 42)
    chunk_row = fetch_document(conn, "docs/a.md", 0)
    issue_id = issue_row["id"]
    chunk_id = chunk_row["id"]
    issue_created = issue_row["created_at"]
    chunk_created = chunk_row["created_at"]
    unchanged = ingest_corpus(conn, source, embeddings)
    conn.commit()
    changed_issue = make_issue(42, title="Changed", body="Changed body.")
    changed_document = make_document("docs/a.md", 1, token_prefix="changed")
    changed = ingest_corpus(
        conn,
        InMemoryCorpusSource([changed_issue], [changed_document]),
        embeddings,
    )
    conn.commit()
    issue_after = fetch_issue(conn, 42)
    chunk_after = fetch_document(conn, "docs/a.md", 0)
    assert unchanged.issues_upserted == 1
    assert changed.documents_upserted == 1
    assert issue_after["id"] == issue_id
    assert chunk_after["id"] == chunk_id
    assert issue_after["created_at"] == issue_created
    assert chunk_after["created_at"] == chunk_created


def test_issuerecord_fields_map_onto_historical_issues_columns_and_metadata(
    conn: Connection,
) -> None:
    issue = make_issue(
        42,
        title="T",
        body="First paragraph.\n\nSecond.",
        html_url="https://github.com/pydantic/pydantic/issues/42",
        closed_at="2024-01-02T03:04:05Z",
        labels=("bug v2", "documentation"),
    )
    ingest_corpus(
        conn,
        InMemoryCorpusSource([issue], []),
        DeterministicEmbeddingProvider(),
        repo="pydantic/pydantic",
    )
    conn.commit()
    row = fetch_issue(conn, 42)
    assert row["github_issue_number"] == 42
    assert row["title"] == "T"
    assert row["body"] == issue.body
    assert row["raw_labels"] == ["bug v2", "documentation"]
    assert row["triage_category"] == map_triage_category(("bug v2", "documentation"))
    assert row["triage_category"] == "documentation"
    assert row["resolution_summary"] == extract_resolution_summary(issue.body)
    assert row["resolution_summary"] == "First paragraph."
    assert row["metadata"] == {
        "repo": "pydantic/pydantic",
        "html_url": "https://github.com/pydantic/pydantic/issues/42",
        "closed_at": "2024-01-02T03:04:05Z",
        "triage_category": "documentation",
    }


def test_documentrecord_chunks_store_markdown_metadata(conn: Connection) -> None:
    document = make_document("docs/a.md", 1, token_prefix="meta")
    chunks = chunk_markdown(document.source_path, document.text)
    assert len(chunks) == 1
    ingest_corpus(
        conn,
        InMemoryCorpusSource([], [document]),
        DeterministicEmbeddingProvider(),
        repo="pydantic/pydantic",
    )
    conn.commit()
    row = fetch_document(conn, "docs/a.md", 0)
    assert row["source_path"] == chunks[0].source_path
    assert row["chunk_index"] == chunks[0].chunk_index
    assert row["title"] == chunks[0].title
    assert row["content"] == chunks[0].content
    assert row["metadata"] == {"repo": "pydantic/pydantic", "kind": "markdown"}


def test_a_changed_issue_body_updates_body_tsv_embedding_and_updated_at(
    conn: Connection,
) -> None:
    embeddings = DeterministicEmbeddingProvider()
    original = make_issue(
        7,
        title="Alpha title",
        body="old body unique-token-alpha",
        labels=("bug v2",),
    )
    ingest_corpus(conn, InMemoryCorpusSource([original], []), embeddings)
    conn.commit()
    before = fetch_issue(conn, 7)
    updated = make_issue(
        7,
        title="Omega title",
        body="new body unique-token-omega",
        html_url="https://github.com/pydantic/pydantic/issues/7-updated",
        closed_at="2025-06-07T08:09:10Z",
        labels=("documentation",),
    )
    ingest_corpus(conn, InMemoryCorpusSource([updated], []), embeddings)
    conn.commit()
    after = fetch_issue(conn, 7)
    ranks = conn.execute(
        """
        SELECT
            ts_rank_cd(tsv, plainto_tsquery('english', 'unique-token-omega')),
            ts_rank_cd(tsv, plainto_tsquery('english', 'unique-token-alpha'))
        FROM historical_issues
        WHERE github_issue_number = 7
        """
    ).fetchone()
    assert ranks is not None
    new_vector = embeddings.embed([f"{updated.title}\n{updated.body}"])[0]
    old_vector = embeddings.embed([f"{original.title}\n{original.body}"])[0]
    stored = embedding_list(after["embedding"])
    assert after["body"] == "new body unique-token-omega"
    assert after["updated_at"] > after["created_at"]
    assert after["updated_at"] > before["updated_at"]
    assert ranks[0] > ranks[1]
    assert cosine_similarity(stored, new_vector) > cosine_similarity(stored, old_vector)
    assert after["title"] == "Omega title"
    assert after["raw_labels"] == ["documentation"]
    assert after["triage_category"] == map_triage_category(("documentation",))
    assert after["resolution_summary"] == extract_resolution_summary(updated.body)
    assert after["metadata"] == {
        "repo": "pydantic/pydantic",
        "html_url": "https://github.com/pydantic/pydantic/issues/7-updated",
        "closed_at": "2025-06-07T08:09:10Z",
        "triage_category": "documentation",
    }


def test_shrinking_a_document_drops_stale_higher_chunk_index_rows(conn: Connection) -> None:
    embeddings = DeterministicEmbeddingProvider()
    ingest_corpus(
        conn,
        InMemoryCorpusSource(
            [],
            [
                make_document("docs/a.md", 3, token_prefix="shrinka"),
                make_document("docs/b.md", 3, token_prefix="keepb"),
            ],
        ),
        embeddings,
    )
    conn.commit()
    stale_tokens = conn.execute(
        """
        SELECT content FROM documents
        WHERE source_path = 'docs/a.md' AND chunk_index IN (1, 2)
        """
    ).fetchall()
    assert len(stale_tokens) == 2
    ingest_corpus(
        conn,
        InMemoryCorpusSource([], [make_document("docs/a.md", 1, token_prefix="shrinka")]),
        embeddings,
    )
    conn.commit()
    remaining_a = fetch_documents_for_path(conn, "docs/a.md")
    remaining_b = fetch_documents_for_path(conn, "docs/b.md")
    assert [row["chunk_index"] for row in remaining_a] == [0]
    assert [row["chunk_index"] for row in remaining_b] == [0, 1, 2]
    search_rows = conn.execute(
        """
        SELECT source_path, chunk_index, content
        FROM documents
        WHERE tsv @@ plainto_tsquery('english', 'uniquetokenshrinka1')
           OR tsv @@ plainto_tsquery('english', 'uniquetokenshrinka2')
           OR content LIKE '%uniquetokenshrinka1%'
           OR content LIKE '%uniquetokenshrinka2%'
        """
    ).fetchall()
    assert search_rows == []


def test_an_empty_document_removes_prior_chunks_for_that_source_path(conn: Connection) -> None:
    embeddings = DeterministicEmbeddingProvider()
    ingest_corpus(
        conn,
        InMemoryCorpusSource(
            [],
            [
                make_document("docs/a.md", 2, token_prefix="emptya"),
                make_document("docs/b.md", 1, token_prefix="keepb"),
            ],
        ),
        embeddings,
    )
    conn.commit()
    ingest_corpus(
        conn,
        InMemoryCorpusSource([], [make_document("docs/a.md", 0)]),
        embeddings,
    )
    conn.commit()
    assert fetch_documents_for_path(conn, "docs/a.md") == []
    assert [row["chunk_index"] for row in fetch_documents_for_path(conn, "docs/b.md")] == [0]


def test_expanding_a_document_inserts_new_tail_chunks_without_deleting_existing_ones(
    conn: Connection,
) -> None:
    embeddings = DeterministicEmbeddingProvider()
    ingest_corpus(
        conn,
        InMemoryCorpusSource([], [make_document("docs/a.md", 1, token_prefix="expanda")]),
        embeddings,
    )
    conn.commit()
    stats = ingest_corpus(
        conn,
        InMemoryCorpusSource([], [make_document("docs/a.md", 2, token_prefix="expanda")]),
        embeddings,
    )
    conn.commit()
    rows = fetch_documents_for_path(conn, "docs/a.md")
    assert [(row["source_path"], row["chunk_index"]) for row in rows] == [
        ("docs/a.md", 0),
        ("docs/a.md", 1),
    ]
    assert stats.documents_deleted == 0


def test_a_previously_ingested_path_absent_from_a_later_run_is_kept(conn: Connection) -> None:
    embeddings = DeterministicEmbeddingProvider()
    ingest_corpus(
        conn,
        InMemoryCorpusSource(
            [],
            [
                make_document("docs/a.md", 1, token_prefix="keepa"),
                make_document("docs/b.md", 2, token_prefix="keepb"),
            ],
        ),
        embeddings,
    )
    conn.commit()
    before_b = snapshot_documents(conn)
    stats = ingest_corpus(
        conn,
        InMemoryCorpusSource([], [make_document("docs/a.md", 1, token_prefix="keepa")]),
        embeddings,
    )
    conn.commit()
    remaining_b = fetch_documents_for_path(conn, "docs/b.md")
    assert [row["chunk_index"] for row in remaining_b] == [0, 1]
    assert stats.documents_deleted == 0
    after_b = [row for row in snapshot_documents(conn) if row[1] == "docs/b.md"]
    original_b = [row for row in before_b if row[1] == "docs/b.md"]
    assert after_b == original_b


def test_ingeststats_reports_upserted_and_deleted_counts_accurately(conn: Connection) -> None:
    embeddings = DeterministicEmbeddingProvider()
    first_source = InMemoryCorpusSource(
        [make_issue(1, body="first issue"), make_issue(2, body="second issue")],
        [make_document("docs/a.md", 3, token_prefix="statsa")],
    )
    first = ingest_corpus(conn, first_source, embeddings)
    conn.commit()
    second_source = InMemoryCorpusSource(
        [
            make_issue(1, body="first issue updated"),
            make_issue(2, body="second issue"),
        ],
        [make_document("docs/a.md", 2, token_prefix="statsa")],
    )
    second = ingest_corpus(conn, second_source, embeddings)
    conn.commit()
    assert first.issues_upserted == 2
    assert first.documents_upserted == 3
    assert first.documents_deleted == 0
    assert second.issues_upserted == 2
    assert second.documents_upserted == 2
    assert second.documents_deleted == 1


def test_an_empty_source_is_a_clean_no_op(conn: Connection) -> None:
    embeddings = DeterministicEmbeddingProvider()
    ingest_corpus(
        conn,
        InMemoryCorpusSource(
            [make_issue(1)],
            [make_document("docs/a.md", 1, token_prefix="noop")],
        ),
        embeddings,
    )
    conn.commit()
    issues_before = snapshot_issues(conn)
    documents_before = snapshot_documents(conn)
    stats = ingest_corpus(conn, InMemoryCorpusSource([], []), embeddings)
    conn.commit()
    assert snapshot_issues(conn) == issues_before
    assert snapshot_documents(conn) == documents_before
    assert stats.issues_upserted == 0
    assert stats.documents_upserted == 0
    assert stats.documents_deleted == 0


def test_issues_only_and_documents_only_sources_do_not_touch_the_other_table(
    conn: Connection,
) -> None:
    embeddings = DeterministicEmbeddingProvider()
    ingest_corpus(
        conn,
        InMemoryCorpusSource(
            [make_issue(1, body="seed issue")],
            [make_document("docs/a.md", 1, token_prefix="seed")],
        ),
        embeddings,
    )
    conn.commit()
    documents_before = snapshot_documents(conn)
    ingest_corpus(
        conn,
        InMemoryCorpusSource([make_issue(2, body="issues only")], []),
        embeddings,
    )
    conn.commit()
    assert snapshot_documents(conn) == documents_before
    issues_before = snapshot_issues(conn)
    ingest_corpus(
        conn,
        InMemoryCorpusSource([], [make_document("docs/b.md", 1, token_prefix="docs-only")]),
        embeddings,
    )
    conn.commit()
    assert snapshot_issues(conn) == issues_before


def test_ingest_never_deletes_historical_issues_absent_from_the_current_source(
    conn: Connection,
) -> None:
    embeddings = DeterministicEmbeddingProvider()
    ingest_corpus(
        conn,
        InMemoryCorpusSource([make_issue(1), make_issue(2)], []),
        embeddings,
    )
    conn.commit()
    stats = ingest_corpus(
        conn,
        InMemoryCorpusSource([make_issue(1, body="only first remains in source")], []),
        embeddings,
    )
    conn.commit()
    assert fetch_issue(conn, 2)["github_issue_number"] == 2
    assert count_rows(conn, "historical_issues") == 2
    assert stats.issues_upserted == 1


def test_concurrent_upserts_of_the_same_issue_do_not_raise_uniqueviolation_to_the_caller(
    migrated_database: str,
    conn: Connection,
) -> None:
    source = InMemoryCorpusSource([make_issue(99, body="concurrent body")], [])
    embeddings = DeterministicEmbeddingProvider()
    barrier = threading.Barrier(2)
    errors: list[BaseException] = []

    def ingest_once() -> None:
        worker = connect_ingest(migrated_database)
        try:
            barrier.wait(timeout=10)
            ingest_corpus(worker, source, embeddings)
            worker.commit()
        except BaseException as exc:
            errors.append(exc)
            worker.rollback()
        finally:
            worker.close()

    with ThreadPoolExecutor(max_workers=2) as pool:
        futures = [pool.submit(ingest_once) for _ in range(2)]
        for future in futures:
            future.result(timeout=15)

    assert errors == []
    assert not any(isinstance(error, UniqueViolation) for error in errors)
    conn.commit()
    assert count_rows(conn, "historical_issues") == 1
    assert fetch_issue(conn, 99)["github_issue_number"] == 99


def test_a_failed_embedding_call_does_not_persist_a_partial_batch(conn: Connection) -> None:
    source = InMemoryCorpusSource(
        [make_issue(1, body="first"), make_issue(2, body="second")],
        [],
    )
    with pytest.raises(RuntimeError, match="embedding failed on the second text"):
        ingest_corpus(conn, source, FailOnSecondTextEmbeddingProvider())
    conn.rollback()
    assert count_rows(conn, "historical_issues") == 0


def test_an_empty_issue_body_is_stored_and_embedded_without_error(conn: Connection) -> None:
    issue = make_issue(5, title="Empty body", body="")
    ingest_corpus(
        conn,
        InMemoryCorpusSource([issue], []),
        DeterministicEmbeddingProvider(),
    )
    conn.commit()
    row = fetch_issue(conn, 5)
    stored = embedding_list(row["embedding"])
    assert row["body"] == ""
    assert row["resolution_summary"] == ""
    assert len(stored) == 1024
