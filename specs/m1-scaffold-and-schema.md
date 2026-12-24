### Technical Constraints
- Python 3.12 (`pyproject.toml` with package `issue-triage`, SQLAlchemy, Alembic, psycopg, pgvector, pydantic-settings, dev extras `pytest`, `ruff`, `mypy`), `docker-compose.yml` running `pgvector/pgvector:pg16` with `pg_isready` healthcheck, `.env.example` with `DATABASE_URL` and no secret values.
- Alembic is the sole schema mutation path, creating `documents`, `historical_issues`, `tickets`, and `triage_jobs`:
  - `documents`: UUID PK, `source_path`, `chunk_index >= 0`, `title`, `content`, `embedding vector(1024)`, stored generated `tsv tsvector` weighting `title` (`A`) over `content` (`B`), `metadata JSONB`, `created_at`, `updated_at`, unique `(source_path, chunk_index)`, HNSW cosine index on `embedding`, GIN indexes on `tsv` and `metadata`.
  - `historical_issues`: UUID PK, unique `github_issue_number`, `title`, `body`, `raw_labels JSONB`, `triage_category` check constraint (`bug`, `feature_request`, `documentation`, `json_schema`, `type_checking`, `performance`, `serialization`, `other`), `resolution_summary`, `embedding vector(1024)`, stored generated `tsv tsvector` weighting `title` (`A`) over `body` (`B`), `metadata JSONB`, `created_at`, `updated_at`, HNSW cosine index on `embedding`, GIN indexes on `tsv` and `metadata`.
  - `tickets`: UUID PK, unique `idempotency_key`, `title`, `body`, `metadata JSONB`, `created_at`, `updated_at`.
  - `triage_jobs`: UUID PK, unique `ticket_id` FK -> `tickets(id)` ON DELETE CASCADE, `status` check constraint (`pending`, `in_progress`, `completed`, `failed`, `dead_letter`), `retry_count` check constraint (`retry_count >= 0`), `max_retries` check constraint (`max_retries > 0`), `available_at`, `last_error`, `claimed_at`, `claimed_by`, `created_at`, `updated_at`, partial claim index on `(available_at, created_at)` where `status IN ('pending', 'failed')`.
- Tests run 100% offline against real PostgreSQL 16 (`pgvector/pgvector:pg16`).
- Zero comments and zero docstrings in code.

### Feature: Schema & Migrations

**Scenario: Clean migration round-trip**
- Given a migrated PostgreSQL 16 database
- When Alembic downgrades to `base` and upgrades back to `head`
- Then all four tables are dropped cleanly and recreated without error

**Scenario Outline: Invalid field values rejected by database constraints**
- Given a migrated database
- When a row is written with an invalid `<field>` value `<value>` via `<operation>`
- Then PostgreSQL raises a check-constraint violation

| field | operation | value |
| --- | --- | --- |
| `historical_issues.triage_category` | `INSERT` | `"unknown_category"` |
| `triage_jobs.status` | `INSERT` | `"unknown_status"` |
| `triage_jobs.status` | `UPDATE` | `"unknown_status"` |
| `documents.chunk_index` | `INSERT` | `-1` |
| `triage_jobs.retry_count` | `INSERT` | `-1` |
| `triage_jobs.max_retries` | `INSERT` | `0` |

**Scenario: Duplicate unique keys rejected**
- Given an existing row in `documents`, `historical_issues`, `tickets`, or `triage_jobs`
- When a second row is inserted with the same `(source_path, chunk_index)`, `github_issue_number`, `idempotency_key`, or `ticket_id`
- Then PostgreSQL raises a unique-violation error

**Scenario: Deleting a ticket cascades to its triage job**
- Given a ticket with an associated `triage_jobs` row
- When the ticket is deleted
- Then its `triage_jobs` row is automatically deleted as well

**Scenario: Title tokens rank higher than body/content tokens in generated `tsvector`**
- Given a `historical_issues` row and a `documents` row where one unique token appears only in `title` and another appears only in `body`/`content`
- When full-text rank (`ts_rank_cd`) is computed for each token
- Then the title token scores strictly higher than the body/content token on both tables

**Scenario: Orphan `triage_jobs` rejected**
- Given a migrated database
- When a `triage_jobs` row is inserted with a `ticket_id` that does not exist in `tickets`
- Then PostgreSQL raises a foreign-key violation (`ForeignKeyViolation`)

**Scenario: Wrong embedding dimensions rejected**
- Given a migrated database
- When a row is inserted into `documents` or `historical_issues` with an embedding vector whose length is not `1024` (e.g. 3 dimensions)
- Then PostgreSQL rejects it with a data error (`DataError`)
