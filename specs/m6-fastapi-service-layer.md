## Technical Constraints
- Python 3.12 package `issue-triage` adds a FastAPI app (uvicorn-runnable) that uses M5 `submit_ticket` / job lookup against real PostgreSQL 16. Runtime extras include FastAPI and uvicorn; `.env.example` still contains no secret values.
- JSON contracts: `POST /tickets` (header `Idempotency-Key`, body `{title, body, metadata?}`), `GET /tickets/{id}`, `GET /tickets?limit&offset`, `GET /health/live`, `GET /health/ready`. Structured 422 envelope `{ "error": { "code": str, "message": str, "field": str | null } }` for validation failures (not an ad-hoc string).
- Tests run 100% offline with FastAPI `TestClient` (or httpx `ASGITransport`) against real PostgreSQL 16 (`pgvector/pgvector:pg16`). Readiness-failure is simulated by pointing `DATABASE_URL` at an unusable host, not by mocking the SQL driver. Scenario names map 1:1 to pytest cases. Zero comments and zero docstrings in code.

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

**Scenario: GET /tickets/{id} returns the ticket and job status**
- Given a submitted ticket `T` whose job is `pending`
- When `GET /tickets/{T}` is sent
- Then the status is `200`
- And the body includes the ticket fields, `job.status="pending"`, and `triage_result` is `null`

**Scenario: GET /tickets/{id} includes a triage_result key that is null until a result exists**
- Given a ticket whose job is `pending`, `in_progress`, or `completed` with no stored triage result
- When `GET /tickets/{id}` is sent
- Then the JSON always includes `triage_result`
- And `triage_result` is `null` (M7 persists the object that fills this key)

**Scenario: GET /tickets/{id} for an unknown UUID returns 404**
- Given no ticket with id `00000000-0000-0000-0000-000000000001`
- When `GET /tickets/00000000-0000-0000-0000-000000000001` is sent
- Then the status is `404`
- And the structured error envelope has `error.code="not_found"`

**Scenario: GET /tickets/{id} with a malformed UUID returns 422**
- Given a running app
- When `GET /tickets/not-a-uuid` is sent
- Then the status is `422`
- And the structured error envelope is present (`error.code` set, `field` identifying the path parameter)

**Scenario: GET /tickets lists recent tickets with limit/offset pagination**
- Given 5 submitted tickets with distinct `created_at` (or insert order)
- When `GET /tickets?limit=2&offset=0` then `GET /tickets?limit=2&offset=2` then `GET /tickets?limit=2&offset=4` are sent
- Then each page has at most 2 items
- And the three pages together cover all 5 tickets without duplicates
- And items are ordered by `created_at` descending, then `id` descending
- And a page includes `ticket.id`, `title`, `job.status` for each item

**Scenario: Pagination defaults and bounds**
- Given 25 tickets
- When `GET /tickets` is sent with no query string
- Then at most 20 tickets are returned (default `limit=20`)
- And `GET /tickets?limit=1000` is rejected with `422` (`limit` max `100`)
- And `GET /tickets?limit=0`, `limit=-1`, or `offset=-1` returns `422`
- And `GET /tickets?offset=25` returns `[]` with status `200`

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

## Feature: Health & Validation Error Contracts

**Scenario: GET /health/live returns 200 without touching Postgres**
- Given the app process is running even if `DATABASE_URL` is unusable
- When `GET /health/live` is sent
- Then the status is `200`
- And the body is JSON including `{"status": "live"}`

**Scenario: GET /health/ready returns 200 when Postgres is reachable**
- Given a reachable migrated PostgreSQL 16
- When `GET /health/ready` is sent
- Then the status is `200`
- And the body is JSON including `{"status": "ready"}`
- And the handler executed a real connectivity check (`SELECT 1` or equivalent) against Postgres

**Scenario: GET /health/ready returns 503 when Postgres is unreachable**
- Given `DATABASE_URL` points at a closed port / non-listening host
- When `GET /health/ready` is sent
- Then the status is `503`
- And the structured error envelope has `error.code="not_ready"`
- And `GET /health/live` on the same app still returns `200`

**Scenario: Missing title returns structured 422**
- Given a client
- When `POST /tickets` is sent with `Idempotency-Key` and JSON `{"body": "x"}` (no `title`)
- Then the status is `422`
- And the envelope is `error.code="validation_error"`, `error.field="title"`

**Scenario: Blank title returns structured 422**
- Given a client
- When `POST /tickets` is sent with `Idempotency-Key` and JSON `{"title": "   ", "body": "x"}`
- Then the status is `422`
- And the envelope is `error.code="validation_error"`, `error.field="title"`
- And no ticket row is inserted

**Scenario: Missing Idempotency-Key returns structured 422**
- Given a client
- When `POST /tickets` is sent with JSON `{"title": "T", "body": "x"}` and no `Idempotency-Key` header
- Then the status is `422`
- And the envelope is `error.code="validation_error"`, `error.field="Idempotency-Key"`
- And no ticket row is inserted

**Scenario: Blank Idempotency-Key returns structured 422**
- Given a client
- When `POST /tickets` is sent with `Idempotency-Key: "  "` and a valid title
- Then the status is `422`
- And the envelope is `error.code="validation_error"`, `error.field="Idempotency-Key"`
- And no ticket row is inserted

**Scenario: Empty JSON body returns structured 422**
- Given a client
- When `POST /tickets` is sent with `Idempotency-Key` and body `{}`
- Then the status is `422`
- And `error.field="title"`
