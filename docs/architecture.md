# Architecture

PostgreSQL 16 is the system of record: ticket queue, `pgvector` embeddings, `tsvector` full-text, triage results, and stored execution traces. The FastAPI process accepts tickets. A separate worker claims jobs, retrieves evidence, and writes a schema-validated result. The Next.js UI polls that result. Evals and CI reuse the same worker loop with offline providers.

```mermaid
flowchart LR
  submitter[Submitter] --> ui[Next.js Ticket Desk]
  demo[Demo user] --> evalUi[Next.js Eval Metrics]
  ui -->|POST /tickets| api[FastAPI]
  ui -->|GET /tickets/id| api
  api --> pg[(PostgreSQL 16 pgvector + tsvector)]
  worker[Triage worker] -->|SKIP LOCKED claim| pg
  worker -->|search_docs / search_similar_issues| pg
  worker -->|Converse tools| bedrock[AWS Bedrock]
  api --> otel[OpenTelemetry]
  worker --> otel
  golden[evals/golden.jsonl] --> harness[python -m issue_triage eval]
  harness --> pg
  harness --> report[evals/out/report.json]
  report --> gate[python -m issue_triage eval-gate]
  thresholds[evals/thresholds.json] --> gate
  latest[web/public/evals/latest.json] --> evalUi
  tf[infra Terraform] --> aws[VPC, RDS, ECS Fargate, Bedrock IAM]
```

## Ticket lifecycle

1. **`POST /tickets`** — Requires an `Idempotency-Key` header. A new key inserts a `tickets` row and a 1:1 `triage_jobs` row (`pending`) and returns `202`. The same key with the same payload replays `200`. The same key with a different payload returns `409`.
2. **Claim** — The worker runs `SELECT ... FOR UPDATE SKIP LOCKED` over `pending`/`failed` jobs whose `available_at` has passed, plus stale `in_progress` leases (default 300s). Concurrent workers do not block each other.
3. **Input guardrails** — Title and body are PII-redacted. A deterministic injection classifier can escalate immediately (`category=other`, `escalated=true`) without calling the triage model.
4. **Tool loop** — Up to 8 rounds of Bedrock Converse (or the offline fake). Tools are `search_docs` (`documents`) and `search_similar_issues` (`historical_issues`). Each tool embeds `query_text` and runs hybrid search.
5. **Hybrid retrieval** — Each table returns up to `candidate_k=50` cosine neighbours from the HNSW index and 50 `plainto_tsquery('english', ...)` hits from the GIN `tsvector` index. Reciprocal Rank Fusion (`rrf_k=60`) merges the lists. Optional JSONB containment filters apply to both candidate queries. Default result `limit` is 10.
6. **Output guardrails** — Citations whose ids were not observed in this tool loop are stripped. If every citation is stripped, or confidence is below `TRIAGE_CONFIDENCE_THRESHOLD` (default `0.5`), the result is escalated. Drafted replies are PII-redacted again. Invalid JSON is retried once, then replaced with an escalated fallback.
7. **Persist** — The worker writes `triage_results` (category, priority, confidence, citations, drafted reply, escalated, trace, usage) only while it still owns the `in_progress` lease, then marks the job complete. Transient Bedrock errors fail the job with exponential backoff (`min(2^retry, 60)` seconds) until `max_retries` (default 3), then dead-letter.
8. **Read path** — Ticket Desk polls `GET /tickets/{id}` for the job status and stored result. OpenTelemetry spans cover FastAPI, psycopg, queue claim, search, and Converse. The UI trace is the JSON stored on the result, not a Jaeger lookup.

`GET /health/live` is process liveness. `GET /health/ready` checks Postgres and returns `503` with the shared error envelope when the database is unreachable.

## Design choices

**One Postgres for queue, vectors, FTS, and traces.** Ticket submit, claim, retrieval, and result write share transactions and backups. The cost is that retrieval load and queue load sit on the same primary. Query-plan evidence for hybrid search and claim SQL is in [`benchmarks/m15-explain.md`](../benchmarks/m15-explain.md), produced by `python -m issue_triage.benchmark` against an isolated database.

**Idempotent ingest.** `ingest_corpus` upserts historical issues on `github_issue_number` and document chunks on `(source_path, chunk_index)`, and deletes leftover chunks when a source document shrinks. Re-running ingest refreshes embeddings in place.

**Offline providers mirror the live contracts.** `DeterministicEmbeddingProvider` emits 1024-d unit vectors. `FakeTriageLLMProvider` speaks Converse-shaped tool-use and JSON. Tests and `python -m issue_triage eval` never construct a boto3 session. The live worker (`python -m issue_triage worker`) always builds Bedrock clients: Titan `amazon.titan-embed-text-v2:0` for embeddings, Claude Haiku (`BEDROCK_TRIAGE_MODEL`, default `anthropic.claude-3-5-haiku-20241022-v1:0`) for triage. Corpus vectors and query vectors must come from the same provider.

**Citations are retrieved ids, not free text.** A citation is `{id, source_type, title, snippet}` copied from a search hit. Unknown ids are stripped. Eval `citation_existence` scores whether cited ids exist in the ingested fixture corpus.

**Eval UI is a static report.** `/evals` reads `web/public/evals/latest.json`. The harness writes `evals/out/report.json` without a `passed` field. `eval-gate --write-report` adds `passed` from the threshold check.

**AWS queue stays on Postgres.** The Terraform stack runs the API and worker on ECS Fargate against private RDS. Job handoff remains `SKIP LOCKED`. Details: [`docs/deployment.md`](deployment.md).

## Repository layout

| Path | Role |
| --- | --- |
| `src/issue_triage/` | API, queue, ingest, hybrid search, worker, guardrails, eval harness, telemetry |
| `web/` | Next.js Ticket Desk (`/`) and Eval Metrics (`/evals`) |
| `evals/` | `golden.jsonl` (36 cases) and `thresholds.json` |
| `infra/` | Terraform modules: network, database, compute, observability |
| `specs/` | Per-milestone behaviour specs |
| `tests/` | pytest against PostgreSQL 16; fixture corpus in `tests/fixtures/` |
| `benchmarks/` | Checked-in `EXPLAIN` report |
| `scripts/` | `tf-up.sh`, `tf-down.sh`, `check_no_comments.py` |

Eight triage categories: `bug`, `feature_request`, `documentation`, `json_schema`, `type_checking`, `performance`, `serialization`, `other`. Domain terms live in [`GLOSSARY.md`](../GLOSSARY.md).
