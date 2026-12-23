# agentic-issue-triage

Senior-SWE portfolio service that triages GitHub issues with PostgreSQL 16 (`pgvector` HNSW + `tsvector` hybrid search), Python 3.12, AWS Bedrock, OpenTelemetry, evals, Next.js, and modular Terraform.

Phase 1 delivers the repository foundation and the PostgreSQL 16 data layer. Later phases add the FastAPI/Bedrock agent, eval harness, and the Next.js/Terraform control plane.

## Phase 1

- Alembic schema for `documents`, `historical_issues`, `tickets`, and `triage_jobs`
- Idempotent `ON CONFLICT` ingestion of `pydantic/pydantic` closed issues and `docs/` Markdown
- Eight-class label taxonomy (`bug`, `feature_request`, `documentation`, `json_schema`, `type_checking`, `performance`, `serialization`, `other`)
- Hybrid search: cosine HNSW + `tsvector` fused with Reciprocal Rank Fusion, optional `JSONB` filters
- Atomic job claiming via `SELECT ... FOR UPDATE SKIP LOCKED`, retries, and dead-lettering
- Reproducible `EXPLAIN (ANALYZE, BUFFERS)` report in `benchmarks/phase1-explain.md`
- Behavioural spec: [`specs/phase1-postgres-core.md`](specs/phase1-postgres-core.md)

## Local stack

```bash
cp .env.example .env
docker compose up -d --wait
python3.12 -m venv .venv
source .venv/bin/activate
pip install -e ".[dev]"
alembic upgrade head
pytest
ruff check .
mypy src
issue-triage ingest --source fixtures
issue-triage benchmark
```

`DATABASE_URL` defaults to `postgresql://triage:triage@localhost:5432/triage`. Tests use `DeterministicEmbeddingProvider` and `tests/fixtures/` so the suite is offline (no GitHub, no AWS).
