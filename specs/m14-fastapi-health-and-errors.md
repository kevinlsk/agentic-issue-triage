## Technical Constraints
- Depends on: M9. Owns: `src/issue_triage/api/health.py`, `src/issue_triage/api/errors.py`, `tests/test_health_api.py`, `tests/fixtures_m14.py`. Edits: `src/issue_triage/api/app.py` (mount health router and 422 handler). Parallel with M8 and M13 (disjoint from M13 `web/`; M11 instruments `app.py` later in Wave 6).
- Parallel-wave isolation: this milestone does not edit `tests/conftest.py`. Tests use `tests/fixtures_m14.py` or fixtures local to `tests/test_health_api.py`. Additions to `pyproject.toml` / `.env.example` are append-only single lines; if another same-wave PR also appends, land in ascending milestone number.
- JSON contract: `GET /health/live`, `GET /health/ready`. Structured 422 envelope `{ "error": { "code": str, "message": str, "field": str | null } }` for validation failures (not an ad-hoc string). M9 already asserts `422` **status codes** for malformed UUID / pagination bounds; this milestone owns the envelope body and the missing-title / missing-header cases.
- Tests run 100% offline with FastAPI `TestClient` against real PostgreSQL 16. Readiness-failure is simulated by pointing `DATABASE_URL` at an unusable host, not by mocking the SQL driver. Scenario names map 1:1 to pytest cases. Zero comments and zero docstrings in code.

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

**Scenario: Malformed ticket UUID and out-of-range pagination use the same 422 envelope**
- Given a running app
- When `GET /tickets/not-a-uuid` or `GET /tickets?limit=1000` is sent
- Then the status is `422`
- And the envelope is `{ "error": { "code": "validation_error", "message": str, "field": str } }` with `field` identifying the path or query parameter
