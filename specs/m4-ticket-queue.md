## Technical Constraints
- Depends on: M1. Owns: `src/issue_triage/queue.py`, `tests/test_queue.py`, `tests/fixtures_m4.py`. Parallel with M3 and M12 (disjoint paths).
- Parallel-wave isolation: this milestone does not edit `tests/conftest.py`. Tests use `tests/fixtures_m4.py` or fixtures local to `tests/test_queue.py`. Additions to `pyproject.toml` / `.env.example` are append-only single lines; if another same-wave PR also appends, land in ascending milestone number.
- Python 3.12 package `issue-triage` exposes `submit_ticket`, `claim_jobs`, `complete_job`, and `fail_job` over M1 `tickets` and `triage_jobs` (`SELECT ... FOR UPDATE SKIP LOCKED` on partial index `triage_jobs_claim_idx`, unique `idempotency_key` and `ticket_id`). Default `max_retries` is `3`. Default `claim_timeout_seconds` is `300` (uses M1 `triage_jobs.claimed_at`; there is no `started_at` column).
- `submit_ticket(conn, *, idempotency_key: str, title: str, body: str, metadata: dict[str, Any] | None = None) -> SubmitResult`. `metadata=None` is stored as `{}`. `SubmitResult` has `ticket`, `job`, and `outcome` where `outcome` is exactly one of `"created"` (new insert), `"replayed"` (idempotent match: same key and same `title`/`body`/`metadata`), or `"conflict"` (same key, different payload). Callers never see a raw unique-violation. M9 maps `created` → `202`, `replayed` → `200`, `conflict` → `409`.
- `complete_job(conn, job_id, worker_id)` and `fail_job(conn, job_id, worker_id, error, *, backoff_seconds)`. Both verify `claimed_by == worker_id` and `status == 'in_progress'`. A mismatched `worker_id` (stale owner whose lease was reclaimed) raises a domain error and does not mutate `status`, `retry_count`, `last_error`, `claimed_by`, or `claimed_at`.
- Claim SQL (one transaction) selects rows that are either (`status IN ('pending', 'failed') AND available_at <= now() AND retry_count < max_retries`) **or** (`status = 'in_progress' AND claimed_at IS NOT NULL AND claimed_at <= now() - make_interval(secs => claim_timeout_seconds)`), `ORDER BY available_at ASC, created_at ASC`, `LIMIT batch_size`, `FOR UPDATE SKIP LOCKED`. Fresh `in_progress` rows (`claimed_at` within the timeout) are not selected. For a selected **stale** `in_progress` row: if `retry_count >= max_retries`, set `status='dead_letter'` and **do not** return it; otherwise increment `retry_count` by 1, set `status='in_progress'`, `claimed_at=now()`, `claimed_by=worker_id`, and return it. Newly claimed `pending`/`failed` rows set `status='in_progress'`, `claimed_at=now()`, `claimed_by=worker_id` without incrementing `retry_count`.
- Tests run 100% offline against real PostgreSQL 16 (`pgvector/pgvector:pg16`), including a multi-connection claim test and a duplicate-key race. Scenario names map 1:1 to pytest cases. Zero comments and zero docstrings in code.

## Feature: SELECT ... FOR UPDATE SKIP LOCKED Ticket Queue

**Scenario: Sequential duplicate idempotency_key returns the same ticket and a single job**
- Given a migrated database
- When `submit_ticket` is called twice with the same `idempotency_key`, `title`, `body`, and `metadata`
- Then both calls return the same ticket `id`
- And the first call's `outcome` is `"created"` and the second call's `outcome` is `"replayed"`
- And `tickets` has one row for that key and `triage_jobs` has one row for that `ticket_id`
- And the job is `pending` with `retry_count=0`, `max_retries=3`, and `available_at <= now()`

**Scenario: Concurrent duplicate idempotency_key race returns one ticket and one job**
- Given two connections calling `submit_ticket` at the same time with the same `idempotency_key` and the same payload
- When both calls complete
- Then both callers receive the same ticket `id`
- And each `outcome` is `"created"` or `"replayed"` (never `"conflict"`)
- And exactly one `tickets` row and one `triage_jobs` row exist for that key
- And neither caller observes a raw unique-violation error

**Scenario: Distinct idempotency keys create distinct tickets and jobs**
- Given a migrated database
- When `submit_ticket` is called with keys `"a"` and `"b"`
- Then two tickets and two jobs exist
- And each job's `ticket_id` points at the matching ticket
- And both outcomes are `"created"`

**Scenario: Conflicting payload on an existing idempotency_key is outcome conflict**
- Given an existing ticket stored under key `"k1"` with title `"A"`, body `"x"`, metadata `{}`
- When `submit_ticket` is called with the same key and title `"B"` (or a different `body` or `metadata`)
- Then `outcome` is `"conflict"`
- And the returned `ticket`/`job` are the existing rows (title remains `"A"`)
- And no second `tickets` or `triage_jobs` row is inserted

**Scenario: metadata None is stored as an empty object**
- Given a migrated database
- When `submit_ticket` is called with `metadata=None`
- Then the stored `tickets.metadata` is `{}`
- And a second call with `metadata={}` and the same key/title/body has `outcome="replayed"`

**Scenario: Concurrent multi-connection claim_jobs never duplicates a claim**
- Given `N` claimable jobs (`N >= 4`) and four connections each calling `claim_jobs` with `batch_size=2` in overlapping transactions
- When all claims commit
- Then no `job.id` appears in more than one returned list
- And the union of returned ids equals the set of jobs that were claimable at the start if `N <=` the sum of batch sizes, otherwise exactly `sum(batch_size)` jobs are claimed
- And every claimed row has `status='in_progress'`, `claimed_by` equal to that caller’s `worker_id`, and `claimed_at` set

**Scenario: Concurrent claims across mixed pending and stale in_progress jobs do not over-lock**
- Given 2 pending jobs and 2 stale `in_progress` jobs whose `claimed_at` is older than `claim_timeout_seconds`
- And two connections each calling `claim_jobs` with `batch_size=2` in overlapping transactions
- When both claims complete
- Then each triage worker returns 2 jobs
- And the two returned id sets are disjoint
- And the union of returned ids is all 4 jobs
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

**Scenario: completed, dead_letter, fresh in_progress, and future-available jobs are skipped**
- Given one job in each of `completed`, `dead_letter`, `in_progress` with `claimed_at` within `claim_timeout_seconds`, `pending` with `available_at` in the future, and `pending` with `available_at` in the past
- When `claim_jobs` is called with `batch_size=10`
- Then only the past-`available_at` `pending` job is returned
- And the other four rows keep their original `status`

**Scenario: A stale in_progress job is reclaimable after claim_timeout_seconds**
- Given `claim_timeout_seconds=300` and an `in_progress` job with `retry_count=0`, `max_retries=3`, and `claimed_at` `301` seconds in the past (test sets the column or uses an injected clock)
- And a second `in_progress` job whose `claimed_at` is `10` seconds in the past
- When `claim_jobs` is called with `batch_size=10` by `worker_id="b"`
- Then only the stale job is returned
- And its `claimed_by` is `"b"` and `claimed_at` is advanced to now
- And `retry_count` is `1` (reclaim increments so a crashing triage worker cannot loop forever)
- And the fresh `in_progress` job is not returned

**Scenario: A stale in_progress job at max_retries is dead-lettered instead of reclaimed**
- Given an `in_progress` job with `retry_count=3`, `max_retries=3`, and `claimed_at` older than `claim_timeout_seconds`
- When `claim_jobs` is called with `batch_size=10`
- Then that job is not returned
- And its `status` is `'dead_letter'` with `retry_count=3`
- And subsequent `claim_jobs` never returns it

**Scenario: complete_job and fail_job reject a stale worker_id after reclaim**
- Given triage worker `"a"` claimed a job and then triage worker `"b"` reclaimed it after `claim_timeout_seconds`
- When `"a"` calls `complete_job(job_id, worker_id="a")` or `fail_job(job_id, worker_id="a", error="late")`
- Then a clear domain error is raised (stale owner)
- And `status` remains `'in_progress'`, `claimed_by` remains `"b"`, and `retry_count` / `last_error` are unchanged
- And `"b"` can still `complete_job(job_id, worker_id="b")` successfully

**Scenario: A failed job with a future backoff is unclaimable until available_at elapses**
- Given a claimed job owned by `worker_id="a"`
- When `fail_job` is called with `worker_id="a"` and a backoff of 30 seconds
- Then `status='failed'`, `retry_count` is incremented by 1, `last_error` equals the supplied message, and `available_at` is approximately `now() + 30s`
- And `claim_jobs` returns `[]` while `available_at` is still in the future
- And after `available_at` is in the past (test sets the column or uses a clock/injected `now`), `claim_jobs` returns that job

**Scenario: Zero backoff is immediately reclaimable**
- Given a claimed job owned by `worker_id="a"`
- When `fail_job` is called with `worker_id="a"` and backoff `0`
- Then a subsequent `claim_jobs` on a new transaction can claim it

**Scenario: Reaching max_retries transitions the job to dead_letter**
- Given a job with `max_retries=3` and `retry_count=0`
- When it is claimed and `fail_job` is called three times with the claiming `worker_id` (re-claiming after each non-terminal fail)
- Then after the third `fail_job`, `status='dead_letter'` and `retry_count=3`
- And subsequent `claim_jobs` never returns it

**Scenario: complete_job marks completed and clears last_error**
- Given a claimed job owned by `worker_id="a"` that previously had `last_error` set from an earlier fail-and-reclaim
- When `complete_job` is called with `worker_id="a"`
- Then `status='completed'`, `last_error` is `NULL`, and `updated_at` advances
- And subsequent `claim_jobs` never returns it

**Scenario: complete_job on a missing or terminal job raises a domain error**
- Given no job with id `U`, a job already `completed`, and a job already `dead_letter`
- When `complete_job` is called with each of those ids and any `worker_id`
- Then a clear domain error is raised
- And the `completed` / `dead_letter` rows are not mutated (status, `last_error`, `retry_count` unchanged)

**Scenario: fail_job on a missing or terminal job raises a domain error**
- Given no job with id `U`, a job already `completed`, and a job already `dead_letter`
- When `fail_job` is called with each of those ids and any `worker_id`
- Then a clear domain error is raised
- And the terminal rows are not mutated and no new backoff is applied

**Scenario: complete_job and fail_job on a still-pending unclaimed job raise a domain error**
- Given a `pending` job that has never been claimed
- When `complete_job` or `fail_job` is called with any `worker_id`
- Then a clear domain error is raised
- And the row stays `pending` with `retry_count=0`

**Scenario: A second complete_job after a successful complete is a domain error**
- Given a job that `complete_job` already transitioned to `completed`
- When `complete_job` is called again with the original `worker_id`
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
- And it receives remaining claimable jobs, never the ones already `in_progress` unless those rows are stale past `claim_timeout_seconds`
