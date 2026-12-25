## Technical Constraints
- Depends on: M4, M6, M9. Owns: `src/issue_triage/worker.py`, `src/issue_triage/triage.py`, `src/issue_triage/llm.py`, `src/issue_triage/pricing.py`, the Alembic revision that creates `triage_results`, `tests/test_worker.py`, `tests/fixtures_m7.py`. Edits: `src/issue_triage/api/tickets.py` (join `triage_results` into `GET /tickets/{id}` after M9 ships the null stub). Remains Wave 4 (M9 is Wave 2). Parallel with M15. May append `BEDROCK_TRIAGE_MODEL` to `.env.example` (no secret values).
- Parallel-wave isolation: this milestone does not edit `tests/conftest.py`. Tests use `tests/fixtures_m7.py` or fixtures local to `tests/test_worker.py`. Additions to `pyproject.toml` / `.env.example` are append-only single lines; if another same-wave PR also appends, land in ascending milestone number.
- Python 3.12 package `issue-triage` adds a worker (`python -m issue_triage worker`) that `claim_jobs` (M4) under a stable `worker_id`, runs a structured tool-calling loop through `TriageLLMProvider` (Bedrock Converse API behind the protocol; `FakeTriageLLMProvider` is the only provider tests construct), then **in a single database transaction** verifies ownership (`SELECT ... FOR UPDATE` on `triage_jobs` where `id = job_id AND claimed_by = worker_id AND status = 'in_progress'`), upserts a schema-validated `TriageResult` into `triage_results` **only if that lock succeeded**, and `complete_job(job_id, worker_id)` in the same transaction. Failures call `fail_job(job_id, worker_id, error, backoff_seconds=...)` (no `triage_results` write). Alembic adds `triage_results` (unique `ticket_id` FK → `tickets` ON DELETE CASCADE). If ownership was lost, the transaction rolls back: no `triage_results` row is inserted or updated, and `complete_job` is not applied.
- Tools exposed to the model are exactly `search_docs` and `search_similar_issues` (M6 `hybrid_search`). Max tool-call rounds per job is `8`. Transient LLM backoff is `min(1.0 * 2 ** retry_count, 60.0)` seconds (`fail_job` backoff argument).
- **`triage_result` JSON contract** (stored by M7 on `triage_results` and returned by `GET /tickets/{id}` after M7 wires the join; M9 returns `null` and never queries this table):

```json
{
  "category": "bug|feature_request|documentation|json_schema|type_checking|performance|serialization|other",
  "priority": "critical|high|medium|low",
  "confidence": 0.0,
  "citations": [
    {"id": "<uuid>", "source_type": "document|historical_issue", "title": "<str>", "snippet": "<str>"}
  ],
  "drafted_reply": "<str>",
  "escalated": false,
  "trace": [
    {"name": "search_docs|search_similar_issues|llm", "arguments": {}, "duration_ms": 0, "error": null}
  ],
  "usage": {
    "model_id": "<str>",
    "input_tokens": 0,
    "output_tokens": 0,
    "estimated_cost_usd": 0.0
  }
}
```

- `citations` are **structured objects persisted by M7** when writing `triage_results` (not reconstructed later by M9). Each cited id must appear in this loop's tool results; `source_type` is `"document"` for `search_docs` hits and `"historical_issue"` for `search_similar_issues` hits; `title` and `snippet` are copied from the `SearchHit` (`content` truncated to 240 chars for `snippet`). M13 renders `{title, id}` and reveals `snippet` on click with no extra route.
- `usage` is computed and stored by M7 from the provider usage object plus `src/issue_triage/pricing.py`: a checked-in unit-price table mapping `model_id` → `{input_usd_per_1k, output_usd_per_1k}` (unknown model id uses the `default` row). `estimated_cost_usd = input_tokens/1000 * input_usd_per_1k + output_tokens/1000 * output_usd_per_1k`. M13 and M10 read this stored object; they do not depend on M11 OTel spans for cost.
- M7 adds the `triage_results` migration/table and changes `GET /tickets/{id}` in `api/tickets.py` so that when a row exists it is serialized as `triage_result` using the contract above; when no row exists the key remains JSON `null`. Persist uses `INSERT ... ON CONFLICT (ticket_id) DO UPDATE` so a retried job is idempotent.
- Tests run 100% offline against real PostgreSQL 16 with `DeterministicEmbeddingProvider` and `FakeTriageLLMProvider` (scripted Converse-shaped tool-use then JSON). Scenario names map 1:1 to pytest cases. Zero comments and zero docstrings in code.

## Feature: Structured Tool-Calling Triage Worker

**Scenario: A claimed job is completed with schema-validated triage output**
- Given a pending ticket `"json schema extra fields"` and a triage model scripted to call `search_docs` then `search_similar_issues` then return valid JSON (category `json_schema`, priority `high`, confidence `0.9`, citation ids from the tool results, a drafted reply)
- When the triage worker claims and processes that job
- Then `triage_jobs.status` is `completed` and `last_error` is `NULL`
- And `triage_results` for that `ticket_id` stores the validated category, priority, confidence, drafted_reply, `escalated=false`
- And stored `citations` are objects `{id, source_type, title, snippet}` whose ids came from the tool results (`source_type` `"document"` or `"historical_issue"`)
- And stored `trace` lists both tool calls in order with names, arguments, and timings
- And stored `usage` includes `model_id`, `input_tokens`, `output_tokens`, and `estimated_cost_usd` from `pricing.py`

**Scenario: Tools are invoked with the triage model's arguments and results are fed back**
- Given the triage model whose first response is a tool-use of `search_docs` with `{"query_text": "BaseModel extra"}`
- When the triage worker processes the job
- Then `hybrid_search` is actually executed on `documents` with that query (deterministic embeddings)
- And the next call to the triage model includes the tool result payload (hit ids, titles, snippets)
- And `search_similar_issues` likewise searches `historical_issues`

**Scenario: Parallel tool results are sent in one user message**
- Given the triage model returns multiple `toolUse` blocks in a single turn (for example both `search_docs` and `search_similar_issues`)
- When the triage worker processes the job
- Then all resulting `toolResult` blocks are sent back together in a single `user` message in order
- And the conversation preserves strict `user`/`assistant` role alternation

**Scenario: An unknown tool name returns a structured tool error and does not crash**
- Given the triage model whose first response requests tool `"not_a_tool"`
- When the triage worker processes the job
- Then the triage worker does not raise
- And the next call to the triage model includes a tool-result error object `{ "error": { "code": "unknown_tool", "message": str } }`
- And the job is not `dead_letter` solely because of that unknown name (the loop continues or falls through to a schema-valid persist)

**Scenario: Invalid tool arguments return a structured tool error and do not crash**
- Given the triage model that calls `search_docs` with `{"query_text": 123}` or missing `query_text`
- When the triage worker processes the job
- Then `hybrid_search` is not invoked with invalid types
- And the next call to the triage model includes `{ "error": { "code": "invalid_tool_arguments", "message": str, "field": "query_text" } }`
- And the triage worker process does not crash

**Scenario: The tool-call loop stops at the cap with explicit fallback values**
- Given the triage model that requests a tool on every turn
- When the triage worker processes a job with max rounds `8`
- Then the triage model is not asked for a 9th tool round
- And a schema-valid `triage_results` row is stored with `category="other"`, `priority="low"`, `confidence=0.0`, `escalated=true`, `citations=[]`
- And the job is `completed` (not left `in_progress`, not `dead_letter`)
- And no hang occurs and no invalid JSON is stored

**Scenario: Transient triage model failure triggers fail_job with exponential backoff**
- Given the triage model that raises a timeout / 429-shaped transient error on the first call and a job with `retry_count=0`
- When the triage worker processes the claimed job
- Then `fail_job` is invoked: `status='failed'`, `retry_count` incremented, `last_error` set
- And `available_at` is approximately `now() + min(1.0 * 2 ** 0, 60.0)` seconds (1s); a job with `retry_count=5` before fail uses `min(1.0 * 2 ** 5, 60.0)` = `32`; `retry_count=10` is capped at `60`
- And no `triage_results` row is written

**Scenario: Transient tool failure triggers fail_job with backoff**
- Given the triage model that requests `search_docs` and the search layer raises a transient database error
- When the triage worker processes the job
- Then the job is `failed` with `last_error` set and a future `available_at` using the same backoff formula
- And no `triage_results` row is written

**Scenario: Invalid JSON on the first try followed by valid JSON on retry persists the valid result**
- Given the triage model whose first final message is not valid JSON and whose second final message is valid schema JSON (`category="bug"`, `escalated=false`, citations from tool results)
- When the triage worker processes the job
- Then the triage model is invoked one extra time after the first parse failure
- And the persisted row is the valid payload (`category="bug"`, `escalated=false`)
- And the job is `completed`

**Scenario: Invalid JSON is retried once then escalated without persisting corrupted output**
- Given the triage model whose first final message is not valid JSON and whose second final message is also not valid JSON
- When the triage worker processes the job
- Then the triage model is invoked one extra time after the first parse failure (a single retry)
- And no raw invalid payload is stored in `triage_results`
- And a schema-valid envelope is persisted with `escalated=true` and `category="other"`
- And the job is `completed` — never `completed` with unparseable JSON

**Scenario: Invalid schema (unknown category / bad confidence) is retried once then escalated**
- Given the triage model that returns JSON with `category="not-a-class"` or `confidence=1.5` on both the first final message and the retry
- When the triage worker processes the job
- Then the first payload is rejected by schema validation
- And after one retry still invalid, nothing that violates the schema is persisted
- And a schema-valid envelope is stored with `escalated=true` and `category="other"` and the job is `completed`

**Scenario: The triage worker claims with FOR UPDATE SKIP LOCKED and does not double-process**
- Given two triage worker processes and one pending job
- When both attempt to claim/process
- Then exactly one writes `triage_results` and `complete_job`
- And the other observes an empty claim

**Scenario: A retried job upserts triage_results on ticket_id**
- Given a `triage_results` row already exists for `ticket_id=T` from a previous attempt
- When the triage worker completes the job again (reclaim after fail, or a second persist)
- Then `INSERT ... ON CONFLICT (ticket_id) DO UPDATE` leaves exactly one `triage_results` row for `T`
- And the row contains the latest validated payload
- And the caller does not observe a unique-violation

**Scenario: An empty search result set still produces a schema-valid result**
- Given a corpus that matches nothing and the triage model that returns valid JSON with `citations=[]` and low confidence
- When the triage worker processes the job
- Then `complete_job` runs
- And `citations` is `[]` (not fabricated ids)

**Scenario: Token and model metadata come from the triage model usage object and pricing.py**
- Given the triage model reports `input_tokens=100`, `output_tokens=40`, and a `model_id` matching a pricing row `{input_usd_per_1k: 0.001, output_usd_per_1k: 0.002}`
- When the job completes
- Then stored `usage` has that `model_id`, `input_tokens=100`, `output_tokens=40`, and `estimated_cost_usd=0.00018` within `1e-9`
- And `GET /tickets/{id}` (after M7 wires the join) returns `triage_result` with that `usage` plus `category`, `priority`, `confidence`, structured `citations`, `drafted_reply`, `escalated`, and `trace`

**Scenario: GET /tickets/{id} joins triage_results when present and stays null otherwise**
- Given M9's handler already returns `triage_result: null` without querying the table
- When M7's migration is applied and a result is persisted for ticket `T`
- Then `GET /tickets/{T}` returns `triage_result` matching the contract above
- And `GET /tickets/{U}` for a ticket with no row still returns `"triage_result": null`

**Scenario: A triage worker whose lease was reclaimed does not overwrite triage_results**
- Given triage worker `"a"` claimed a job, produced a schema-valid result, and meanwhile triage worker `"b"` reclaimed the stale lease
- When `"a"` opens one transaction that locks ownership (`claimed_by="a"`, `status='in_progress'`), would upsert `triage_results`, and would `complete_job(job_id, worker_id="a")`
- Then the ownership lock finds no matching row (stale owner)
- And the transaction rolls back: zero `triage_results` rows are inserted or updated for that `ticket_id`
- And the job remains `in_progress` with `claimed_by="b"`
- And a concurrent inspect of `triage_results` never observes a write from `"a"` that outlived the rollback

**Scenario: Triage worker idle on an empty queue is a clean no-op**
- Given no claimable jobs
- When the triage worker runs one poll iteration
- Then it does not raise
- And it does not write `triage_results`
