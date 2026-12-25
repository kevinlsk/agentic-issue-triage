## Technical Constraints
- Depends on: M8, M14. Owns: `src/issue_triage/telemetry.py`, `tests/test_telemetry.py`, `tests/fixtures_m11.py`, the Compose `observability` profile (OTLP collector + Jaeger services). Edits: `src/issue_triage/worker.py` (span wrappers around the M8-hooked loop), `src/issue_triage/search.py` (`hybrid_search` spans), `src/issue_triage/api/app.py` (FastAPI instrumentation after M14 mounts health/errors). May append `OTEL_EXPORTER_OTLP_ENDPOINT` and `OTEL_SERVICE_NAME` to `.env.example` (no secret values) and OpenTelemetry Python extras.
- Parallel-wave isolation: this milestone does not edit `tests/conftest.py`. Tests use `tests/fixtures_m11.py` or fixtures local to `tests/test_telemetry.py`. Additions to `pyproject.toml` / `.env.example` are append-only single lines; if another same-wave PR also appends, land in ascending milestone number. Wave 6 is after M8 and M14 so these predecessor-file edits are sequential, not concurrent.
- Python 3.12 package `issue-triage` instruments FastAPI (M9/M14), psycopg/SQLAlchemy queries, `claim_jobs` / worker process (M7/M8), `hybrid_search` (M6), and each `TriageLLMProvider` / tool call with OpenTelemetry traces and metrics. Tests install an in-memory `SpanExporter` and `MetricReader` (zero external collector, zero Jaeger, zero OTLP network). Production export is OTLP.
- Cost on LLM spans uses the same M7 `pricing.py` table as stored `usage.estimated_cost_usd`. M13 does **not** read these spans; it reads `triage_results.trace` / `usage` stored by M7.
- Docker Compose adds an `observability` profile running a local OTLP collector and Jaeger so a developer can attach without changing application code. Tests never require that profile.
- Span names/attributes below are the verifier contract. Scenario names map 1:1 to pytest cases against real PostgreSQL 16 plus the in-memory exporter. Zero comments and zero docstrings in code.

## Feature: Distributed Traces & Metrics

**Scenario: A FastAPI ticket POST emits a server span that parents the submit query spans**
- Given an in-memory `SpanExporter` and `TestClient`
- When `POST /tickets` succeeds
- Then the exporter contains a server span for `POST /tickets` (`http.method=POST`, `http.route=/tickets`, `http.status_code=202`)
- And at least one child span records the tickets/jobs insert (`db.system=postgresql`)
- And `trace_id` is shared and the DB span's `parent_id` equals the server span's span id

**Scenario: Ticket GET and list requests emit their own traces**
- Given a submitted ticket
- When `GET /tickets/{id}` and `GET /tickets` are sent
- Then each request has a distinct server span with the matching route and `http.status_code=200`
- And each has a descendant PostgreSQL query span

**Scenario: Queue claim and process spans nest under a triage worker parent**
- Given a pending job and a scripted triage model that completes the job
- When the triage worker processes one job
- Then a parent span `triage.worker.process` exists with attribute `job.id` and `ticket.id`
- And it has children covering `triage.queue.claim`, `triage.search` (for each tool-backed search), `triage.llm.converse`, and `triage.queue.complete`
- And all share the triage worker parent `trace_id`

**Scenario: Hybrid search spans record table and hit count**
- Given a corpus and an in-memory exporter
- When `hybrid_search` runs on `historical_issues` and on `documents`
- Then a `triage.search` span exists per call with `db.table` equal to that table name
- And attribute `retrieval.hit_count` equals `len(hits)`

**Scenario: Each triage model and tool call is a distinct child span**
- Given a triage model that calls `search_docs` then `search_similar_issues` then returns JSON
- When the triage worker processes the job
- Then there is one `triage.llm.converse` span per triage model round-trip
- And there is a `triage.tool.search_docs` span and a `triage.tool.search_similar_issues` span
- And those tool spans are descendants of `triage.worker.process`

**Scenario: Triage model spans record model id, tokens, estimated cost, and retrieval hit count**
- Given a triage model reporting a `model_id` matching a pricing row, `input_tokens=100`, `output_tokens=40`, and two retrieval hits in the loop
- When the job completes
- Then the leaf or rolled-up triage model span attributes include `llm.model`, `llm.input_tokens=100`, `llm.output_tokens=40`, `llm.estimated_cost_usd` (same `pricing.py` product as M7 stored usage, within `1e-9`), and `retrieval.hit_count=2`

**Scenario: Error spans record exception status and attributes**
- Given a triage model that raises `TimeoutError` (or a named transient triage model error)
- When the triage worker processes the claimed job
- Then the `triage.llm.converse` span (or `triage.worker.process`) has status `ERROR`
- And exception attributes include the exception type name
- And `job.id` is still present on the triage worker span
- And a metric counter for failed jobs / triage model errors is incremented

**Scenario: HTTP 422 and 404 are recorded on the server span without ERROR status for client mistakes**
- Given in-memory export
- When `GET /tickets/not-a-uuid` returns `422` and `GET /tickets/{unknown}` returns `404`
- Then those server spans record the matching `http.status_code`
- And span status is unset/OK (not `ERROR`) for 4xx
- And a 5xx path (forced application error) does set span status `ERROR`

**Scenario: Tests isolate exporters across cases**
- Given two tests that each POST a ticket
- When the second test inspects the in-memory exporter
- Then it does not see spans from the first test (fixture resets the triage model and exporter)

**Scenario: Metrics reader records request latency, claims, tokens, and search hits**
- Given an in-memory `MetricReader`
- When a ticket is submitted, claimed, searched, and completed through the triage model
- Then a histogram/counter exists for HTTP request duration, a counter for `jobs.claimed`, a counter for `llm.tokens`, and a histogram for `retrieval.hit_count`
- And values are strictly greater than zero for the exercised path

**Scenario: Docker Compose observability profile starts a local OTLP collector and Jaeger**
- Given the repository Compose files
- When the `observability` profile is inspected (compose config, not a live pull in CI unless opted in)
- Then it defines an OTLP collector service and a Jaeger service under profile `observability`
- And the default `docker compose up` (no profiles) does not require those images to be healthy for Postgres-only tests

**Scenario: Uninstrumented unit helpers still work when the SDK is a no-op**
- Given `OTEL_SDK_DISABLED=true` (or a no-op telemetry SDK)
- When `POST /tickets` and `hybrid_search` run
- Then behaviour matches the untraced contracts (202, search hits)
- And no exception is raised from missing exporters
