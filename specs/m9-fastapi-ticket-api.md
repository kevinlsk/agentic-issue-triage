## Technical Constraints
- Depends on: M4. Owns: `src/issue_triage/api/app.py`, `src/issue_triage/api/tickets.py`, `src/issue_triage/api/__init__.py`, `tests/test_tickets_api.py`, `tests/fixtures_m9.py`. Parallel with M5. Adds FastAPI/uvicorn to package extras (append-only `pyproject.toml` / `.env.example`); do not add health routes (M14) or telemetry (M11).
- Parallel-wave isolation: this milestone does not edit `tests/conftest.py`. Tests use `tests/fixtures_m9.py` or fixtures local to `tests/test_tickets_api.py`. Additions to `pyproject.toml` / `.env.example` are append-only single lines; if another same-wave PR also appends, land in ascending milestone number.
- Python 3.12 FastAPI app (uvicorn-runnable) uses M4 `submit_ticket(conn, *, idempotency_key, title, body, metadata=None) -> SubmitResult`. Maps `outcome="created"` → HTTP `202`, `"replayed"` → `200`, `"conflict"` → `409`.
- JSON contracts: `POST /tickets` (header `Idempotency-Key`, body `{title, body, metadata?}`), `GET /tickets/{id}`, `GET /tickets?limit&offset`.
- **`GET /tickets/{id}` response shape** (M9 always serializes `triage_result` as JSON `null` and **does not query** `triage_results` — that table does not exist until M7):

```json
{
  "ticket": {
    "id": "<uuid>",
    "title": "<str>",
    "body": "<str>",
    "idempotency_key": "<str>",
    "metadata": {},
    "created_at": "<iso-8601>",
    "updated_at": "<iso-8601>"
  },
  "job": {
    "id": "<uuid>",
    "ticket_id": "<uuid>",
    "status": "pending|in_progress|completed|failed|dead_letter",
    "retry_count": 0,
    "max_retries": 3,
    "available_at": "<iso-8601>",
    "last_error": null,
    "claimed_at": null,
    "claimed_by": null
  },
  "triage_result": null
}
```

- After M7, `triage_result` is either `null` or the object defined in `specs/m7-bedrock-triage-worker.md` (`citations` as `{id, source_type, title, snippet}`, `usage` as `{model_id, input_tokens, output_tokens, estimated_cost_usd}`). M9 tests never assert a non-null `triage_result`.
- `GET /tickets` envelope is `{ "items": [ { "ticket": { "id", "title" }, "job": { "status" } } ], "total": int, "limit": int, "offset": int }`.
- Structured error envelopes for `409` and `404` use `{ "error": { "code": str, "message": str, "field": str | null } }`. M9 `422` tests assert **status code only** (malformed UUID, out-of-range `limit`/`offset`); M14 owns the custom structured `422` envelope and the missing-title / missing-header cases.
- Tests run 100% offline with FastAPI `TestClient` (or httpx `ASGITransport`) against real PostgreSQL 16. Scenario names map 1:1 to pytest cases. Zero comments and zero docstrings in code.

## Feature: Ticket Submission & Lookup API

**Scenario: POST /tickets returns 202 with the ticket and a pending job**
- Given a migrated database and a client
- When `POST /tickets` is sent with header `Idempotency-Key: k1` and JSON `{"title": "Crash on schema", "body": "repro", "metadata": {"source": "ui"}}`
- Then the response status is `202`
- And the JSON body includes `ticket.id` (UUID), `ticket.title`, `ticket.body`, `ticket.idempotency_key="k1"`, `ticket.metadata`, `ticket.created_at`
- And it includes `job.id`, `job.status="pending"`, `job.ticket_id` equal to `ticket.id`
- And a subsequent SQL count shows one `tickets` row and one `triage_jobs` row

**Scenario: Duplicate Idempotency-Key with the same payload returns 200 and does not enqueue a second job**
- Given a successful `POST /tickets` with `Idempotency-Key: k1` and body `B` already returned `202` with ticket id `T` and job id `J`
- When the identical request is sent again
- Then the response status is `200`
- And `ticket.id` is `T` and `job.id` is `J`
- And `triage_jobs` still has exactly one row for `T`

**Scenario: Duplicate Idempotency-Key with a different title or body returns 409**
- Given an existing ticket stored under `Idempotency-Key: k1` with title `"A"`
- When `POST /tickets` is sent with the same key and title `"B"`
- Then the response status is `409`
- And the structured error envelope has `error.code="idempotency_conflict"`
- And no second job is inserted

**Scenario: GET /tickets/{id} returns the ticket, job status, and null triage_result**
- Given a submitted ticket `T` whose job is `pending`
- When `GET /tickets/{T}` is sent
- Then the status is `200`
- And the body matches the response shape above (`ticket` fields, `job.status="pending"`)
- And `"triage_result"` is present and JSON `null`
- And the handler does not query a `triage_results` table (M7 adds that table and the join)

**Scenario: GET /tickets/{id} keeps triage_result null even if the job is in_progress or completed**
- Given a ticket whose job is `pending`, `in_progress`, or `completed`
- When `GET /tickets/{id}` is sent in M9
- Then the JSON always includes `triage_result`
- And `triage_result` is `null`

**Scenario: GET /tickets/{id} for an unknown UUID returns 404**
- Given no ticket with id `00000000-0000-0000-0000-000000000001`
- When `GET /tickets/00000000-0000-0000-0000-000000000001` is sent
- Then the status is `404`
- And the structured error envelope has `error.code="not_found"`

**Scenario: GET /tickets/{id} with a malformed UUID returns 422**
- Given a running app
- When `GET /tickets/not-a-uuid` is sent
- Then the status is `422`
- And M9 does not assert a custom error envelope (M14 owns that contract)

**Scenario: GET /tickets lists recent tickets with limit/offset pagination**
- Given 5 submitted tickets with distinct `created_at` (or insert order)
- When `GET /tickets?limit=2&offset=0` then `GET /tickets?limit=2&offset=2` then `GET /tickets?limit=2&offset=4` are sent
- Then each response body is `{ "items": [...], "total": 5, "limit": 2, "offset": <requested> }`
- And each `items` array has at most 2 entries
- And the three pages together cover all 5 tickets without duplicates
- And items are ordered by `created_at` descending, then `id` descending
- And each item includes `ticket.id`, `ticket.title`, `job.status`

**Scenario: Pagination defaults and bounds**
- Given 25 tickets
- When `GET /tickets` is sent with no query string
- Then the body is `{ "items": [...], "total": 25, "limit": 20, "offset": 0 }` and `items` has at most 20 entries (default `limit=20`)
- And `GET /tickets?limit=1000` is rejected with `422` (`limit` max `100`; status code only)
- And `GET /tickets?limit=0`, `limit=-1`, or `offset=-1` returns `422` (status code only)
- And `GET /tickets?offset=25` returns `{ "items": [], "total": 25, "limit": 20, "offset": 25 }` with status `200`

**Scenario: POST /tickets with missing body defaults body to empty string**
- Given a client
- When `POST /tickets` is sent with `Idempotency-Key` and JSON `{"title": "Only title"}`
- Then the status is `202`
- And the stored and returned `ticket.body` is `""`

**Scenario: Extra JSON properties on POST /tickets are ignored**
- Given a client
- When `POST /tickets` is sent with `{"title": "T", "body": "", "unknown_field": 1}` and a valid `Idempotency-Key`
- Then the status is `202`
- And the extra field is not required to be echoed
