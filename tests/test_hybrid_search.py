from __future__ import annotations

from pathlib import Path

from psycopg import Connection

from issue_triage.embeddings.deterministic import DeterministicEmbeddingProvider
from issue_triage.ingest.persist import ingest_corpus
from issue_triage.ingest.sources import FixtureCorpusSource
from issue_triage.search.hybrid import hybrid_search


def test_hybrid_search_returns_component_scores_and_fused_rank(
    conn: Connection, fixtures_root: Path
) -> None:
    embeddings = DeterministicEmbeddingProvider()
    ingest_corpus(conn, FixtureCorpusSource(fixtures_root), embeddings)
    conn.commit()
    query = "JSON Schema generation additionalProperties TypedDict"
    hits = hybrid_search(
        conn,
        table="historical_issues",
        query_text=query,
        query_embedding=embeddings.embed([query])[0],
        limit=8,
    )
    assert hits
    top = hits[0]
    assert top.title.startswith("JSON Schema generation")
    assert top.vector_rank is not None
    assert top.text_rank is not None
    assert top.cosine_distance is not None
    assert top.ts_rank is not None
    expected = 1.0 / (60 + top.vector_rank) + 1.0 / (60 + top.text_rank)
    assert abs(top.rrf_score - expected) < 1e-9
    scores = [hit.rrf_score for hit in hits]
    assert scores == sorted(scores, reverse=True)


def test_metadata_filter_excludes_non_matching_rows(
    conn: Connection, fixtures_root: Path
) -> None:
    embeddings = DeterministicEmbeddingProvider()
    ingest_corpus(conn, FixtureCorpusSource(fixtures_root), embeddings)
    conn.commit()
    query = "JSON Schema generation"
    filtered = hybrid_search(
        conn,
        table="historical_issues",
        query_text=query,
        query_embedding=embeddings.embed([query])[0],
        metadata_filter={"triage_category": "performance"},
        limit=10,
    )
    assert filtered
    assert all(hit.metadata["triage_category"] == "performance" for hit in filtered)
    empty = hybrid_search(
        conn,
        table="historical_issues",
        query_text=query,
        query_embedding=embeddings.embed([query])[0],
        metadata_filter={"triage_category": "does-not-exist"},
        limit=10,
    )
    assert empty == []


def test_document_search_and_vector_only_hit(
    conn: Connection, fixtures_root: Path
) -> None:
    embeddings = DeterministicEmbeddingProvider()
    ingest_corpus(conn, FixtureCorpusSource(fixtures_root), embeddings)
    conn.commit()
    query = "JSON Schema additionalProperties TypedDict"
    hits = hybrid_search(
        conn,
        table="documents",
        query_text=query,
        query_embedding=embeddings.embed([query])[0],
        metadata_filter={"kind": "markdown"},
        limit=5,
    )
    assert hits
    assert any(
        "json-schema" in hit.metadata.get("source_path", hit.title.lower())
        or "JSON Schema" in hit.title
        or "additionalProperties" in hit.content
        for hit in hits
    )
    nonsense = "xyzzyplughqqq"
    vector_hits = hybrid_search(
        conn,
        table="historical_issues",
        query_text=nonsense,
        query_embedding=embeddings.embed(["JSON Schema generation additionalProperties"])[0],
        limit=5,
    )
    assert vector_hits
    assert any(hit.text_rank is None and hit.vector_rank is not None for hit in vector_hits)
