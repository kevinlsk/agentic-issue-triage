## Technical Constraints
- Python 3.12 package `issue-triage` exposes `submit_ticket`, `claim_jobs`, `complete_job`, and `fail_job` over M1 `tickets` and `triage_jobs` (`SELECT ... FOR UPDATE SKIP LOCKED` on partial index `triage_jobs_claim_idx`, unique `idempotency_key` and `ticket_id`). Default `max_retries` is `3`.
- Claim SQL (one transaction) selects `status IN ('pending', 'failed') AND available_at <= now() AND retry_count < max_retries`, `ORDER BY available_at ASC, created_at ASC`, `LIMIT batch_size`, `FOR UPDATE SKIP LOCKED`, then sets `status='in_progress'`, `claimed_at=now()`, `claimed_by=worker_id`.
- `python -m issue_triage benchmark` seeds a deterministic corpus with `DeterministicEmbeddingProvider` and writes `EXPLAIN (ANALYZE, BUFFERS)` markdown (default `benchmarks/m5-explain.md`).
- Tests run 100% offline against real PostgreSQL 16 (`pgvector/pgvector:pg16`), including a multi-connection claim test and a duplicate-key race. Scenario names map 1:1 to pytest cases. Zero comments and zero docstrings in code.

## Feature: SELECT ... FOR UPDATE SKIP LOCKED Ticket Queue

**Scenario: Sequential duplicate idempotency_key returns the same ticket and a single job**
- Given a migrated database
- When `submit_ticket` is called twice with the same `idempotency_key`, `title`, and `body`
- Then both calls return the same ticket `id`
- And `tickets` has one row for that key and `triage_jobs` has one row for that `ticket_id`
- And the job is `pending` with `retry_count=0`, `max_retries=3`, and `available_at <= now()`

**Scenario: Concurrent duplicate idempotency_key race returns one ticket and one job**
- Given two connections calling `submit_ticket` at the same time with the same `idempotency_key`
- When both calls complete
- Then both callers receive the same ticket `id`
- And exactly one `tickets` row and one `triage_jobs` row exist for that key
- And neither caller observes a raw unique-violation error

**Scenario: Distinct idempotency keys create distinct tickets and jobs**
- Given a migrated database
- When `submit_ticket` is called with keys `"a"` and `"b"`
- Then two tickets and two jobs exist
- And each job's `ticket_id` points at the matching ticket

**Scenario: Concurrent multi-connection claim_jobs never duplicates a claim**
- Given `N` claimable jobs (`N >= 4`) and four connections each calling `claim_jobs` with `batch_size=2` in overlapping transactions
- When all claims commit
- Then no `job.id` appears in more than one returned list
- And the union of returned ids equals the set of jobs that were claimable at the start if `N <=` the sum of batch sizes, otherwise exactly `sum(batch_size)` jobs are claimed
- And every claimed row has `status='in_progress'`, `claimed_by` equal to that caller’s `worker_id`, and `claimed_at` set

**Scenario: claim_jobs respects batch_size**
- Given 5 claimable jobs
- When one connection claims with `batch_size=2`
- Then exactly 2 jobs are returned
- And 3 claimable jobs remain for a subsequent claimer

**Scenario: An empty queue returns an empty list**
- Given no claimable jobs
- When `claim_jobs` is called with any positive `batch_size`
- Then the result is `[]`
- And no row is updated

**Scenario: completed, dead_letter, in_progress, and future-available jobs are skipped**
- Given one job in each of `completed`, `dead_letter`, `in_progress`, `pending` with `available_at` in the future, and `pending` with `available_at` in the past
- When `claim_jobs` is called with `batch_size=10`
- Then only the past-`available_at` `pending` job is returned
- And the other four rows keep their original `status`

**Scenario: A failed job with a future backoff is unclaimable until available_at elapses**
- Given a claimed job
- When `fail_job` is called with a backoff of 30 seconds
- Then `status='failed'`, `retry_count` is incremented by 1, `last_error` equals the supplied message, and `available_at` is approximately `now() + 30s`
- And `claim_jobs` returns `[]` while `available_at` is still in the future
- And after `available_at` is in the past (test sets the column or uses a clock/injected `now`), `claim_jobs` returns that job

**Scenario: Zero backoff is immediately reclaimable**
- Given a claimed job
- When `fail_job` is called with backoff `0`
- Then a subsequent `claim_jobs` on a new transaction can claim it

**Scenario: Reaching max_retries transitions the job to dead_letter**
- Given a job with `max_retries=3` and `retry_count=0`
- When it is claimed and `fail_job` is called three times (re-claiming after each non-terminal fail)
- Then after the third `fail_job`, `status='dead_letter'` and `retry_count=3`
- And subsequent `claim_jobs` never returns it

**Scenario: complete_job marks completed and clears last_error**
- Given a claimed job that previously had `last_error` set from an earlier fail-and-reclaim
- When `complete_job` is called
- Then `status='completed'`, `last_error` is `NULL`, and `updated_at` advances
- And subsequent `claim_jobs` never returns it

**Scenario: complete_job on a missing or terminal job raises a domain error**
- Given no job with id `U`, a job already `completed`, and a job already `dead_letter`
- When `complete_job` is called with each of those ids
- Then a clear domain error is raised
- And the `completed` / `dead_letter` rows are not mutated (status, `last_error`, `retry_count` unchanged)

**Scenario: fail_job on a missing or terminal job raises a domain error**
- Given no job with id `U`, a job already `completed`, and a job already `dead_letter`
- When `fail_job` is called with each of those ids
- Then a clear domain error is raised
- And the terminal rows are not mutated and no new backoff is applied

**Scenario: complete_job and fail_job on a still-pending unclaimed job raise a domain error**
- Given a `pending` job that has never been claimed
- When `complete_job` or `fail_job` is called
- Then a clear domain error is raised
- And the row stays `pending` with `retry_count=0`

**Scenario: A second complete_job after a successful complete is a domain error**
- Given a job that `complete_job` already transitioned to `completed`
- When `complete_job` is called again
- Then a clear domain error is raised
- And the row remains a single `completed` job

**Scenario: batch_size less than 1 is rejected**
- Given claimable jobs
- When `claim_jobs` is called with `batch_size=0` or `batch_size=-1`
- Then a clear domain error is raised
- And no job is claimed

**Scenario: Jobs are claimed in available_at then created_at order**
- Given three pending jobs where B has the earliest `available_at`, and A and C share that later `available_at` but A has the earlier `created_at`
- When `claim_jobs` is called with `batch_size=2`
- Then the returned ids are B then A

**Scenario: Locks are released on commit so a later claimer on the same pool can proceed**
- Given connection 1 has claimed a batch and committed
- When connection 2 calls `claim_jobs`
- Then connection 2 is not blocked on the committed rows
- And it receives remaining claimable jobs, never the ones already `in_progress`

## Feature: Reproducible EXPLAIN (ANALYZE, BUFFERS) Benchmarks

**Scenario: A fixed seed produces an identical seeded corpus across runs**
- Given a migrated database truncated of `historical_issues`, `documents`, `tickets`, and `triage_jobs`
- When the benchmark command is run twice with `--seed 42` and the same `issue_count`, `document_count`, and `queue_jobs`
- Then both runs insert the same set of `github_issue_number` values and the same set of `(source_path, chunk_index)` pairs
- And both runs submit the same number of tickets/jobs

**Scenario: The report records PostgreSQL 16, pgvector, row counts, seed, and Buffers**
- Given a successful benchmark run with `--seed 42`, `issue_count=500`, `document_count=200`, `queue_jobs=100`
- When the markdown report is read (default `benchmarks/m5-explain.md`)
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
- When `python -m issue_triage benchmark --output /tmp/explain.md` is run
- Then it runs `alembic upgrade head`, `ANALYZE` on `historical_issues`, `documents`, and `triage_jobs`, and writes the report to `/tmp/explain.md`

**Scenario: Default seed and counts are 42 / 500 / 200 / 100**
- Given no CLI overrides
- When the benchmark command is run
- Then it seeds 500 issues, 200 document chunks, and 100 jobs with seed `42`
- And embeddings come from `DeterministicEmbeddingProvider` (no AWS calls)
