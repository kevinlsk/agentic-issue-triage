from __future__ import annotations

from pathlib import Path

from psycopg import Connection
from psycopg.rows import dict_row, tuple_row

from issue_triage.embeddings.deterministic import DeterministicEmbeddingProvider
from issue_triage.ingest.persist import ingest_corpus
from issue_triage.ingest.sources import FixtureCorpusSource


def _issue_map(conn: Connection) -> dict[int, dict]:
    conn.row_factory = dict_row
    rows = conn.execute(
        """
        SELECT github_issue_number, title, body, raw_labels, triage_category,
               resolution_summary, metadata
        FROM historical_issues
        """
    ).fetchall()
    return {row["github_issue_number"]: row for row in rows}


def test_fixture_ingest_is_offline_and_maps_taxonomy(
    conn: Connection, fixtures_root: Path
) -> None:
    stats = ingest_corpus(
        conn,
        FixtureCorpusSource(fixtures_root),
        DeterministicEmbeddingProvider(),
    )
    conn.commit()
    issues = _issue_map(conn)
    assert 9009 not in issues
    assert stats.issues_upserted == 8
    assert stats.documents_upserted >= 3
    expected = {
        9001: "json_schema",
        9002: "type_checking",
        9003: "serialization",
        9004: "performance",
        9005: "documentation",
        9006: "feature_request",
        9007: "bug",
        9008: "other",
    }
    for number, category in expected.items():
        assert issues[number]["triage_category"] == category
    assert issues[9001]["raw_labels"] == ["bug V2", "topic-json schema"]
    assert issues[9001]["metadata"]["repo"] == "pydantic/pydantic"
    assert issues[9001]["metadata"]["html_url"].endswith("/issues/9001")
    assert issues[9001]["metadata"]["triage_category"] == "json_schema"
    assert issues[9001]["resolution_summary"].startswith("When generating JSON Schema")
    assert len(issues[9001]["resolution_summary"]) <= 240


def test_document_chunks_carry_markdown_metadata(
    conn: Connection, fixtures_root: Path
) -> None:
    ingest_corpus(conn, FixtureCorpusSource(fixtures_root), DeterministicEmbeddingProvider())
    conn.commit()
    conn.row_factory = dict_row
    rows = conn.execute(
        """
        SELECT source_path, chunk_index, title, content, metadata
        FROM documents
        ORDER BY source_path, chunk_index
        """
    ).fetchall()
    assert rows
    paths = {row["source_path"] for row in rows}
    assert "docs/concepts/models.md" in paths
    assert "docs/concepts/json-schema.md" in paths
    for row in rows:
        assert row["metadata"]["kind"] == "markdown"
        assert row["metadata"]["repo"] == "pydantic/pydantic"
        assert row["chunk_index"] >= 0
        assert row["title"]
        assert row["content"].strip()


def test_reingest_is_idempotent_and_updates_on_conflict(
    conn: Connection, fixtures_root: Path, tmp_path: Path
) -> None:
    source = FixtureCorpusSource(fixtures_root)
    embeddings = DeterministicEmbeddingProvider()
    ingest_corpus(conn, source, embeddings)
    conn.commit()
    issue_count = conn.execute("SELECT count(*) FROM historical_issues").fetchone()
    doc_count = conn.execute("SELECT count(*) FROM documents").fetchone()
    assert issue_count is not None and doc_count is not None
    ingest_corpus(conn, source, embeddings)
    conn.commit()
    assert conn.execute("SELECT count(*) FROM historical_issues").fetchone() == issue_count
    assert conn.execute("SELECT count(*) FROM documents").fetchone() == doc_count

    mutated = tmp_path / "issues.json"
    original = (fixtures_root / "issues.json").read_text()
    mutated.write_text(
        original.replace(
            "additionalProperties is dropped",
            "now includes additionalProperties",
        )
    )
    docs_src = fixtures_root / "docs"
    docs_dst = tmp_path / "docs"
    for path in docs_src.rglob("*.md"):
        target = docs_dst / path.relative_to(docs_src)
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(path.read_text())
    ingest_corpus(conn, FixtureCorpusSource(tmp_path), embeddings)
    conn.commit()
    conn.row_factory = dict_row
    row = conn.execute(
        "SELECT body FROM historical_issues WHERE github_issue_number = 9001"
    ).fetchone()
    assert row is not None
    assert "now includes additionalProperties" in row["body"]
    conn.row_factory = tuple_row
    assert conn.execute("SELECT count(*) FROM historical_issues").fetchone()[0] == issue_count[0]
