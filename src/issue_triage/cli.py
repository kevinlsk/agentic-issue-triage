from __future__ import annotations

import argparse
import os
from collections.abc import Sequence
from pathlib import Path

import httpx
from alembic.config import Config

from issue_triage.benchmarks.explain import run_benchmark
from issue_triage.db import connect
from issue_triage.embeddings.deterministic import DeterministicEmbeddingProvider
from issue_triage.ingest.github import GithubCorpusSource
from issue_triage.ingest.persist import ingest_corpus
from issue_triage.ingest.sources import FixtureCorpusSource
from issue_triage.settings import Settings


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="issue-triage")
    subparsers = parser.add_subparsers(dest="command", required=True)
    ingest = subparsers.add_parser("ingest")
    ingest.add_argument("--source", choices=("github", "fixtures"), required=True)
    ingest.add_argument("--fixtures-dir", type=Path, default=Path("tests/fixtures"))
    ingest.add_argument("--owner")
    ingest.add_argument("--repo")
    benchmark = subparsers.add_parser("benchmark")
    benchmark.add_argument("--output", type=Path, default=Path("benchmarks/phase1-explain.md"))
    benchmark.add_argument("--issue-count", type=int, default=500)
    benchmark.add_argument("--document-count", type=int, default=200)
    benchmark.add_argument("--queue-jobs", type=int, default=100)
    benchmark.add_argument("--seed", type=int, default=42)
    args = parser.parse_args(argv)
    settings = Settings()
    if args.command == "ingest":
        return _run_ingest(args, settings)
    return _run_benchmark(args, settings)


def _run_ingest(args: argparse.Namespace, settings: Settings) -> int:
    conn = connect(settings.database_url)
    embeddings = DeterministicEmbeddingProvider(dimensions=settings.embedding_dimensions)
    try:
        if args.source == "fixtures":
            stats = ingest_corpus(
                conn,
                FixtureCorpusSource(args.fixtures_dir),
                embeddings,
            )
        else:
            headers = {
                "User-Agent": "agentic-issue-triage",
                "Accept": "application/vnd.github+json",
            }
            if settings.github_token:
                headers["Authorization"] = f"Bearer {settings.github_token}"
            client = httpx.Client(
                base_url="https://api.github.com",
                headers=headers,
                timeout=30.0,
            )
            try:
                stats = ingest_corpus(
                    conn,
                    GithubCorpusSource(
                        client=client,
                        owner=args.owner or settings.github_owner,
                        repo=args.repo or settings.github_repo,
                    ),
                    embeddings,
                )
            finally:
                client.close()
        conn.commit()
        print(
            f"issues_upserted={stats.issues_upserted} "
            f"documents_upserted={stats.documents_upserted}"
        )
        return 0
    finally:
        conn.close()


def _run_benchmark(args: argparse.Namespace, settings: Settings) -> int:
    root = Path(__file__).resolve().parents[2]
    cfg = Config(str(root / "alembic.ini"))
    cfg.set_main_option("sqlalchemy.url", os.environ.get("DATABASE_URL", settings.database_url))
    cfg.set_main_option("script_location", str(root / "alembic"))
    run_benchmark(
        database_url=os.environ.get("DATABASE_URL", settings.database_url),
        alembic_cfg=cfg,
        output_path=args.output,
        issue_count=args.issue_count,
        document_count=args.document_count,
        queue_jobs=args.queue_jobs,
        seed=args.seed,
    )
    print(args.output)
    return 0
