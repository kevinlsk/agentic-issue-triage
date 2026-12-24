## Technical Constraints
- Depends on: M4, M6. Owns: `src/issue_triage/benchmark.py`, `benchmarks/`, `tests/test_benchmark.py`. Parallel with M7 (`python -m issue_triage.benchmark`, not a shared `__main__.py`).
- `python -m issue_triage.benchmark` seeds a deterministic corpus with M3 `DeterministicEmbeddingProvider`, M6 `hybrid_search`, and M4 `submit_ticket` / claim SQL, then writes `EXPLAIN (ANALYZE, BUFFERS)` markdown (default `benchmarks/m15-explain.md`).
- Tests run 100% offline against real PostgreSQL 16 (`pgvector/pgvector:pg16`). Scenario names map 1:1 to pytest cases. Zero comments and zero docstrings in code.

## Feature: Reproducible EXPLAIN (ANALYZE, BUFFERS) Benchmarks

**Scenario: A fixed seed produces an identical seeded corpus across runs**
- Given a migrated database truncated of `historical_issues`, `documents`, `tickets`, and `triage_jobs`
- When the benchmark command is run twice with `--seed 42` and the same `issue_count`, `document_count`, and `queue_jobs`
- Then both runs insert the same set of `github_issue_number` values and the same set of `(source_path, chunk_index)` pairs
- And both runs submit the same number of tickets/jobs

**Scenario: The report records PostgreSQL 16, pgvector, row counts, seed, and Buffers**
- Given a successful benchmark run with `--seed 42`, `issue_count=500`, `document_count=200`, `queue_jobs=100`
- When the markdown report is read (default `benchmarks/m15-explain.md`)
- Then it contains a PostgreSQL version string including `16`
- And it contains the `pgvector` extension version
- And it records seeded row counts `500` issues, `200` documents, and `100` jobs
- And it records seed `42`
- And it contains `EXPLAIN (ANALYZE, BUFFERS)` output that includes `Buffers:` for hybrid search and for the claim query

**Scenario: Seqscan-disabled plans show HNSW, GIN, and triage_jobs_claim_idx index scans**
- Given a benchmark run that executes hybrid search and the SKIP LOCKED claim query after `SET LOCAL enable_seqscan = off`
- When the report section for seqscan-disabled plans is read
- Then hybrid search evidence includes `historical_issues_embedding_hnsw` and/or `documents_embedding_hnsw` (or an HNSW / `Index Scan` on those names) and a GIN / `Index Scan` on `tsv`
- And the claim query evidence includes `triage_jobs_claim_idx` or an index scan on `triage_jobs`

**Scenario: The benchmark command migrates, analyzes, and writes --output**
- Given a database that may not be at `head`
- When `python -m issue_triage.benchmark --output /tmp/explain.md` is run
- Then it runs `alembic upgrade head`, `ANALYZE` on `historical_issues`, `documents`, and `triage_jobs`, and writes the report to `/tmp/explain.md`

**Scenario: Default seed and counts are 42 / 500 / 200 / 100**
- Given no CLI overrides
- When the benchmark command is run
- Then it seeds 500 issues, 200 document chunks, and 100 jobs with seed `42`
- And embeddings come from `DeterministicEmbeddingProvider` (no AWS calls)
