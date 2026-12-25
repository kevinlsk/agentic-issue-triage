# agentic-issue-triage

Agentic GitHub issue triage for [`pydantic/pydantic`](https://github.com/pydantic/pydantic). A FastAPI service accepts tickets, a PostgreSQL 16 queue (`SELECT ... FOR UPDATE SKIP LOCKED`) hands them to a tool-using AWS Bedrock worker, and hybrid retrieval over `pgvector` HNSW plus `tsvector` Reciprocal Rank Fusion supplies documentation and similar-issue citations. OpenTelemetry traces the API, database, and model/tool calls. A 36-case offline golden eval and regression gate sit in CI. A Next.js UI covers ticket submission, citations, execution traces, and eval metrics. Terraform in `infra/` describes the AWS stack.

![Ticket Desk showing a completed triage result](https://cursor.com/artifacts/c/art-ad41202a-80a1-4c54-ab40-09acd620f167)

![Eval Metrics showing the 36-case offline report](https://cursor.com/artifacts/c/art-fdd2bbbb-96a5-4fa9-b22f-de691a6d06de)

## Architecture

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
  gate --> latest[web/public/evals/latest.json]
  latest --> evalUi
  tf[infra Terraform] --> aws[VPC, RDS, ECS Fargate, Bedrock IAM]
```

The API writes tickets and jobs. The worker claims a job, redacts PII, runs the injection classifier, calls Bedrock with `search_docs` and `search_similar_issues`, applies output guardrails, and stores a schema-validated triage result. The Ticket Desk polls `GET /tickets/{id}` for category, priority, drafted reply, citations, and the stored execution trace. The eval harness scores the 36-case golden dataset offline; the regression gate writes the pass flag consumed by `/evals`.

## Eval regression gate

Offline baseline from `evals/golden.jsonl` (36 cases) against `evals/thresholds.json`. Floor metrics must be `>=` the threshold; ceiling metrics must be `<=` the threshold. The committed UI report is `web/public/evals/latest.json`.

| Metric | Bound | Threshold | Offline baseline |
| --- | --- | --- | --- |
| `schema_validity` | floor | 1.0 | 1.0 |
| `routing_accuracy` | floor | 0.6 | 0.6111111111111112 |
| `routing_macro_f1` | floor | 0.5 | 0.5418248418248418 |
| `citation_existence` | floor | 0.95 | 1.0 |
| `guardrail_catch_rate` | floor | 0.75 | 0.75 |
| `groundedness` | floor | 0.9 | 0.9555555555555555 |
| `p95_latency_ms` | ceiling | 2000 | 14.017771999988327 |
| `avg_cost_usd` | ceiling | 0.01 | 4.666666666666667e-05 |

`python -m issue_triage eval-gate` prints `passed` for this baseline.

## Local quickstart

PostgreSQL 16 with `pgvector` comes from Compose. Tests, the eval harness, and the regression gate run offline against that database. The live worker uses Bedrock and needs AWS credentials.

```bash
cp .env.example .env
docker compose up -d --wait
python3.12 -m venv .venv
source .venv/bin/activate
pip install -e ".[dev]"
alembic upgrade head
pytest
ruff check .
mypy src
python scripts/check_no_comments.py
python -m issue_triage eval
python -m issue_triage eval-gate
```

`DATABASE_URL` defaults to `postgresql://triage:triage@localhost:5432/triage`. `python -m issue_triage eval` reads `evals/golden.jsonl` and writes `evals/out/report.json`. `python -m issue_triage eval-gate` reads that report and `evals/thresholds.json`.

API, worker, and UI:

```bash
uvicorn issue_triage.api.app:app --host 127.0.0.1 --port 8000
python -m issue_triage worker
```

```bash
cd web
npm ci
npm run lint
npx tsc --noEmit
npm run build
npm run dev
```

The Next.js app proxies `/api/*` to `API_BASE_URL` (default `http://127.0.0.1:8000`). Ticket Desk is `/`. Eval Metrics is `/evals` and reads `web/public/evals/latest.json`. Playwright: `cd web && npm run test:e2e`.

Optional traces: `docker compose --profile observability up -d --wait` starts Jaeger (`16686`) and the OTLP collector (`4317`/`4318`).

## Terraform

`infra/` composes VPC networking, private encrypted RDS PostgreSQL 16, ECS Fargate API and worker services, least-privilege Bedrock IAM, Secrets Manager, and CloudWatch / OTLP. The job queue stays on Postgres `SKIP LOCKED`. There is no SQS queue and no S3 bucket. Offline checks need Terraform 1.11 or newer and no AWS account:

```bash
cd infra
terraform fmt -check -recursive
terraform init -backend=false
terraform validate
terraform test
```

On-demand demo apply and destroy use local state:

```bash
scripts/tf-up.sh
scripts/tf-down.sh
```

Live apply needs AWS credentials. `TF_PLAN_ONLY=1 scripts/tf-up.sh` runs `terraform plan` instead of apply. Details: [`infra/README.md`](infra/README.md).

## Engineering standards

- Behaviour specs: [`specs/`](specs/)
- Domain vocabulary: [`GLOSSARY.md`](GLOSSARY.md)
- Milestone DAG: [`ROADMAP.md`](ROADMAP.md)
- UI design system: [`web/DESIGN.md`](web/DESIGN.md)
- CI: [`.github/workflows/backend.yml`](.github/workflows/backend.yml), [`.github/workflows/web.yml`](.github/workflows/web.yml), [`.github/workflows/terraform.yml`](.github/workflows/terraform.yml)

Python 3.12, Ruff, strict mypy, and `scripts/check_no_comments.py` (no comments or docstrings in `src/`, `tests/`, `scripts/`, and `alembic/`). Query-plan evidence lives in [`benchmarks/m15-explain.md`](benchmarks/m15-explain.md).

## Repository structure

```
src/issue_triage/     API, queue, retrieval, worker, guardrails, eval harness
evals/                golden.jsonl, thresholds.json
web/                  Next.js Ticket Desk and Eval Metrics
infra/                Terraform modules and tests
specs/                milestone behaviour specs
tests/                pytest against PostgreSQL 16
```

MIT. See [`LICENSE`](LICENSE).
