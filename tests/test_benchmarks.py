from __future__ import annotations

from pathlib import Path

from alembic.config import Config

from issue_triage.benchmarks.explain import run_benchmark


def test_benchmark_report_contains_required_sections(
    migrated_database: str, alembic_cfg: Config, tmp_path: Path
) -> None:
    output = tmp_path / "phase1-explain.md"
    run_benchmark(
        database_url=migrated_database,
        alembic_cfg=alembic_cfg,
        output_path=output,
        issue_count=40,
        document_count=20,
        queue_jobs=15,
        seed=42,
    )
    text = output.read_text()
    assert "16" in text
    assert "pgvector" in text
    assert "seed" in text.lower()
    assert "42" in text
    assert "40" in text
    assert "20" in text
    assert "EXPLAIN (ANALYZE, BUFFERS)" in text
    assert "Buffers:" in text
    assert "historical_issues" in text
    assert "triage_jobs" in text
    lowered = text.lower()
    assert "hnsw" in lowered or "index scan" in lowered
    assert "skip locked" in lowered or "for update" in lowered
