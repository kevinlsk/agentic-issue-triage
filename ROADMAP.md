# Roadmap

Domain vocabulary for these milestones and their behaviour specs is defined in [`GLOSSARY.md`](GLOSSARY.md).

Eighteen milestones, each with exactly one feature, one behaviour spec, and one pull request. Edges in the table are a dependency DAG: a milestone may start once every `Depends on` predecessor is merged. Independent milestones with disjoint owned paths may run in the same wave.

| Milestone | Status | Spec | Feature | Depends on |
| --- | --- | --- | --- | --- |
| [M1 — Project Scaffold & Postgres Schema](#m1--project-scaffold--postgres-schema) | Complete ([PR #2](https://github.com/kevinlsk/agentic-issue-triage/pull/2)) | [`specs/m1-scaffold-and-schema.md`](specs/m1-scaffold-and-schema.md) | Schema & Migrations | — |
| [M2 — Corpus Preparation & GitHub Source](#m2--corpus-preparation--github-source) | Complete ([PR #3](https://github.com/kevinlsk/agentic-issue-triage/pull/3)) | [`specs/m2-corpus-preparation-and-github-source.md`](specs/m2-corpus-preparation-and-github-source.md) | Label Taxonomy & Markdown Chunking; GitHub Corpus Fetcher | M1 |
| [M3 — Embedding Providers](#m3--embedding-providers) | Complete ([PR #5](https://github.com/kevinlsk/agentic-issue-triage/pull/5)) | [`specs/m3-embedding-providers.md`](specs/m3-embedding-providers.md) | Embedding Providers | M1 |
| [M4 — Ticket Queue (`SKIP LOCKED`)](#m4--ticket-queue-skip-locked) | Complete ([PR #6](https://github.com/kevinlsk/agentic-issue-triage/pull/6)) | [`specs/m4-ticket-queue.md`](specs/m4-ticket-queue.md) | `SELECT ... FOR UPDATE SKIP LOCKED` Ticket Queue | M1 |
| [M5 — Idempotent Corpus Upsert](#m5--idempotent-corpus-upsert) | Complete ([PR #9](https://github.com/kevinlsk/agentic-issue-triage/pull/9)) | [`specs/m5-idempotent-corpus-upsert.md`](specs/m5-idempotent-corpus-upsert.md) | Idempotent Persistence | M2, M3 |
| [M6 — Hybrid Search](#m6--hybrid-search) | Complete ([PR #12](https://github.com/kevinlsk/agentic-issue-triage/pull/12)) | [`specs/m6-hybrid-search.md`](specs/m6-hybrid-search.md) | `pgvector` HNSW + `tsvector` RRF Search & `JSONB` Filtering | M3, M5 |
| [M7 — Structured Tool-Calling Bedrock Triage Worker](#m7--structured-tool-calling-bedrock-triage-worker) | Complete ([PR #14](https://github.com/kevinlsk/agentic-issue-triage/pull/14)) | [`specs/m7-bedrock-triage-worker.md`](specs/m7-bedrock-triage-worker.md) | Structured Tool-Calling Triage Worker | M4, M6, M9 |
| [M8 — Input/Output Guardrails & Escalation](#m8--inputoutput-guardrails--escalation) | Complete ([PR #17](https://github.com/kevinlsk/agentic-issue-triage/pull/17)) | [`specs/m8-triage-guardrails-and-escalation.md`](specs/m8-triage-guardrails-and-escalation.md) | Input/Output Guardrails & Escalation | M7 |
| [M9 — FastAPI Ticket Submission & Lookup API](#m9--fastapi-ticket-submission--lookup-api) | Complete ([PR #10](https://github.com/kevinlsk/agentic-issue-triage/pull/10)) | [`specs/m9-fastapi-ticket-api.md`](specs/m9-fastapi-ticket-api.md) | Ticket Submission & Lookup API | M4 |
| [M10 — Golden Eval Dataset & Scorers](#m10--golden-eval-dataset--scorers) | Complete ([PR #20](https://github.com/kevinlsk/agentic-issue-triage/pull/20)) | [`specs/m10-golden-eval-dataset-and-scorers.md`](specs/m10-golden-eval-dataset-and-scorers.md) | Golden Dataset & Scorers | M7, M8 |
| [M11 — OpenTelemetry Distributed Traces & Metrics](#m11--opentelemetry-distributed-traces--metrics) | Complete ([PR #19](https://github.com/kevinlsk/agentic-issue-triage/pull/19)) | [`specs/m11-opentelemetry-observability.md`](specs/m11-opentelemetry-observability.md) | Distributed Traces & Metrics | M8, M14 |
| [M12 — Modular AWS Terraform Stack](#m12--modular-aws-terraform-stack) | Complete ([PR #7](https://github.com/kevinlsk/agentic-issue-triage/pull/7)) | [`specs/m12-modular-aws-terraform-stack.md`](specs/m12-modular-aws-terraform-stack.md) | Modular AWS Stack | M1 |
| [M13 — Next.js Ticket Submission & Live Trace View](#m13--nextjs-ticket-submission--live-trace-view) | Complete ([PR #18](https://github.com/kevinlsk/agentic-issue-triage/pull/18)) | [`specs/m13-nextjs-ticket-and-trace-ui.md`](specs/m13-nextjs-ticket-and-trace-ui.md) | Ticket Submission & Live Trace/Citation View | M7, M9 |
| [M14 — FastAPI Health & Validation Error Contracts](#m14--fastapi-health--validation-error-contracts) | Complete ([PR #11](https://github.com/kevinlsk/agentic-issue-triage/pull/11)) | [`specs/m14-fastapi-health-and-errors.md`](specs/m14-fastapi-health-and-errors.md) | Health & Validation Error Contracts | M9 |
| [M15 — Reproducible Query Benchmarks](#m15--reproducible-query-benchmarks) | Complete ([PR #15](https://github.com/kevinlsk/agentic-issue-triage/pull/15)) | [`specs/m15-query-benchmarks.md`](specs/m15-query-benchmarks.md) | Reproducible `EXPLAIN (ANALYZE, BUFFERS)` Benchmarks | M4, M6 |
| [M16 — Terraform Tests, Policy Checks & Spin-Up/Tear-Down](#m16--terraform-tests-policy-checks--spin-uptear-down) | Complete ([PR #13](https://github.com/kevinlsk/agentic-issue-triage/pull/13)) | [`specs/m16-terraform-tests-and-lifecycle.md`](specs/m16-terraform-tests-and-lifecycle.md) | `terraform test` / Policy Checks & Spin-Up/Tear-Down Workflow | M12 |
| [M17 — GitHub Actions Eval Regression Gate](#m17--github-actions-eval-regression-gate) | Complete ([PR #23](https://github.com/kevinlsk/agentic-issue-triage/pull/23)) | [`specs/m17-eval-ci-regression-gate.md`](specs/m17-eval-ci-regression-gate.md) | GitHub Actions Regression Gate | M10 |
| [M18 — Next.js Eval Metrics View](#m18--nextjs-eval-metrics-view) | Complete ([PR #24](https://github.com/kevinlsk/agentic-issue-triage/pull/24)) | [`specs/m18-nextjs-eval-metrics-ui.md`](specs/m18-nextjs-eval-metrics-ui.md) | Eval Metrics View | M10, M13, M17 |

## Dependency Timeline

Each bar is one milestone (`1d`). `after` lists match the `Depends on` column 1:1. All eighteen milestones are complete.

```mermaid
gantt
    title Milestone dependency DAG
    dateFormat YYYY-MM-DD
    axisFormat %b %d
    todayMarker off

    section Completed
    M1 Project Scaffold and Schema           :done, m1, 2026-01-01, 1d
    M2 Corpus Prep and GitHub Source         :done, m2, after m1, 1d
    M3 Embedding Providers                   :done, m3, after m1, 1d
    M4 Ticket Queue SKIP LOCKED              :done, m4, after m1, 1d
    M12 Modular AWS Stack                    :done, m12, after m1, 1d

    section Core Search and Triage
    M5 Idempotent Corpus Upsert              :done, m5, after m2 m3, 1d
    M6 Hybrid Search                         :done, m6, after m3 m5, 1d
    M7 Bedrock Triage Worker                 :done, m7, after m4 m6 m9, 1d
    M8 Guardrails and Escalation             :done, m8, after m7, 1d

    section API and Observability
    M9 FastAPI Ticket API                    :done, m9, after m4, 1d
    M14 Health and Validation Errors         :done, m14, after m9, 1d
    M11 OpenTelemetry Traces and Metrics     :done, m11, after m8 m14, 1d

    section Frontend UI
    M13 Ticket and Trace UI                  :done, m13, after m7 m9, 1d
    M18 Eval Metrics View                    :done, m18, after m10 m13 m17, 1d

    section Eval and Benchmarks
    M10 Golden Dataset and Scorers           :done, m10, after m7 m8, 1d
    M15 Query Benchmarks                     :done, m15, after m4 m6, 1d
    M17 Eval CI Regression Gate              :done, m17, after m10, 1d

    section AWS Terraform
    M16 Terraform Tests and Lifecycle        :done, m16, after m12, 1d
```

## Parallel Execution Waves

Same-wave milestones have no DAG edge between them and **must not edit the same source file**. Prioritised by fan-out from M1 (embeddings, queue, Terraform), then the critical path M3→M5→M6→M7→M8→M10→M17, with remaining work scheduled by technical risk (queue concurrency, Bedrock tool loop, eval gate).

### Parallel-wave isolation

- Do not edit `tests/conftest.py` from a parallel-wave PR. Each milestone adds `tests/fixtures_mN.py` or fixtures local to its own test module.
- `pyproject.toml` and `.env.example` changes are append-only single-key / single-line additions. Never reformat unrelated keys. If two same-wave PRs both append, land in **ascending milestone number** (`M3` before `M4`).
- Owned paths and any allowed edits to a predecessor file (`worker.py`, `api/app.py`, `api/tickets.py`) are listed in that spec's Technical Constraints. Sequential waves may edit a predecessor file; same-wave PRs may not.

- **Wave 0:** M1, M2 (complete).
- **Wave 1:** M3, M4, M12 (complete).
- **Wave 2:** M5 (after M3), M9 (after M4) (complete).
- **Wave 3:** M6 (after M3+M5) (complete).
- **Wave 4:** M7 (after M4+M6+M9), M15 (after M4+M6) (complete).
- **Wave 5:** M8 (after M7), M13 (after M7+M9), M14 (after M9) (complete).
- **Wave 6:** M10 (after M7+M8), M11 (after M8+M14), M16 (after M12) (complete).
- **Wave 7:** M17 (after M10) (complete).
- **Wave 8:** M18 (after M10+M13+M17) (complete).

## M1 — Project Scaffold & Postgres Schema

*Complete ([PR #2](https://github.com/kevinlsk/agentic-issue-triage/pull/2)). Spec: [`specs/m1-scaffold-and-schema.md`](specs/m1-scaffold-and-schema.md).*

1. **Schema & Migrations** — Alembic-managed PostgreSQL 16 schema for `documents`, `historical_issues`, `tickets`, and `triage_jobs` (`vector(1024)`, generated `tsvector`, HNSW cosine + GIN indexes, unique keys, check constraints, `ON DELETE CASCADE`).

## M2 — Corpus Preparation & GitHub Source

*Complete ([PR #3](https://github.com/kevinlsk/agentic-issue-triage/pull/3)). Spec: [`specs/m2-corpus-preparation-and-github-source.md`](specs/m2-corpus-preparation-and-github-source.md).*

1. **Label Taxonomy & Markdown Chunking** — Map GitHub labels onto the eight-class triage taxonomy; split Markdown into ordered chunks.
2. **GitHub Corpus Fetcher** — Pull closed issues and `docs/` Markdown from `pydantic/pydantic`, with pagination, pull-request filtering, `null` bodies, and `429`/`403` rate-limit retries.

## M3 — Embedding Providers

*Complete ([PR #5](https://github.com/kevinlsk/agentic-issue-triage/pull/5)). Spec: [`specs/m3-embedding-providers.md`](specs/m3-embedding-providers.md). Depends on: M1. Owns: `src/issue_triage/embeddings.py`, `tests/test_embeddings.py`, `tests/fixtures_m3.py`.*

1. **Embedding Providers** — AWS Bedrock Titan v2 adapter plus an offline deterministic provider for tests.

## M4 — Ticket Queue (`SKIP LOCKED`)

*Complete ([PR #6](https://github.com/kevinlsk/agentic-issue-triage/pull/6)). Spec: [`specs/m4-ticket-queue.md`](specs/m4-ticket-queue.md). Depends on: M1. Owns: `src/issue_triage/queue.py`, `tests/test_queue.py`, `tests/fixtures_m4.py`.*

1. **`SELECT ... FOR UPDATE SKIP LOCKED` Ticket Queue** — Idempotent ticket submit, concurrent claim, retries, dead-lettering, and stale `in_progress` lease reclaim.

## M5 — Idempotent Corpus Upsert

*Complete ([PR #9](https://github.com/kevinlsk/agentic-issue-triage/pull/9)). Spec: [`specs/m5-idempotent-corpus-upsert.md`](specs/m5-idempotent-corpus-upsert.md). Depends on: M2, M3. Owns: `src/issue_triage/ingest.py`, `tests/test_ingest.py`, `tests/fixtures_m5.py`.*

1. **Idempotent Persistence** — Upsert issues and document chunks without duplicating rows; drop leftover chunks when a source document shrinks.

## M6 — Hybrid Search

*Complete ([PR #12](https://github.com/kevinlsk/agentic-issue-triage/pull/12)). Spec: [`specs/m6-hybrid-search.md`](specs/m6-hybrid-search.md). Depends on: M3, M5. Owns: `src/issue_triage/search.py`, `tests/test_search.py`, `tests/fixtures_m6.py`. Direct M3 dependency: `hybrid_search` takes `query_embedding` from M3 `EmbeddingProvider`.*

1. **`pgvector` HNSW + `tsvector` RRF Search & `JSONB` Filtering** — Fuse cosine nearest-neighbour and full-text candidate lists with Reciprocal Rank Fusion; optional `JSONB` metadata filters.

## M7 — Structured Tool-Calling Bedrock Triage Worker

*Complete ([PR #14](https://github.com/kevinlsk/agentic-issue-triage/pull/14)). Spec: [`specs/m7-bedrock-triage-worker.md`](specs/m7-bedrock-triage-worker.md). Depends on: M4, M6, M9. Owns: `src/issue_triage/worker.py`, `src/issue_triage/triage.py`, `src/issue_triage/llm.py`, `src/issue_triage/pricing.py`, Alembic `triage_results` revision, `tests/test_worker.py`, `tests/fixtures_m7.py`. Edits: `src/issue_triage/api/tickets.py` (join `triage_results` into `GET /tickets/{id}`). Remains Wave 4 (M9 is Wave 2).*

1. **Structured Tool-Calling Triage Worker** — AWS Bedrock Converse API worker that classifies tickets with tools (`search_docs`, `search_similar_issues`).

## M8 — Input/Output Guardrails & Escalation

*Complete ([PR #17](https://github.com/kevinlsk/agentic-issue-triage/pull/17)). Spec: [`specs/m8-triage-guardrails-and-escalation.md`](specs/m8-triage-guardrails-and-escalation.md). Depends on: M7. Owns: `src/issue_triage/guardrails.py`, `tests/test_guardrails.py`, `tests/fixtures_m8.py`. Edits: `src/issue_triage/worker.py`, `src/issue_triage/triage.py` (pre-LLM hook).*

1. **Input/Output Guardrails & Escalation** — Reject or escalate unsafe or untrusted model output instead of writing it as a triage result.

## M9 — FastAPI Ticket Submission & Lookup API

*Complete ([PR #10](https://github.com/kevinlsk/agentic-issue-triage/pull/10)). Spec: [`specs/m9-fastapi-ticket-api.md`](specs/m9-fastapi-ticket-api.md). Depends on: M4. Owns: `src/issue_triage/api/app.py`, `src/issue_triage/api/tickets.py`, `src/issue_triage/api/__init__.py`, `tests/test_tickets_api.py`, `tests/fixtures_m9.py`.*

1. **Ticket Submission & Lookup API** — `POST /tickets` and `GET /tickets/{id}`.

## M10 — Golden Eval Dataset & Scorers

*Complete ([PR #20](https://github.com/kevinlsk/agentic-issue-triage/pull/20)). Spec: [`specs/m10-golden-eval-dataset-and-scorers.md`](specs/m10-golden-eval-dataset-and-scorers.md). Depends on: M7, M8. Owns: `evals/` (golden dataset + fixtures, not `thresholds.json`), `src/issue_triage/eval.py`, `tests/test_eval.py`, `tests/fixtures_m10.py`.*

1. **Golden Dataset & Scorers** — Fixed 30–50 case fixtures and scoring functions for triage quality.

## M11 — OpenTelemetry Distributed Traces & Metrics

*Complete ([PR #19](https://github.com/kevinlsk/agentic-issue-triage/pull/19)). Spec: [`specs/m11-opentelemetry-observability.md`](specs/m11-opentelemetry-observability.md). Depends on: M8, M14. Owns: `src/issue_triage/telemetry.py`, `tests/test_telemetry.py`, `tests/fixtures_m11.py`, Compose `observability` profile. Edits: `src/issue_triage/worker.py`, `src/issue_triage/search.py`, `src/issue_triage/api/app.py` (instrumentation only, after M8/M14 hooks).*

1. **Distributed Traces & Metrics** — Spans and metrics across FastAPI, Postgres, and LLM/tool calls.

## M12 — Modular AWS Terraform Stack

*Complete ([PR #7](https://github.com/kevinlsk/agentic-issue-triage/pull/7)). Spec: [`specs/m12-modular-aws-terraform-stack.md`](specs/m12-modular-aws-terraform-stack.md). Depends on: M1. Owns: `infra/modules/{network,database,compute,observability}/`, `infra/*.tf` (not `infra/tests/`). No SQS, no S3.*

1. **Modular AWS Stack** — VPC, encrypted private RDS PostgreSQL 16, ECS Fargate API + worker, least-privilege Bedrock IAM, Secrets Manager, CloudWatch / OTLP. Job queue remains Postgres `SKIP LOCKED` (M4), not SQS.

## M13 — Next.js Ticket Submission & Live Trace View

*Complete ([PR #18](https://github.com/kevinlsk/agentic-issue-triage/pull/18)). Spec: [`specs/m13-nextjs-ticket-and-trace-ui.md`](specs/m13-nextjs-ticket-and-trace-ui.md). Depends on: M7, M9. Owns: `web/package.json`, `web/next.config.*`, `web/tsconfig.json`, `web/app/layout.tsx`, `web/app/` ticket/home routes (not `web/app/evals/`), `web/e2e/tickets.spec.ts`, `web/e2e/tickets-visual.spec.ts`.*

1. **Ticket Submission & Live Trace/Citation View** — Submit a ticket and watch traces plus retrieved citations from `GET /tickets/{id}` (`triage_result.trace` / `citations` stored by M7).

## M14 — FastAPI Health & Validation Error Contracts

*Complete ([PR #11](https://github.com/kevinlsk/agentic-issue-triage/pull/11)). Spec: [`specs/m14-fastapi-health-and-errors.md`](specs/m14-fastapi-health-and-errors.md). Depends on: M9. Owns: `src/issue_triage/api/health.py`, `src/issue_triage/api/errors.py`, `tests/test_health_api.py`, `tests/fixtures_m14.py`. Edits: `src/issue_triage/api/app.py` (mount health router and 422 handler).*

1. **Health & Validation Error Contracts** — Liveness/readiness plus stable validation error payloads.

## M15 — Reproducible Query Benchmarks

*Complete ([PR #15](https://github.com/kevinlsk/agentic-issue-triage/pull/15)). Spec: [`specs/m15-query-benchmarks.md`](specs/m15-query-benchmarks.md). Depends on: M4, M6. Owns: `src/issue_triage/benchmark.py`, `benchmarks/`, `tests/test_benchmark.py`, `tests/fixtures_m15.py`.*

1. **Reproducible `EXPLAIN (ANALYZE, BUFFERS)` Benchmarks** — Seeded hybrid-search and claim-query plans written to a checked-in report.

## M16 — Terraform Tests, Policy Checks & Spin-Up/Tear-Down

*Complete ([PR #13](https://github.com/kevinlsk/agentic-issue-triage/pull/13)). Spec: [`specs/m16-terraform-tests-and-lifecycle.md`](specs/m16-terraform-tests-and-lifecycle.md). Depends on: M12. Owns: `infra/tests/`, `scripts/tf-up.sh`, `scripts/tf-down.sh`, `infra/README.md`, `.github/workflows/terraform.yml`.*

1. **`terraform test` / Policy Checks & Spin-Up/Tear-Down Workflow** — Full mocked plan/policy checks and an on-demand apply/destroy path (M12 already has fmt/validate/basic tests).

## M17 — GitHub Actions Eval Regression Gate

*Complete ([PR #23](https://github.com/kevinlsk/agentic-issue-triage/pull/23)). Spec: [`specs/m17-eval-ci-regression-gate.md`](specs/m17-eval-ci-regression-gate.md). Depends on: M10. Owns: `src/issue_triage/eval_gate.py`, `.github/workflows/ci.yml`, `evals/thresholds.json`.*

1. **GitHub Actions Regression Gate** — CI that fails the PR when golden eval scores regress.

## M18 — Next.js Eval Metrics View

*Complete ([PR #24](https://github.com/kevinlsk/agentic-issue-triage/pull/24)). Spec: [`specs/m18-nextjs-eval-metrics-ui.md`](specs/m18-nextjs-eval-metrics-ui.md). Depends on: M10, M13, M17. Owns: `web/app/evals/`, `web/public/evals/latest.json`, `web/e2e/evals.spec.ts`.*

1. **Eval Metrics View** — Render golden-eval scores from a static bundled JSON report (functional Playwright suite and visual sign-off).
