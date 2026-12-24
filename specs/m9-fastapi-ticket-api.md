## Technical Constraints
- Depends on: M4. Owns: `src/issue_triage/api/app.py`, `src/issue_triage/api/tickets.py`, `src/issue_triage/api/__init__.py`, `tests/test_tickets_api.py`. Parallel with M5. Adds FastAPI/uvicorn to package extras; do not add health routes (M14) or telemetry (M11).
- Python 3.12 FastAPI app (uvicorn-runnable) uses M4 `submit_ticket` / job lookup against real PostgreSQL 16. JSON contracts: `POST /tickets` (header `Idempotency-Key`, body `{title, body, metadata?}`), `GET /tickets/{id}`, `GET /tickets?limit&offset`.
- `triage_result` is always present on GET-by-id and is `null` until M7 persists a row. Structured error envelopes for 409 and 404 use `{ "error": { "code": str, "message": str, "field": str | null } }`; missing-title / missing-header 422 envelopes are M14.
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
