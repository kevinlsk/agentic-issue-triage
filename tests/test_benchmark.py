from __future__ import annotations

from pathlib import Path

import psycopg

from fixtures_m15 import (
    ROOT,
    connect,
    embeddings_close,
    fetch_document_keys,
    fetch_issue_embedding_sample,
    fetch_issue_numbers,
    last_analyze_times,
    relation_exists,
    run_benchmark,
    seed_app_database_marker_rows,
    seqscan_disabled_section,
    table_counts,
)
from fixtures_m15 import benchmark_database as benchmark_database
from fixtures_m15 import unmigrated_benchmark_database as unmigrated_benchmark_database
from issue_triage.embeddings import DeterministicEmbeddingProvider

DEFAULT_REPORT = ROOT / "benchmarks" / "m15-explain.md"


def test_a_fixed_seed_produces_an_identical_seeded_corpus_across_runs(
    benchmark_database: str,
    tmp_path: Path,
) -> None:
    first_output = tmp_path / "first.md"
    second_output = tmp_path / "second.md"
    first = run_benchmark(
        "--seed",
        "42",
        "--issue-count",
        "40",
        "--document-count",
        "20",
        "--queue-jobs",
        "8",
        "--output",
        str(first_output),
        "--confirm-truncate",
        benchmark_url=benchmark_database,
    )
    assert first.returncode == 0, first.stderr
    with psycopg.connect(benchmark_database) as conn:
        first_issues = fetch_issue_numbers(conn)
        first_documents = fetch_document_keys(conn)
        first_counts = table_counts(benchmark_database)
    second = run_benchmark(
        "--seed",
        "42",
        "--issue-count",
        "40",
        "--document-count",
        "20",
        "--queue-jobs",
        "8",
        "--output",
        str(second_output),
        "--confirm-truncate",
        benchmark_url=benchmark_database,
    )
    assert second.returncode == 0, second.stderr
    with psycopg.connect(benchmark_database) as conn:
        second_issues = fetch_issue_numbers(conn)
        second_documents = fetch_document_keys(conn)
        second_counts = table_counts(benchmark_database)
    assert first_issues == second_issues
    assert first_documents == second_documents
    assert first_counts["tickets"] == second_counts["tickets"]
    assert first_counts["triage_jobs"] == second_counts["triage_jobs"]
    assert first_counts["historical_issues"] == 40
    assert first_counts["documents"] == 20
    assert first_counts["tickets"] == 8
    assert first_counts["triage_jobs"] == 8


def test_the_report_records_postgresql_16_pgvector_row_counts_seed_and_buffers(
    benchmark_database: str,
) -> None:
    if DEFAULT_REPORT.exists():
        DEFAULT_REPORT.unlink()
    result = run_benchmark(
        "--seed",
        "42",
        "--issue-count",
        "500",
        "--document-count",
        "200",
        "--queue-jobs",
        "100",
        "--confirm-truncate",
        benchmark_url=benchmark_database,
    )
    assert result.returncode == 0, result.stderr
    assert DEFAULT_REPORT.is_file()
    report = DEFAULT_REPORT.read_text(encoding="utf-8")
    assert "PostgreSQL" in report
    assert "16" in report
    assert "pgvector" in report.lower()
    assert "500" in report
    assert "200" in report
    assert "100" in report
    assert "42" in report
    assert "issues" in report.lower()
    assert "documents" in report.lower()
    assert "jobs" in report.lower()
    assert "EXPLAIN (ANALYZE, BUFFERS)" in report
    assert report.count("Buffers:") >= 2
    lowered = report.lower()
    assert "hybrid" in lowered
    assert "claim" in lowered


def test_seqscan_disabled_plans_show_hnsw_gin_and_triage_jobs_claim_idx_index_scans(
    benchmark_database: str,
    tmp_path: Path,
) -> None:
    output = tmp_path / "seqscan.md"
    result = run_benchmark(
        "--seed",
        "42",
        "--issue-count",
        "500",
        "--document-count",
        "200",
        "--queue-jobs",
        "100",
        "--output",
        str(output),
        "--confirm-truncate",
        benchmark_url=benchmark_database,
    )
    assert result.returncode == 0, result.stderr
    report = output.read_text(encoding="utf-8")
    section = seqscan_disabled_section(report)
    has_hnsw = (
        "historical_issues_embedding_hnsw" in section
        or "documents_embedding_hnsw" in section
        or ("hnsw" in section.lower() and "Index Scan" in section)
    )
    assert has_hnsw
    has_gin_tsv = ("tsv" in section.lower()) and (
        "GIN" in section or "gin" in section.lower() or "Index Scan" in section
    )
    assert has_gin_tsv
    has_claim_index = "triage_jobs_claim_idx" in section or (
        "Index Scan" in section and "triage_jobs" in section
    )
    assert has_claim_index


def test_the_benchmark_command_migrates_analyzes_and_writes_output(
    unmigrated_benchmark_database: str,
) -> None:
    output = Path("/tmp/explain.md")
    if output.exists():
        output.unlink()
    assert not relation_exists(unmigrated_benchmark_database, "historical_issues")
    result = run_benchmark(
        "--output",
        "/tmp/explain.md",
        "--confirm-truncate",
        benchmark_url=unmigrated_benchmark_database,
    )
    assert result.returncode == 0, result.stderr
    assert relation_exists(unmigrated_benchmark_database, "historical_issues")
    assert relation_exists(unmigrated_benchmark_database, "documents")
    assert relation_exists(unmigrated_benchmark_database, "triage_jobs")
    analyzed = last_analyze_times(unmigrated_benchmark_database)
    assert analyzed["historical_issues"] is not None
    assert analyzed["documents"] is not None
    assert analyzed["triage_jobs"] is not None
    assert output.is_file()
    report = output.read_text(encoding="utf-8")
    assert "EXPLAIN (ANALYZE, BUFFERS)" in report


def test_default_seed_and_counts_are_42_500_200_100(
    benchmark_database: str,
    tmp_path: Path,
) -> None:
    output = tmp_path / "defaults.md"
    result = run_benchmark(
        "--output",
        str(output),
        "--confirm-truncate",
        benchmark_url=benchmark_database,
    )
    assert result.returncode == 0, result.stderr
    counts = table_counts(benchmark_database)
    assert counts["historical_issues"] == 500
    assert counts["documents"] == 200
    assert counts["triage_jobs"] == 100
    assert counts["tickets"] == 100
    report = output.read_text(encoding="utf-8")
    assert "42" in report
    with connect(benchmark_database) as conn:
        sample = fetch_issue_embedding_sample(conn)
    expected = DeterministicEmbeddingProvider().embed(
        [f"{sample['title']}\n{sample['body']}"]
    )[0]
    assert embeddings_close(sample["embedding"], expected)
    assert len(sample["embedding"]) == 1024


def test_truncate_against_the_default_database_url_is_refused_without_confirm_truncate(
    migrated_database: str,
) -> None:
    before = seed_app_database_marker_rows(migrated_database)
    result = run_benchmark(
        database_url=migrated_database,
        unset_benchmark_url=True,
    )
    assert result.returncode != 0
    refusal = f"{result.stdout}\n{result.stderr}".lower()
    assert "truncate" in refusal or "confirm-truncate" in refusal
    after = table_counts(migrated_database)
    assert after == before
    with psycopg.connect(migrated_database) as conn:
        marker = conn.execute(
            "SELECT title FROM historical_issues WHERE github_issue_number = %s",
            (424242,),
        ).fetchone()
    assert marker is not None
    assert marker[0] == "marker issue"
