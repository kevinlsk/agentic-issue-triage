## Technical Constraints
- Depends on: M4, M6. Owns: `src/issue_triage/worker.py`, `src/issue_triage/triage.py`, `src/issue_triage/llm.py`, the Alembic revision that creates `triage_results`, `tests/test_worker.py`. Parallel with M15. May add `BEDROCK_TRIAGE_MODEL` to `.env.example` (no secret values).
- Python 3.12 package `issue-triage` adds a worker (`python -m issue_triage worker`) that `claim_jobs` (M4), runs a structured tool-calling loop through `TriageLLMProvider` (Bedrock Converse API behind the protocol; `FakeTriageLLMProvider` is the only provider tests construct), and persists a schema-validated `TriageResult` then `complete_job`. Alembic adds `triage_results` (unique `ticket_id` FK → `tickets` ON DELETE CASCADE) holding category, priority, confidence, citations, drafted_reply, escalated, trace, token metadata.
- Tools exposed to the model are exactly `search_docs` and `search_similar_issues` (M6 `hybrid_search`). Max tool-call rounds per job is `8`. Output schema: `category` in the M1 eight-class taxonomy, `priority` in `critical|high|medium|low`, `confidence` in `[0.0, 1.0]`, `citations` as ids that must exist in this loop's tool results, `drafted_reply` string, `escalated` bool (M8 may later force this true).
- Tests run 100% offline against real PostgreSQL 16 with `DeterministicEmbeddingProvider` and `FakeTriageLLMProvider` (scripted Converse-shaped tool-use then JSON). Scenario names map 1:1 to pytest cases. Zero comments and zero docstrings in code.

## Feature: Structured Tool-Calling Triage Worker

**Scenario: A claimed job is completed with schema-validated triage output**
- Given a pending ticket `"json schema extra fields"` and a `FakeTriageLLMProvider` scripted to call `search_docs` then `search_similar_issues` then return valid JSON (category `json_schema`, priority `high`, confidence `0.9`, citation ids from the tool results, a drafted reply)
- When the worker claims and processes that job
- Then `triage_jobs.status` is `completed` and `last_error` is `NULL`
- And `triage_results` for that `ticket_id` stores the validated category, priority, confidence, citations, drafted_reply, `escalated=false`
- And stored `trace` lists both tool calls in order with names, arguments, and timings
- And stored token metadata includes `model_id`, `input_tokens`, `output_tokens`

**Scenario: Tools are invoked with the model's arguments and results are fed back**
- Given a fake provider whose first response is a tool-use of `search_docs` with `{"query_text": "BaseModel extra"}`
- When the worker processes the job
- Then `hybrid_search` is actually executed on `documents` with that query (deterministic embeddings)
- And the next provider call's conversation includes the tool result payload (hit ids and titles)
- And `search_similar_issues` likewise searches `historical_issues`

**Scenario: The tool-call loop stops at the cap**
- Given a fake provider that requests a tool on every turn
- When the worker processes a job with max rounds `8`
- Then the provider is not asked for a 9th tool round
- And a schema-valid `triage_results` row is stored with `escalated=true`
- And the job is `completed` (not left `in_progress`, not `dead_letter`)
- And no hang occurs and no invalid JSON is stored

**Scenario: Transient LLM failure triggers fail_job with backoff**
- Given a fake provider that raises a timeout / 429-shaped transient error on the first Converse call
- When the worker processes the claimed job
- Then `fail_job` is invoked: `status='failed'`, `retry_count` incremented, `last_error` set, `available_at` in the future
- And no `triage_results` row is written

**Scenario: Transient tool failure triggers fail_job with backoff**
- Given a fake provider that requests `search_docs` and the search layer raises a transient database error
- When the worker processes the job
- Then the job is `failed` with `last_error` set and a future `available_at`
- And no `triage_results` row is written

**Scenario: Invalid JSON is retried once then escalated without persisting corrupted output**
- Given a fake provider whose first final message is not valid JSON and whose second final message is also not valid JSON
- When the worker processes the job
- Then the provider is invoked one extra time after the first parse failure (a single retry)
- And no raw invalid payload is stored in `triage_results`
- And a schema-valid envelope is persisted with `escalated=true` and `category="other"`
- And the job is `completed` — never `completed` with unparseable JSON

**Scenario: Invalid schema (unknown category / bad confidence) is retried once then escalated**
- Given a fake provider that returns JSON with `category="not-a-class"` or `confidence=1.5` on both the first final message and the retry
- When the worker processes the job
- Then the first payload is rejected by schema validation
- And after one retry still invalid, nothing that violates the schema is persisted
- And a schema-valid envelope is stored with `escalated=true` and `category="other"` and the job is `completed`

**Scenario: The worker claims with FOR UPDATE SKIP LOCKED and does not double-process**
- Given two worker processes and one pending job
- When both attempt to claim/process
- Then exactly one writes `triage_results` and `complete_job`
- And the other observes an empty claim

**Scenario: An empty search result set still produces a schema-valid result**
- Given a corpus that matches nothing and a fake provider that returns valid JSON with `citations=[]` and low confidence
- When the worker processes the job
- Then `complete_job` runs
- And `citations` is `[]` (not fabricated ids)

**Scenario: Token and model metadata come from the provider usage object**
- Given a fake provider that reports `input_tokens=100`, `output_tokens=40`, `model_id="fake-triage"`
- When the job completes
- Then those values are stored on `triage_results` and a ticket lookup (SQL or M9 `GET /tickets/{id}`) returns `triage_result` with `usage` containing them plus `category`, `priority`, `confidence`, `citations`, `drafted_reply`, `escalated`, and `trace`

**Scenario: Worker idle on an empty queue is a clean no-op**
- Given no claimable jobs
- When the worker runs one poll iteration
- Then it does not raise
- And it does not write `triage_results`
