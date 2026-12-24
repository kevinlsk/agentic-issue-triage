# Roadmap

Eighteen milestones, each with exactly one feature, one behaviour spec, and one pull request. Edges in the table are a dependency DAG: a milestone may start once every `Depends on` predecessor is merged. Independent milestones with disjoint owned paths may run in the same wave.

| Milestone | Status | Spec | Feature | Depends on |
| --- | --- | --- | --- | --- |
| [M1 — Project Scaffold & Postgres Schema](#m1--project-scaffold--postgres-schema) | Complete ([PR #2](https://github.com/kevinlsk/agentic-issue-triage/pull/2)) | [`specs/m1-scaffold-and-schema.md`](specs/m1-scaffold-and-schema.md) | Schema & Migrations | — |
| [M2 — Corpus Preparation & GitHub Source](#m2--corpus-preparation--github-source) | Complete ([PR #3](https://github.com/kevinlsk/agentic-issue-triage/pull/3)) | [`specs/m2-corpus-preparation-and-github-source.md`](specs/m2-corpus-preparation-and-github-source.md) | Label Taxonomy & Markdown Chunking; GitHub Corpus Fetcher | M1 |
| [M3 — Embedding Providers](#m3--embedding-providers) | Planned | [`specs/m3-embedding-providers.md`](specs/m3-embedding-providers.md) | Embedding Providers | M1 |
| [M4 — Ticket Queue (`SKIP LOCKED`)](#m4--ticket-queue-skip-locked) | Planned | [`specs/m4-ticket-queue.md`](specs/m4-ticket-queue.md) | `SELECT ... FOR UPDATE SKIP LOCKED` Ticket Queue | M1 |
| [M5 — Idempotent Corpus Upsert](#m5--idempotent-corpus-upsert) | Planned | [`specs/m5-idempotent-corpus-upsert.md`](specs/m5-idempotent-corpus-upsert.md) | Idempotent Persistence | M2, M3 |
| [M6 — Hybrid Search](#m6--hybrid-search) | Planned | [`specs/m6-hybrid-search.md`](specs/m6-hybrid-search.md) | `pgvector` HNSW + `tsvector` RRF Search & `JSONB` Filtering | M3, M5 |
| [M7 — Structured Tool-Calling Bedrock Triage Worker](#m7--structured-tool-calling-bedrock-triage-worker) | Planned | [`specs/m7-bedrock-triage-worker.md`](specs/m7-bedrock-triage-worker.md) | Structured Tool-Calling Triage Worker | M4, M6 |
| [M8 — Input/Output Guardrails & Escalation](#m8--inputoutput-guardrails--escalation) | Planned | [`specs/m8-triage-guardrails-and-escalation.md`](specs/m8-triage-guardrails-and-escalation.md) | Input/Output Guardrails & Escalation | M7 |
| [M9 — FastAPI Ticket Submission & Lookup API](#m9--fastapi-ticket-submission--lookup-api) | Planned | [`specs/m9-fastapi-ticket-api.md`](specs/m9-fastapi-ticket-api.md) | Ticket Submission & Lookup API | M4 |
| [M10 — Golden Eval Dataset & Scorers](#m10--golden-eval-dataset--scorers) | Planned | [`specs/m10-golden-eval-dataset-and-scorers.md`](specs/m10-golden-eval-dataset-and-scorers.md) | Golden Dataset & Scorers | M7, M8 |
| [M11 — OpenTelemetry Distributed Traces & Metrics](#m11--opentelemetry-distributed-traces--metrics) | Planned | [`specs/m11-opentelemetry-observability.md`](specs/m11-opentelemetry-observability.md) | Distributed Traces & Metrics | M7, M9 |
| [M12 — Modular AWS Terraform Stack](#m12--modular-aws-terraform-stack) | Planned | [`specs/m12-modular-aws-terraform-stack.md`](specs/m12-modular-aws-terraform-stack.md) | Modular AWS Stack | M1 |
| [M13 — Next.js Ticket Submission & Live Trace View](#m13--nextjs-ticket-submission--live-trace-view) | Planned | [`specs/m13-nextjs-ticket-and-trace-ui.md`](specs/m13-nextjs-ticket-and-trace-ui.md) | Ticket Submission & Live Trace/Citation View | M9, M11 |
| [M14 — FastAPI Health & Validation Error Contracts](#m14--fastapi-health--validation-error-contracts) | Planned | [`specs/m14-fastapi-health-and-errors.md`](specs/m14-fastapi-health-and-errors.md) | Health & Validation Error Contracts | M9 |
| [M15 — Reproducible Query Benchmarks](#m15--reproducible-query-benchmarks) | Planned | [`specs/m15-query-benchmarks.md`](specs/m15-query-benchmarks.md) | Reproducible `EXPLAIN (ANALYZE, BUFFERS)` Benchmarks | M4, M6 |
| [M16 — Terraform Tests, Policy Checks & Spin-Up/Tear-Down](#m16--terraform-tests-policy-checks--spin-uptear-down) | Planned | [`specs/m16-terraform-tests-and-lifecycle.md`](specs/m16-terraform-tests-and-lifecycle.md) | `terraform test` / Policy Checks & Spin-Up/Tear-Down Workflow | M12 |
| [M17 — GitHub Actions Eval Regression Gate](#m17--github-actions-eval-regression-gate) | Planned | [`specs/m17-eval-ci-regression-gate.md`](specs/m17-eval-ci-regression-gate.md) | GitHub Actions Regression Gate | M10 |
| [M18 — Next.js Eval Metrics View](#m18--nextjs-eval-metrics-view) | Planned | [`specs/m18-nextjs-eval-metrics-ui.md`](specs/m18-nextjs-eval-metrics-ui.md) | Eval Metrics View | M10, M13 |

## Parallel Execution Waves

Same-wave milestones have no DAG edge between them and disjoint owned paths (declared in each spec's Technical Constraints). Prioritised by fan-out from M1 (embeddings, queue, Terraform), then the critical path M3→M5→M6→M7→M8→M10→M17, with remaining work scheduled by technical risk (queue concurrency, Bedrock tool loop, eval gate).

- **Wave 0:** M1, M2 (complete).
- **Wave 1:** M3, M4, M12.
- **Wave 2:** M5 (after M3), M9 (after M4).
- **Wave 3:** M6 (after M3+M5).
- **Wave 4:** M7, M15 (after M4+M6).
- **Wave 5:** M8 (after M7), M11 (after M7+M9), M14 (after M9).
- **Wave 6:** M10 (after M7+M8), M13 (after M9+M11), M16 (after M12).
- **Wave 7:** M17 (after M10), M18 (after M10+M13).

## M1 — Project Scaffold & Postgres Schema

*Complete ([PR #2](https://github.com/kevinlsk/agentic-issue-triage/pull/2)). Spec: [`specs/m1-scaffold-and-schema.md`](specs/m1-scaffold-and-schema.md).*

1. **Schema & Migrations** — Alembic-managed PostgreSQL 16 schema for `documents`, `historical_issues`, `tickets`, and `triage_jobs` (`vector(1024)`, generated `tsvector`, HNSW cosine + GIN indexes, unique keys, check constraints, `ON DELETE CASCADE`).

## M2 — Corpus Preparation & GitHub Source

*Complete ([PR #3](https://github.com/kevinlsk/agentic-issue-triage/pull/3)). Spec: [`specs/m2-corpus-preparation-and-github-source.md`](specs/m2-corpus-preparation-and-github-source.md).*

1. **Label Taxonomy & Markdown Chunking** — Map GitHub labels onto the eight-class triage taxonomy; split Markdown into ordered chunks.
2. **GitHub Corpus Fetcher** — Pull closed issues and `docs/` Markdown from `pydantic/pydantic`, with pagination, pull-request filtering, `null` bodies, and `429`/`403` rate-limit retries.

## M3 — Embedding Providers

*Planned. Spec: [`specs/m3-embedding-providers.md`](specs/m3-embedding-providers.md). Depends on: M1. Owns: `src/issue_triage/embeddings.py`, `tests/test_embeddings.py`.*

1. **Embedding Providers** — AWS Bedrock Titan v2 adapter plus an offline deterministic provider for tests.

## M4 — Ticket Queue (`SKIP LOCKED`)

*Planned. Spec: [`specs/m4-ticket-queue.md`](specs/m4-ticket-queue.md). Depends on: M1. Owns: `src/issue_triage/queue.py`, `tests/test_queue.py`.*

1. **`SELECT ... FOR UPDATE SKIP LOCKED` Ticket Queue** — Idempotent ticket submit, concurrent claim, retries, and dead-lettering.

## M5 — Idempotent Corpus Upsert

*Planned. Spec: [`specs/m5-idempotent-corpus-upsert.md`](specs/m5-idempotent-corpus-upsert.md). Depends on: M2, M3. Owns: `src/issue_triage/ingest.py`, `tests/test_ingest.py`.*

1. **Idempotent Persistence** — Upsert issues and document chunks without duplicating rows; drop leftover chunks when a source document shrinks.

## M6 — Hybrid Search

*Planned. Spec: [`specs/m6-hybrid-search.md`](specs/m6-hybrid-search.md). Depends on: M3, M5. Owns: `src/issue_triage/search.py`, `tests/test_search.py`.*

1. **`pgvector` HNSW + `tsvector` RRF Search & `JSONB` Filtering** — Fuse cosine nearest-neighbour and full-text candidate lists with Reciprocal Rank Fusion; optional `JSONB` metadata filters.

## M7 — Structured Tool-Calling Bedrock Triage Worker

*Planned. Spec: [`specs/m7-bedrock-triage-worker.md`](specs/m7-bedrock-triage-worker.md). Depends on: M4, M6. Owns: `src/issue_triage/worker.py`, `src/issue_triage/triage.py`, `src/issue_triage/llm.py`, `alembic/versions/` (triage_results migration), `tests/test_worker.py`.*

1. **Structured Tool-Calling Triage Worker** — AWS Bedrock Converse API worker that classifies tickets with tools (search, queue).

## M8 — Input/Output Guardrails & Escalation

*Planned. Spec: [`specs/m8-triage-guardrails-and-escalation.md`](specs/m8-triage-guardrails-and-escalation.md). Depends on: M7. Owns: `src/issue_triage/guardrails.py`, `tests/test_guardrails.py`.*

1. **Input/Output Guardrails & Escalation** — Reject or escalate unsafe or untrusted model output instead of writing it as a triage result.

## M9 — FastAPI Ticket Submission & Lookup API

*Planned. Spec: [`specs/m9-fastapi-ticket-api.md`](specs/m9-fastapi-ticket-api.md). Depends on: M4. Owns: `src/issue_triage/api/app.py`, `src/issue_triage/api/tickets.py`, `tests/test_tickets_api.py`.*

1. **Ticket Submission & Lookup API** — `POST /tickets` and `GET /tickets/{id}`.

## M10 — Golden Eval Dataset & Scorers

*Planned. Spec: [`specs/m10-golden-eval-dataset-and-scorers.md`](specs/m10-golden-eval-dataset-and-scorers.md). Depends on: M7, M8. Owns: `evals/`, `src/issue_triage/eval.py`, `tests/test_eval.py`.*

1. **Golden Dataset & Scorers** — Fixed 30–50 case fixtures and scoring functions for triage quality.

## M11 — OpenTelemetry Distributed Traces & Metrics

*Planned. Spec: [`specs/m11-opentelemetry-observability.md`](specs/m11-opentelemetry-observability.md). Depends on: M7, M9. Owns: `src/issue_triage/telemetry.py`, `tests/test_telemetry.py`, Compose `observability` profile.*

1. **Distributed Traces & Metrics** — Spans and metrics across FastAPI, Postgres, and LLM/tool calls.

## M12 — Modular AWS Terraform Stack

*Planned. Spec: [`specs/m12-modular-aws-terraform-stack.md`](specs/m12-modular-aws-terraform-stack.md). Depends on: M1. Owns: `infra/modules/`, `infra/*.tf` (not `infra/tests/`).*

1. **Modular AWS Stack** — VPC, RDS, SQS, ECS/Lambda, and Bedrock IAM, composed as separate modules.

## M13 — Next.js Ticket Submission & Live Trace View

*Planned. Spec: [`specs/m13-nextjs-ticket-and-trace-ui.md`](specs/m13-nextjs-ticket-and-trace-ui.md). Depends on: M9, M11. Owns: `web/app/` (ticket routes), `web/e2e/tickets.spec.ts`.*

1. **Ticket Submission & Live Trace/Citation View** — Submit a ticket and watch traces plus retrieved citations.

## M14 — FastAPI Health & Validation Error Contracts

*Planned. Spec: [`specs/m14-fastapi-health-and-errors.md`](specs/m14-fastapi-health-and-errors.md). Depends on: M9. Owns: `src/issue_triage/api/health.py`, `src/issue_triage/api/errors.py`, `tests/test_health_api.py`.*

1. **Health & Validation Error Contracts** — Liveness/readiness plus stable validation error payloads.

## M15 — Reproducible Query Benchmarks

*Planned. Spec: [`specs/m15-query-benchmarks.md`](specs/m15-query-benchmarks.md). Depends on: M4, M6. Owns: `src/issue_triage/benchmark.py`, `benchmarks/`, `tests/test_benchmark.py`.*

1. **Reproducible `EXPLAIN (ANALYZE, BUFFERS)` Benchmarks** — Seeded hybrid-search and claim-query plans written to a checked-in report.

## M16 — Terraform Tests, Policy Checks & Spin-Up/Tear-Down

*Planned. Spec: [`specs/m16-terraform-tests-and-lifecycle.md`](specs/m16-terraform-tests-and-lifecycle.md). Depends on: M12. Owns: `infra/tests/`, `scripts/tf-up.sh`, `scripts/tf-down.sh`, `infra/README.md`, `.github/workflows/terraform.yml`.*

1. **`terraform test` / Policy Checks & Spin-Up/Tear-Down Workflow** — Automated plan tests, policy gates, and an on-demand apply/destroy path.

## M17 — GitHub Actions Eval Regression Gate

*Planned. Spec: [`specs/m17-eval-ci-regression-gate.md`](specs/m17-eval-ci-regression-gate.md). Depends on: M10. Owns: `.github/workflows/ci.yml`, `evals/thresholds.json`.*

1. **GitHub Actions Regression Gate** — CI that fails the PR when golden eval scores regress.

## M18 — Next.js Eval Metrics View

*Planned. Spec: [`specs/m18-nextjs-eval-metrics-ui.md`](specs/m18-nextjs-eval-metrics-ui.md). Depends on: M10, M13. Owns: `web/app/evals/`, `web/e2e/evals.spec.ts`.*

1. **Eval Metrics View** — Render golden-eval scores (functional Playwright suite and visual sign-off).
