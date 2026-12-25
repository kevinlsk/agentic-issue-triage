from __future__ import annotations

from uuid import UUID

import pytest
from psycopg import Connection
from psycopg.errors import DataError

from fixtures_m5 import InMemoryCorpusSource
from fixtures_m6 import (
    SEARCH_TABLES,
    axis_vector,
    embed_issue,
    fetch_document_by_path,
    fetch_issue_by_number,
    hit_ids,
    insert_document,
    insert_issue,
    make_document,
    make_issue,
    mixed_vector,
    seed_ranked_document_corpus,
    seed_ranked_issue_corpus,
    text_candidate_ranks,
    vector_candidate_ranks,
)
from issue_triage.embeddings import DeterministicEmbeddingProvider
from issue_triage.ingest import ingest_corpus
from issue_triage.search import SearchError, SearchHit, hybrid_search

QUERY_TEXT = "xylophone calibration"
RRF_K = 60


def _query_embedding() -> list[float]:
    return DeterministicEmbeddingProvider().embed([QUERY_TEXT])[0]


def _seed_table(conn: Connection, table: str) -> dict[str, UUID]:
    if table == "historical_issues":
        return seed_ranked_issue_corpus(conn)
    return seed_ranked_document_corpus(conn)


@pytest.mark.parametrize("table", SEARCH_TABLES)
def test_rrf_score_matches_the_closed_form_fusion_on_both_tables(
    conn: Connection,
    table: str,
) -> None:
    ids = _seed_table(conn, table)
    conn.commit()
    query_embedding = _query_embedding()
    vector_ranks = vector_candidate_ranks(conn, table, query_embedding)
    text_ranks = text_candidate_ranks(conn, table, QUERY_TEXT)
    target_id = ids["target"]
    vector_rank, _distance = vector_ranks[target_id]
    text_rank, _ts_rank = text_ranks[target_id]
    hits = hybrid_search(
        conn,
        table=table,
        query_text=QUERY_TEXT,
        query_embedding=query_embedding,
        rrf_k=RRF_K,
    )
    target = next(hit for hit in hits if hit.id == target_id)
    assert target.vector_rank == vector_rank
    assert target.text_rank == text_rank
    assert target.cosine_distance is not None
    assert target.ts_rank is not None
    assert target.rrf_score == pytest.approx(
        1 / (60 + vector_rank) + 1 / (60 + text_rank),
        abs=1e-9,
    )


def test_vector_only_and_text_only_membership_contribute_a_single_rrf_term(
    conn: Connection,
) -> None:
    query_embedding = axis_vector(0)
    vector_only = insert_issue(
        conn,
        github_issue_number=1,
        title="quartz lattice",
        body="unrelated mineral notes",
        embedding=axis_vector(0),
    )
    insert_issue(
        conn,
        github_issue_number=2,
        title="granite shelf",
        body="unrelated geology notes",
        embedding=mixed_vector(0, 1, 0.9),
    )
    text_only = insert_issue(
        conn,
        github_issue_number=3,
        title="xylophone calibration",
        body="xylophone calibration procedure",
        embedding=axis_vector(3),
    )
    insert_issue(
        conn,
        github_issue_number=4,
        title="marble quarry",
        body="unrelated quarry notes",
        embedding=mixed_vector(0, 2, 0.7),
    )
    conn.commit()
    candidate_k = 2
    vector_ranks = vector_candidate_ranks(
        conn,
        "historical_issues",
        query_embedding,
        candidate_k=candidate_k,
    )
    text_ranks = text_candidate_ranks(
        conn,
        "historical_issues",
        QUERY_TEXT,
        candidate_k=candidate_k,
    )
    assert vector_only in vector_ranks
    assert vector_only not in text_ranks
    assert text_only in text_ranks
    assert text_only not in vector_ranks
    hits = hybrid_search(
        conn,
        table="historical_issues",
        query_text=QUERY_TEXT,
        query_embedding=query_embedding,
        candidate_k=candidate_k,
        limit=10,
        rrf_k=RRF_K,
    )
    by_id = {hit.id: hit for hit in hits}
    vector_hit = by_id[vector_only]
    text_hit = by_id[text_only]
    vector_rank = vector_ranks[vector_only][0]
    text_rank = text_ranks[text_only][0]
    assert vector_hit.text_rank is None
    assert vector_hit.ts_rank is None
    assert vector_hit.vector_rank == vector_rank
    assert vector_hit.rrf_score == pytest.approx(1 / (RRF_K + vector_rank), abs=1e-9)
    assert text_hit.vector_rank is None
    assert text_hit.cosine_distance is None
    assert text_hit.text_rank == text_rank
    assert text_hit.rrf_score == pytest.approx(1 / (RRF_K + text_rank), abs=1e-9)


def test_ties_break_by_id_ascending(conn: Connection) -> None:
    smaller = UUID("00000000-0000-0000-0000-00000000000a")
    larger = UUID("00000000-0000-0000-0000-00000000000b")
    query_embedding = axis_vector(0)
    insert_issue(
        conn,
        github_issue_number=1,
        title="xylophone calibration",
        body="short xylophone calibration mention",
        embedding=axis_vector(0),
        row_id=larger,
    )
    insert_issue(
        conn,
        github_issue_number=2,
        title="xylophone calibration xylophone calibration",
        body="xylophone calibration xylophone calibration procedure",
        embedding=mixed_vector(0, 1, 0.95),
        row_id=smaller,
    )
    conn.commit()
    hits = hybrid_search(
        conn,
        table="historical_issues",
        query_text=QUERY_TEXT,
        query_embedding=query_embedding,
        rrf_k=RRF_K,
    )
    assert len(hits) == 2
    assert hits[0].rrf_score == pytest.approx(hits[1].rrf_score, abs=1e-9)
    assert hits[0].id == smaller
    assert hits[1].id == larger


def test_results_are_truncated_to_limit(conn: Connection) -> None:
    query_embedding = _query_embedding()
    for index in range(1, 6):
        title = f"xylophone calibration item {index}"
        body = f"xylophone calibration body {index}"
        insert_issue(
            conn,
            github_issue_number=index,
            title=title,
            body=body,
            embedding=embed_issue(title, body),
        )
    conn.commit()
    unlimited = hybrid_search(
        conn,
        table="historical_issues",
        query_text=QUERY_TEXT,
        query_embedding=query_embedding,
        limit=10,
        rrf_k=RRF_K,
    )
    assert len(unlimited) > 3
    limited = hybrid_search(
        conn,
        table="historical_issues",
        query_text=QUERY_TEXT,
        query_embedding=query_embedding,
        limit=3,
        rrf_k=RRF_K,
    )
    expected = sorted(unlimited, key=lambda hit: (-hit.rrf_score, str(hit.id)))[:3]
    assert len(limited) == 3
    assert hit_ids(limited) == hit_ids(expected)
    assert {hit.id for hit in unlimited[3:]}.isdisjoint(set(hit_ids(limited)))


def test_jsonb_metadata_containment_matches_a_subset(conn: Connection) -> None:
    query_embedding = axis_vector(0)
    pydantic_issue = insert_issue(
        conn,
        github_issue_number=1,
        title="xylophone calibration",
        body="xylophone calibration procedure",
        embedding=axis_vector(0),
        metadata={"repo": "pydantic/pydantic", "kind": "issue", "extra": "kept"},
    )
    pydantic_doc = insert_document(
        conn,
        source_path="docs/guide.md",
        chunk_index=0,
        title="xylophone calibration",
        content="xylophone calibration procedure",
        embedding=axis_vector(0),
        metadata={"repo": "pydantic/pydantic", "kind": "markdown", "extra": "kept"},
    )
    insert_issue(
        conn,
        github_issue_number=2,
        title="xylophone calibration",
        body="xylophone calibration procedure",
        embedding=axis_vector(0),
        metadata={"repo": "other/other", "kind": "issue"},
    )
    conn.commit()
    issue_hits = hybrid_search(
        conn,
        table="historical_issues",
        query_text=QUERY_TEXT,
        query_embedding=query_embedding,
        metadata_filter={"repo": "pydantic/pydantic"},
    )
    document_hits = hybrid_search(
        conn,
        table="documents",
        query_text=QUERY_TEXT,
        query_embedding=query_embedding,
        metadata_filter={"repo": "pydantic/pydantic"},
    )
    assert {hit.id for hit in issue_hits} == {pydantic_issue}
    assert {hit.id for hit in document_hits} == {pydantic_doc}
    assert all(hit.metadata["repo"] == "pydantic/pydantic" for hit in issue_hits)
    assert all(hit.metadata["repo"] == "pydantic/pydantic" for hit in document_hits)


def test_a_metadata_filter_that_matches_nothing_returns_an_empty_list(
    conn: Connection,
) -> None:
    insert_issue(
        conn,
        github_issue_number=1,
        title="xylophone calibration",
        body="xylophone calibration procedure",
        embedding=embed_issue("xylophone calibration", "xylophone calibration procedure"),
        metadata={"repo": "pydantic/pydantic"},
    )
    conn.commit()
    hits = hybrid_search(
        conn,
        table="historical_issues",
        query_text=QUERY_TEXT,
        query_embedding=_query_embedding(),
        metadata_filter={"topic": "no-such-topic"},
    )
    assert hits == []


def test_an_empty_object_metadata_filter_does_not_restrict_rows(conn: Connection) -> None:
    for index in range(1, 4):
        insert_issue(
            conn,
            github_issue_number=index,
            title=f"xylophone calibration {index}",
            body=f"xylophone calibration body {index}",
            embedding=embed_issue(
                f"xylophone calibration {index}",
                f"xylophone calibration body {index}",
            ),
            metadata={"repo": "pydantic/pydantic", "n": index},
        )
    conn.commit()
    query_embedding = _query_embedding()
    unrestricted = hybrid_search(
        conn,
        table="historical_issues",
        query_text=QUERY_TEXT,
        query_embedding=query_embedding,
        metadata_filter=None,
    )
    empty_filter = hybrid_search(
        conn,
        table="historical_issues",
        query_text=QUERY_TEXT,
        query_embedding=query_embedding,
        metadata_filter={},
    )
    assert {hit.id for hit in empty_filter} == {hit.id for hit in unrestricted}
    assert len(empty_filter) == 3


def test_a_lexical_miss_still_returns_vector_only_hits(conn: Connection) -> None:
    query_embedding = axis_vector(0)
    lexical_miss = insert_issue(
        conn,
        github_issue_number=1,
        title="quartz lattice",
        body="mineral notes without the query tokens",
        embedding=axis_vector(0),
    )
    insert_issue(
        conn,
        github_issue_number=2,
        title="banana smoothie",
        body="blend banana and milk",
        embedding=axis_vector(4),
    )
    conn.commit()
    hits = hybrid_search(
        conn,
        table="historical_issues",
        query_text=QUERY_TEXT,
        query_embedding=query_embedding,
        rrf_k=RRF_K,
    )
    hit = next(item for item in hits if item.id == lexical_miss)
    assert hit.text_rank is None
    assert hit.vector_rank is not None
    assert hit.rrf_score == pytest.approx(1 / (RRF_K + hit.vector_rank), abs=1e-9)


@pytest.mark.parametrize("query_text", ["", " ", "the and or", "a an the"])
def test_empty_or_stopword_only_query_text_falls_back_to_vector_candidates_without_a_sql_error(
    conn: Connection,
    query_text: str,
) -> None:
    insert_issue(
        conn,
        github_issue_number=1,
        title="xylophone calibration",
        body="xylophone calibration procedure",
        embedding=embed_issue("xylophone calibration", "xylophone calibration procedure"),
    )
    insert_issue(
        conn,
        github_issue_number=2,
        title="banana smoothie",
        body="blend banana and milk",
        embedding=embed_issue("banana smoothie", "blend banana and milk"),
    )
    conn.commit()
    hits = hybrid_search(
        conn,
        table="historical_issues",
        query_text=query_text,
        query_embedding=_query_embedding(),
    )
    assert hits
    for hit in hits:
        assert hit.vector_rank is not None
        assert hit.text_rank is None


def test_an_empty_table_returns_an_empty_list(conn: Connection) -> None:
    query_embedding = _query_embedding()
    for table in SEARCH_TABLES:
        hits = hybrid_search(
            conn,
            table=table,
            query_text=QUERY_TEXT,
            query_embedding=query_embedding,
        )
        assert hits == []


@pytest.mark.parametrize("table", ["tickets", "triage_jobs", "not_a_search_table"])
def test_an_unsupported_table_name_is_rejected_cleanly(
    conn: Connection,
    table: str,
) -> None:
    with pytest.raises(SearchError):
        hybrid_search(
            conn,
            table=table,
            query_text=QUERY_TEXT,
            query_embedding=_query_embedding(),
        )


def test_searchhit_fields_are_populated_from_the_source_table(conn: Connection) -> None:
    issue_title = "xylophone calibration"
    issue_body = "issue body holds the xylophone calibration details"
    document_title = "xylophone calibration"
    document_content = "document content holds the xylophone calibration details"
    ingest_corpus(
        conn,
        InMemoryCorpusSource(
            [make_issue(42, title=issue_title, body=issue_body, labels=("bug",))],
            [make_document("docs/search.md", f"# {document_title}\n\n{document_content}")],
        ),
        DeterministicEmbeddingProvider(),
    )
    conn.commit()
    issue_row = fetch_issue_by_number(conn, 42)
    document_row = fetch_document_by_path(conn, "docs/search.md")
    query_embedding = _query_embedding()
    issue_hits = hybrid_search(
        conn,
        table="historical_issues",
        query_text=QUERY_TEXT,
        query_embedding=query_embedding,
    )
    document_hits = hybrid_search(
        conn,
        table="documents",
        query_text=QUERY_TEXT,
        query_embedding=query_embedding,
    )
    issue_hit = next(hit for hit in issue_hits if hit.id == issue_row["id"])
    document_hit = next(hit for hit in document_hits if hit.id == document_row["id"])
    for hit in (issue_hit, document_hit):
        assert isinstance(hit, SearchHit)
        assert hit.id is not None
        assert isinstance(hit.title, str)
        assert isinstance(hit.content, str)
        assert isinstance(hit.rrf_score, float)
        assert hit.vector_rank is not None
        assert hit.cosine_distance is not None
        assert isinstance(hit.metadata, dict)
    assert issue_hit.title == issue_title
    assert issue_hit.content == issue_body
    assert issue_hit.content != issue_hit.title
    assert issue_hit.metadata["repo"] == "pydantic/pydantic"
    assert document_hit.title == document_row["title"]
    assert document_hit.content == document_row["content"]
    assert document_hit.metadata["kind"] == "markdown"


def test_candidate_k_bounds_each_list_before_fusion(conn: Connection) -> None:
    query_embedding = axis_vector(0)
    ids: list[UUID] = []
    for index in range(10):
        title = f"xylophone calibration row {index}"
        body = f"xylophone calibration body {index}"
        embedding = mixed_vector(0, index + 1, 1.0 - (index * 0.05))
        ids.append(
            insert_issue(
                conn,
                github_issue_number=index + 1,
                title=title,
                body=body,
                embedding=embedding,
            )
        )
    conn.commit()
    candidate_k = 3
    vector_ranks = vector_candidate_ranks(
        conn,
        "historical_issues",
        query_embedding,
        candidate_k=candidate_k,
    )
    text_ranks = text_candidate_ranks(
        conn,
        "historical_issues",
        QUERY_TEXT,
        candidate_k=candidate_k,
    )
    eligible = set(vector_ranks) | set(text_ranks)
    hits = hybrid_search(
        conn,
        table="historical_issues",
        query_text=QUERY_TEXT,
        query_embedding=query_embedding,
        candidate_k=candidate_k,
        limit=10,
    )
    assert hits
    for hit in hits:
        if hit.vector_rank is not None:
            assert hit.vector_rank <= 3
        if hit.text_rank is not None:
            assert hit.text_rank <= 3
        assert hit.id in eligible
    outside = [row_id for row_id in ids if row_id not in eligible]
    assert outside
    assert set(hit_ids(hits)).isdisjoint(outside)


def test_candidate_k_larger_than_the_table_is_not_an_error(conn: Connection) -> None:
    insert_issue(
        conn,
        github_issue_number=1,
        title="xylophone calibration",
        body="xylophone calibration procedure",
        embedding=embed_issue("xylophone calibration", "xylophone calibration procedure"),
    )
    insert_issue(
        conn,
        github_issue_number=2,
        title="banana smoothie",
        body="blend banana and milk",
        embedding=embed_issue("banana smoothie", "blend banana and milk"),
    )
    conn.commit()
    hits = hybrid_search(
        conn,
        table="historical_issues",
        query_text=QUERY_TEXT,
        query_embedding=_query_embedding(),
        candidate_k=50,
    )
    assert len(hits) <= 2


def test_a_wrong_dimension_query_embedding_is_rejected(conn: Connection) -> None:
    insert_issue(
        conn,
        github_issue_number=1,
        title="xylophone calibration",
        body="xylophone calibration procedure",
        embedding=embed_issue("xylophone calibration", "xylophone calibration procedure"),
    )
    conn.commit()
    with pytest.raises((SearchError, DataError)):
        hybrid_search(
            conn,
            table="historical_issues",
            query_text=QUERY_TEXT,
            query_embedding=[0.1, 0.2, 0.3],
        )


@pytest.mark.parametrize("limit", [0, -1])
def test_limit_less_than_1_is_rejected(conn: Connection, limit: int) -> None:
    insert_issue(
        conn,
        github_issue_number=1,
        title="xylophone calibration",
        body="xylophone calibration procedure",
        embedding=embed_issue("xylophone calibration", "xylophone calibration procedure"),
    )
    conn.commit()
    with pytest.raises(SearchError):
        hybrid_search(
            conn,
            table="historical_issues",
            query_text=QUERY_TEXT,
            query_embedding=_query_embedding(),
            limit=limit,
        )
