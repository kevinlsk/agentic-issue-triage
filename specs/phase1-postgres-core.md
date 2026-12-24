# Phase 1 — PostgreSQL 16 Core

Observable behaviour and acceptance criteria for the repository foundation, schema, ingestion, hybrid search, job queue, and reproducible query benchmarks.

Phase 2–4 (FastAPI, Bedrock triage agent, evals/OTel, Next.js, Terraform) are out of scope.

## Global invariants

- Production Python targets 3.12. Tests and CLI run against a real PostgreSQL 16 instance with the `vector` extension (`pgvector`), not a mock database.
- Tests use `DeterministicEmbeddingProvider` only. They make zero network calls and zero AWS calls.
- A checked-in fixture corpus under `tests/fixtures/` is sufficient for the full pytest suite.
- Application Python, SQL, YAML, and shell contain no comments and no docstrings. Behaviour is specified here and in tests.
- Alembic is the only schema mutation path. Tests and the benchmark script call `alembic upgrade`, never ad-hoc `CREATE TABLE`.

## 1. Local stack and project scaffold

### Behaviour

- `pyproject.toml` defines a Python 3.12 package named `issue-triage`, with runtime dependencies for SQLAlchemy, Alembic, psycopg, pgvector, pydantic-settings, httpx, and boto3, plus optional `dev` extras for pytest, ruff, and mypy.
- `docker-compose.yml` runs `pgvector/pgvector:pg16`, exposes PostgreSQL on host port `5432`, sets `POSTGRES_USER=triage`, `POSTGRES_PASSWORD=triage`, `POSTGRES_DB=triage`, and declares a healthcheck that succeeds only after `pg_isready` accepts connections for that database.
- `.env.example` lists `DATABASE_URL`, `AWS_REGION`, `BEDROCK_EMBEDDING_MODEL`, and `GITHUB_TOKEN` with no secret values.

### Acceptance

- `docker compose up -d --wait` becomes healthy.
- `DATABASE_URL=postgresql://triage:triage@localhost:5432/triage` is the documented default.

## 2. Schema and Alembic migrations

### Shared constants

- Embedding column type is `vector(1024)` (Amazon Titan Text Embeddings V2 default).
- Status values for `triage_jobs.status` are exactly `pending`, `in_progress`, `completed`, `failed`, `dead_letter`.
- Triage taxonomy values are exactly `bug`, `feature_request`, `documentation`, `json_schema`, `type_checking`, `performance`, `serialization`, `other`.

### `documents`

| Column | Observable contract |
| --- | --- |
| `id` | UUID primary key, default `gen_random_uuid()`. |
| `source_path` | `text`, not null. |
| `chunk_index` | `integer`, not null, `>= 0`. |
| `title` | `text`, not null. |
| `content` | `text`, not null. |
| `embedding` | `vector(1024)`, not null. |
| `tsv` | Stored generated `tsvector`: `setweight(to_tsvector('english', coalesce(title,'')), 'A') \|\| setweight(to_tsvector('english', coalesce(content,'')), 'B')`. |
| `metadata` | `jsonb`, not null, default `{}`. |
| `created_at`, `updated_at` | `timestamptz`, not null, default `now()`. |

Unique key `(source_path, chunk_index)` named `documents_source_chunk_key` is the `ON CONFLICT` target.

Indexes:

- `documents_embedding_hnsw` — `USING hnsw (embedding vector_cosine_ops)`
- `documents_tsv_gin` — `USING gin (tsv)`
- `documents_metadata_gin` — `USING gin (metadata jsonb_path_ops)`

### `historical_issues`

| Column | Observable contract |
| --- | --- |
| `id` | UUID primary key, default `gen_random_uuid()`. |
| `github_issue_number` | `integer`, not null. |
| `title` | `text`, not null. |
| `body` | `text`, not null, default `''`. |
| `raw_labels` | `jsonb`, not null, default `[]`. |
| `triage_category` | `text`, not null, restricted to the eight taxonomy values. Inserting any other value raises PostgreSQL `CheckViolation`. |
| `resolution_summary` | `text`, not null, default `''`. |
| `embedding` | `vector(1024)`, not null. |
| `tsv` | Stored generated `tsvector` from weighted `title` (A) and `body` (B), same expression shape as `documents`. |
| `metadata` | `jsonb`, not null, default `{}`. |
| `created_at`, `updated_at` | `timestamptz`, not null, default `now()`. |

Unique key `historical_issues_github_issue_number_key` on `github_issue_number`.

Indexes: `historical_issues_embedding_hnsw`, `historical_issues_tsv_gin`, `historical_issues_metadata_gin` with the same index types as `documents`.

### `tickets`

| Column | Observable contract |
| --- | --- |
| `id` | UUID primary key, default `gen_random_uuid()`. |
| `idempotency_key` | `text`, not null, unique as `tickets_idempotency_key_key`. |
| `title` | `text`, not null. |
| `body` | `text`, not null, default `''`. |
| `metadata` | `jsonb`, not null, default `{}`. |
| `created_at`, `updated_at` | `timestamptz`, not null, default `now()`. |

### `triage_jobs`

| Column | Observable contract |
| --- | --- |
| `id` | UUID primary key, default `gen_random_uuid()`. |
| `ticket_id` | UUID, not null, references `tickets(id)` on delete cascade. Unique as `triage_jobs_ticket_id_key` (one job per ticket). |
| `status` | `text`, not null, default `pending`, restricted to the five lifecycle values. Inserting or updating any other value raises PostgreSQL `CheckViolation`. |
| `retry_count` | `integer`, not null, default `0`. |
| `max_retries` | `integer`, not null, default `3`. |
| `available_at` | `timestamptz`, not null, default `now()`. |
| `last_error` | `text`, nullable. |
| `claimed_at` | `timestamptz`, nullable. |
| `claimed_by` | `text`, nullable. |
| `created_at`, `updated_at` | `timestamptz`, not null, default `now()`. |

Partial index `triage_jobs_claim_idx` on `(available_at, created_at)` for rows whose `status` is `pending` or `failed`.

### Check constraints

- Inserting `historical_issues` with `triage_category` outside the eight taxonomy values raises `CheckViolation`.
- Inserting or updating `triage_jobs.status` outside `pending`, `in_progress`, `completed`, `failed`, `dead_letter` raises `CheckViolation`.

### Migration behaviour

- `alembic upgrade head` creates the `vector` extension and all four tables, constraints, generated columns, and indexes above.
- `alembic downgrade base` drops the four tables (jobs before tickets because of the FK) and does not leave those relations in `pg_class`.
- `alembic upgrade head` after a downgrade recreates the same objects.
- Unique keys, HNSW/GIN indexes, `vector(1024)`, and the `vector` extension are proven by ingestion `ON CONFLICT`, ticket idempotency, hybrid search, the SKIP LOCKED queue, and the `EXPLAIN (ANALYZE, BUFFERS)` benchmark — not by inspecting `pg_extension`, `pg_indexes`, or `pg_get_constraintdef`.
- Generated `tsv` ranks a distinctive title token strictly higher than a distinctive body token (`ts_rank_cd` with title weight `A` and body weight `B`).

## 3. Embedding provider

### Protocol

`EmbeddingProvider` is a typing protocol with:

- `dimensions: int`
- `embed(texts: Sequence[str]) -> list[list[float]]`

Every returned vector has length `dimensions` and L2 norm `1.0` within `1e-6`.

### `DeterministicEmbeddingProvider`

- No network, no AWS, no randomness from the process RNG. The same input text always yields the same vector.
- Token-level feature hashing: overlapping tokens produce a higher cosine similarity than disjoint tokens. Cosine similarity between `"json schema generation"` and `"schema json"` is strictly greater than similarity between `"json schema generation"` and `"mypy plugin crash"`.
- Empty string still returns a unit vector of the configured dimension (default 1024).

### `BedrockEmbeddingProvider`

- Calls AWS Bedrock Runtime `invoke_model` with model id `amazon.titan-embed-text-v2:0` unless overridden.
- Request body JSON contains `inputText`, `dimensions` equal to `self.dimensions`, and `normalize: true`.
- Response body JSON field `embedding` is the returned vector.
- The boto3 client is injected (constructor argument). Tests never construct a real AWS session.

## 4. Label taxonomy mapping

`map_triage_category(labels: Sequence[str]) -> str` maps `pydantic/pydantic` GitHub label names (case-insensitive, surrounding whitespace ignored) onto the eight taxonomy values.

Specificity order (first match wins when several labels map):

1. `json_schema` — `topic-json schema`
2. `type_checking` — `topic-type checking`, `topic-mypy plugin`, `topic-type assignability`, `topic-annotations`
3. `serialization` — `topic-serialization`, `topic-validators-serializers`, `topic-unset`
4. `performance` — `topic-performance`, `relnotes-performance`
5. `documentation` — `documentation`
6. `bug` — `bug v1`, `bug v2`, `relnotes-fix`
7. `feature_request` — `feature request`, `relnotes-feature`
8. `other` — any other label set, including empty.

Examples that must hold:

- `["bug V2", "topic-json schema"]` → `json_schema`
- `["bug V2", "topic-mypy plugin"]` → `type_checking`
- `["feature request", "documentation"]` → `documentation`
- `["question", "pending"]` → `other`
- `[]` → `other`

## 5. Ingestion

### Corpus sources

A source yields closed issues and markdown documents.

`FixtureCorpusSource(root)` reads `root/issues.json` and every `root/docs/**/*.md`. It performs no HTTP.

`GithubCorpusSource` uses the public GitHub REST API:

- Closed issues: `GET /repos/{owner}/{repo}/issues?state=closed&per_page=100` and follows `rel="next"` Link headers until none remain.
- Items that contain a `pull_request` key are discarded.
- Markdown: walks `GET /repos/{owner}/{repo}/contents/docs` recursively and downloads files whose path ends in `.md`.
- On HTTP `429` or `403` with `Retry-After` or `X-RateLimit-Remaining: 0`, the client sleeps according to `Retry-After` seconds (or until `X-RateLimit-Reset`) and retries the same request. After five failed attempts it raises.
- Sleep is performed through an injectable sleeper so tests do not wait in real time.

Default owner/repo is `pydantic/pydantic`.

### Markdown chunking

`chunk_markdown(source_path, text)`:

- Title is the first ATX h1 (`# `) if present, otherwise the file stem of `source_path`.
- The document is split on ATX headings at level 2 or deeper (`##`–`######`).
- A segment longer than 1500 characters is split on blank lines into windows of at most 1500 characters with 120 characters of overlap.
- Whitespace-only segments are dropped.
- Resulting chunks have `chunk_index` starting at 0 and increasing by 1.

### Persistence

`ingest_corpus(conn, source, embeddings) -> IngestStats` upserts:

- Issues into `historical_issues` with `ON CONFLICT (github_issue_number) DO UPDATE` of `title`, `body`, `raw_labels`, `triage_category`, `resolution_summary`, `embedding`, `metadata`, `updated_at`.
- Document chunks into `documents` with `ON CONFLICT (source_path, chunk_index) DO UPDATE` of `title`, `content`, `embedding`, `metadata`, `updated_at`.

`raw_labels` is a JSON array of the original GitHub label name strings.

`resolution_summary` is the first non-empty paragraph of `body`, truncated to 240 characters (Phase 1 has no LLM summarizer).

`metadata` for issues includes at least `repo`, `html_url`, `closed_at`, and `triage_category`.

`metadata` for documents includes at least `repo` and `kind` = `markdown`.

Re-ingesting the same fixture corpus does not increase row counts. Re-ingesting an issue whose body changed updates `body`, `tsv`, and `embedding` on the existing `github_issue_number`.

`IngestStats` reports `issues_upserted` and `documents_upserted` equal to the number of rows written (inserts plus updates). Pull-request items are not counted.

## 6. Hybrid search

`hybrid_search(conn, *, table, query_text, query_embedding, metadata_filter=None, limit=10, candidate_k=50, rrf_k=60) -> list[SearchHit]`

`table` is `historical_issues` or `documents`.

### Ranking

Two candidate lists of size `candidate_k`, both restricted by `metadata @> metadata_filter` when `metadata_filter` is not `None`:

1. Vector: `ORDER BY embedding <=> query_embedding` (cosine distance). Rank `1` is nearest.
2. Text: rows matching `tsv @@ plainto_tsquery('english', query_text)`, `ORDER BY ts_rank_cd(tsv, query) DESC`. Rank `1` is highest rank.

Reciprocal Rank Fusion:

```
rrf_score = Σ 1 / (rrf_k + rank_i)
```

over the lists that contain the row. Missing list membership contributes `0`. `rrf_k` defaults to `60`.

Results are ordered by `rrf_score` descending, then `id` ascending, truncated to `limit`.

### `SearchHit` fields

- `id`, `title`, `content` (`body` for issues, `content` for documents)
- `rrf_score: float`
- `vector_rank: int | None` (1-based)
- `text_rank: int | None` (1-based)
- `cosine_distance: float | None`
- `ts_rank: float | None`
- `metadata: dict`

When a row appears in both lists, `rrf_score` equals `1/(rrf_k+vector_rank) + 1/(rrf_k+text_rank)` within `1e-9`.

A metadata filter that matches no row returns `[]`.

A query whose text matches nothing and whose embedding is orthogonal enough that candidates still exist from the vector list may return vector-only hits (`text_rank is None`, `vector_rank` set). Tests seed at least one lexical miss that remains retrievable by vector similarity.

## 7. Tickets and `SELECT ... FOR UPDATE SKIP LOCKED` queue

### Submit

`submit_ticket(conn, *, idempotency_key, title, body, metadata=None) -> Ticket`

- Inserts a `tickets` row. `ON CONFLICT (idempotency_key) DO NOTHING` then selects the existing row, so the returned `id` is stable for a given key.
- Inserts a `triage_jobs` row for that ticket with `status='pending'`, `retry_count=0`, `max_retries=3`, `available_at <= now()`. `ON CONFLICT (ticket_id) DO NOTHING`.
- A second submit with the same key does not create a second ticket or a second job.

### Claim

`claim_jobs(conn, *, worker_id, batch_size=1) -> list[Job]`

In one transaction:

```
SELECT id FROM triage_jobs
WHERE status IN ('pending', 'failed')
  AND available_at <= now()
  AND retry_count < max_retries
ORDER BY available_at ASC, created_at ASC
LIMIT batch_size
FOR UPDATE SKIP LOCKED
```

then sets `status='in_progress'`, `claimed_at=now()`, `claimed_by=worker_id`, `updated_at=now()` on those rows and commits.

Observable:

- Two connections claiming concurrently never receive the same `id`.
- The union of claimed ids equals the set of claimable jobs when total jobs `<=` sum of batch sizes.
- Jobs with `available_at` in the future are not claimed.
- `completed` and `dead_letter` jobs are never claimed.
- Row locks are released on commit so a subsequent claimer on the same connection pool can proceed.

### Complete and fail

`complete_job(conn, job_id)` sets `status='completed'`, `last_error=NULL`, `updated_at=now()`.

`fail_job(conn, job_id, error, backoff)` increments `retry_count` and stores `last_error=error`:

- If `retry_count >= max_retries`, `status='dead_letter'`.
- Else `status='failed'` and `available_at=now()+backoff`.

A failed job becomes claimable again once `available_at` is in the past and `retry_count < max_retries`. After `max_retries` failures the job stays `dead_letter`.

## 8. Reproducible `EXPLAIN (ANALYZE, BUFFERS)` benchmarks

`python -m issue_triage benchmark` (or the `issue-triage benchmark` console script):

1. Connects with `DATABASE_URL`.
2. Runs `alembic upgrade head`.
3. Seeds `issue_count` historical issues (default 500) and `document_count` document chunks (default 200) using `DeterministicEmbeddingProvider` and a numeric `--seed` (default `42`).
4. Runs `ANALYZE` on `historical_issues`, `documents`, and `triage_jobs`.
5. Submits `queue_jobs` tickets/jobs (default 100).
6. Executes `EXPLAIN (ANALYZE, BUFFERS)` for:
   - hybrid search on `historical_issues` (planner defaults)
   - the same hybrid search after `SET LOCAL enable_seqscan = off`
   - the `SKIP LOCKED` claim query (planner defaults)
   - the claim query after `SET LOCAL enable_seqscan = off`
7. Writes a markdown report to `--output` (default `benchmarks/phase1-explain.md`).

### Report contents

The report is deterministic for a fixed seed, database version, and extension version aside from `EXPLAIN` timings/buffers, which may vary by machine.

Required sections and substrings:

- PostgreSQL version string containing `16`
- `pgvector` extension version
- Seeded row counts matching the requested issue and document counts
- The seed integer
- `EXPLAIN (ANALYZE, BUFFERS)` for hybrid search and for claim
- `Buffers:`
- With seqscan disabled: evidence of `documents_embedding_hnsw` / `historical_issues_embedding_hnsw` or `Ann / HNSW` / `Index Scan` using those names, and of `triage_jobs_claim_idx` or an index scan on `triage_jobs`

Re-running with the same seed on a truncated database yields the same seeded `github_issue_number` set and the same document `(source_path, chunk_index)` set.

## 9. Verification gate

The following must succeed on a clean checkout:

1. PostgreSQL 16 with `pgvector` is running (`docker compose` or equivalent).
2. `alembic upgrade head && alembic downgrade base && alembic upgrade head`
3. `pytest` (including a real multi-connection `SKIP LOCKED` test)
4. `ruff check .`
5. `mypy src`
6. Benchmark script writes `benchmarks/phase1-explain.md`
7. Repository Python/SQL/YAML/shell files contain no `#` comment lines and no docstrings (`"""` / `'''` used as comments). String literals that are not documentation are allowed.
