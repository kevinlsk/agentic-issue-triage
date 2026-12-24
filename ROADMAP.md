# Roadmap

Eleven milestones, each capped at most two features, with one behaviour spec and one pull request per milestone.

| Milestone | Status | Spec | Features |
| --- | --- | --- | --- |
| [M1 — Project Scaffold & Postgres Schema](#m1--project-scaffold--postgres-schema) | Complete ([PR #2](https://github.com/kevinlsk/agentic-issue-triage/pull/2)) | [`specs/m1-scaffold-and-schema.md`](specs/m1-scaffold-and-schema.md) | Schema & Migrations |
| [M2 — Corpus Preparation & GitHub Source](#m2--corpus-preparation--github-source) | Complete ([PR #3](https://github.com/kevinlsk/agentic-issue-triage/pull/3)) | [`specs/m2-corpus-preparation-and-github-source.md`](specs/m2-corpus-preparation-and-github-source.md) | Label Taxonomy & Markdown Chunking; GitHub Corpus Fetcher |
| [M3 — Embeddings & Idempotent Corpus Upsert](#m3--embeddings--idempotent-corpus-upsert) | Planned | `specs/m3-embeddings-and-idempotent-upsert.md` | Embedding Providers; Idempotent Persistence |
| [M4 — Hybrid Search](#m4--hybrid-search) | Planned | `specs/m4-hybrid-search.md` | `pgvector` HNSW + `tsvector` RRF Search & `JSONB` Filtering |
| [M5 — Ticket Queue & Query Benchmarks](#m5--ticket-queue--query-benchmarks) | Planned | `specs/m5-ticket-queue-and-benchmarks.md` | `SKIP LOCKED` Ticket Queue; `EXPLAIN` Benchmarks |
| [M6 — FastAPI Service Layer](#m6--fastapi-service-layer) | Planned | `specs/m6-fastapi-service-layer.md` | Ticket Submission & Lookup API; Health & Validation Error Contracts |
| [M7 — Bedrock Triage Agent & Guardrails](#m7--bedrock-triage-agent--guardrails) | Planned | `specs/m7-bedrock-triage-agent-and-guardrails.md` | Structured Tool-Calling Triage Worker; Input/Output Guardrails & Escalation |
| [M8 — OpenTelemetry Observability](#m8--opentelemetry-observability) | Planned | `specs/m8-opentelemetry-observability.md` | Distributed Traces & Metrics |
| [M9 — Golden Eval Harness & CI Gate](#m9--golden-eval-harness--ci-gate) | Planned | `specs/m9-golden-eval-harness-and-ci-gate.md` | Golden Dataset & Scorers; GitHub Actions Regression Gate |
| [M10 — Next.js Demo UI](#m10--nextjs-demo-ui) | Planned | `specs/m10-nextjs-demo-ui.md` | Ticket Submission & Live Trace/Citation View; Eval Metrics View |
| [M11 — Modular AWS Terraform (Deploy on Demand)](#m11--modular-aws-terraform-deploy-on-demand) | Planned | `specs/m11-modular-aws-terraform.md` | Modular AWS Stack; `terraform test`/Policy Checks & Spin-Up/Tear-Down Workflow |

## M1 — Project Scaffold & Postgres Schema

*Complete ([PR #2](https://github.com/kevinlsk/agentic-issue-triage/pull/2)). Spec: [`specs/m1-scaffold-and-schema.md`](specs/m1-scaffold-and-schema.md).*

1. **Schema & Migrations** — Alembic-managed PostgreSQL 16 schema for `documents`, `historical_issues`, `tickets`, and `triage_jobs` (`vector(1024)`, generated `tsvector`, HNSW cosine + GIN indexes, unique keys, check constraints, `ON DELETE CASCADE`).

## M2 — Corpus Preparation & GitHub Source

*Complete ([PR #3](https://github.com/kevinlsk/agentic-issue-triage/pull/3)). Spec: [`specs/m2-corpus-preparation-and-github-source.md`](specs/m2-corpus-preparation-and-github-source.md).*

1. **Label Taxonomy & Markdown Chunking** — Map GitHub labels onto the eight-class triage taxonomy; split Markdown into ordered chunks.
2. **GitHub Corpus Fetcher** — Pull closed issues and `docs/` Markdown from `pydantic/pydantic`, with pagination, pull-request filtering, `null` bodies, and `429`/`403` rate-limit retries.

## M3 — Embeddings & Idempotent Corpus Upsert

*Planned. Spec: `specs/m3-embeddings-and-idempotent-upsert.md`.*

1. **Embedding Providers** — AWS Bedrock Titan v2 adapter plus an offline deterministic provider for tests.
2. **Idempotent `ON CONFLICT` Persistence & stale-chunk cleanup on shrinking docs** — Upsert issues and document chunks without duplicating rows; drop leftover chunks when a source document shrinks.

## M4 — Hybrid Search

*Planned. Spec: `specs/m4-hybrid-search.md`.*

1. **`pgvector` HNSW + `tsvector` RRF Search & `JSONB` Filtering** — Fuse cosine nearest-neighbour and full-text candidate lists with Reciprocal Rank Fusion; optional `JSONB` metadata filters.

## M5 — Ticket Queue & Query Benchmarks

*Planned. Spec: `specs/m5-ticket-queue-and-benchmarks.md`.*

1. **`SELECT ... FOR UPDATE SKIP LOCKED` Ticket Queue** — Idempotent ticket submit, concurrent claim, retries, and dead-lettering.
2. **Reproducible `EXPLAIN (ANALYZE, BUFFERS)` Benchmarks** — Seeded hybrid-search and claim-query plans written to a checked-in report.

## M6 — FastAPI Service Layer

*Planned. Spec: `specs/m6-fastapi-service-layer.md`.*

1. **Ticket Submission & Lookup API** — `POST /tickets` and `GET /tickets/{id}`.
2. **Health & Validation Error Contracts** — Liveness/readiness plus stable validation error payloads.

## M7 — Bedrock Triage Agent & Guardrails

*Planned. Spec: `specs/m7-bedrock-triage-agent-and-guardrails.md`.*

1. **Structured Tool-Calling Triage Worker** — AWS Bedrock Converse API worker that classifies tickets with tools (search, queue).
2. **Input/Output Guardrails & Escalation** — Reject or escalate unsafe or untrusted model output instead of writing it as a triage result.

## M8 — OpenTelemetry Observability

*Planned. Spec: `specs/m8-opentelemetry-observability.md`.*

1. **Distributed Traces & Metrics** — Spans and metrics across FastAPI, Postgres, and LLM/tool calls.

## M9 — Golden Eval Harness & CI Gate

*Planned. Spec: `specs/m9-golden-eval-harness-and-ci-gate.md`.*

1. **30–50 Case Golden Dataset & Scorers** — Fixed fixtures and scoring functions for triage quality.
2. **GitHub Actions Regression Gate** — CI that fails the PR when golden eval scores regress.

## M10 — Next.js Demo UI

*Planned. Spec: `specs/m10-nextjs-demo-ui.md`.*

1. **Ticket Submission & Live Trace/Citation View** — Submit a ticket and watch traces plus retrieved citations.
2. **Eval Metrics View** — Render golden-eval scores (functional Playwright suite and visual sign-off).

## M11 — Modular AWS Terraform (Deploy on Demand)

*Planned. Spec: `specs/m11-modular-aws-terraform.md`.*

1. **Modular AWS Stack** — VPC, RDS, SQS, ECS/Lambda, and Bedrock IAM, composed as separate modules.
2. **`terraform test`/Policy Checks & Spin-Up/Tear-Down Workflow** — Automated plan tests, policy gates, and an on-demand apply/destroy path.
