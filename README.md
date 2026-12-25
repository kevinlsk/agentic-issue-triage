# agentic-issue-triage

**Autonomous GitHub issue triage** over PostgreSQL `pgvector` hybrid retrieval, a Bedrock tool-calling worker, OpenTelemetry traces, and a CI eval regression gate.

[![backend](https://github.com/kevinlsk/agentic-issue-triage/actions/workflows/backend.yml/badge.svg)](https://github.com/kevinlsk/agentic-issue-triage/actions/workflows/backend.yml)
[![web](https://github.com/kevinlsk/agentic-issue-triage/actions/workflows/web.yml/badge.svg)](https://github.com/kevinlsk/agentic-issue-triage/actions/workflows/web.yml)
[![terraform](https://github.com/kevinlsk/agentic-issue-triage/actions/workflows/terraform.yml/badge.svg)](https://github.com/kevinlsk/agentic-issue-triage/actions/workflows/terraform.yml)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)
[![Python 3.12+](https://img.shields.io/badge/Python-3.12%2B-3776AB?logo=python&logoColor=white)](pyproject.toml)
[![PostgreSQL 16 + pgvector](https://img.shields.io/badge/PostgreSQL-16%20%2B%20pgvector-4169E1?logo=postgresql&logoColor=white)](docker-compose.yml)
[![Next.js](https://img.shields.io/badge/Next.js-Ticket%20Desk-000000?logo=nextdotjs&logoColor=white)](web/)

Submit a ticket, watch the worker retrieve docs and similar issues, and inspect citations plus the stored execution trace. Tests, the golden eval, and `/evals` run with **zero AWS credentials**. Live triage uses AWS Bedrock. The AWS stack is Terraform in [`infra/`](infra/).

<table>
  <tr>
    <td width="50%" valign="top">
      <img src="https://cursor.com/artifacts/c/art-ad41202a-80a1-4c54-ab40-09acd620f167" alt="Ticket Desk showing a completed triage result with citations and execution trace" />
      <p><strong>Ticket Desk</strong> — submit a sample issue, then read category, priority, drafted reply, verified citations, and the tool/LLM trace.</p>
    </td>
    <td width="50%" valign="top">
      <img src="https://cursor.com/artifacts/c/art-fdd2bbbb-96a5-4fa9-b22f-de691a6d06de" alt="Eval Metrics showing the 36-case offline golden report" />
      <p><strong>Eval Metrics</strong> — the 36-case offline report, eight KPI tiles, and pass/fail against the CI regression gate.</p>
    </td>
  </tr>
</table>

## Why this exists

Most “agent demo” repos stop at a prompt and a vector store. This one is a full triage loop you can run, score, and regress in CI: queue, retrieval, tools, guardrails, traces, UI, and a Terraform deploy path.

| | |
| --- | --- |
| **Hybrid retrieval in Postgres** | `pgvector` HNSW cosine + `tsvector` full-text, fused with Reciprocal Rank Fusion. One database holds the queue, vectors, FTS, tickets, and traces. |
| **Tool-calling triage worker** | Bedrock Converse loop with `search_docs` and `search_similar_issues`. Output is schema-validated before it is stored. |
| **Guardrails that escalate** | PII redaction, prompt-injection detection, unknown-citation stripping, and low-confidence escalation. Unsafe results go to a human reviewer. |
| **36-case CI eval gate** | Golden dataset + eight metrics. A PR fails when scores miss [`evals/thresholds.json`](evals/thresholds.json). |
| **Traces in the UI** | OpenTelemetry spans on the API, Postgres, and model/tool calls. Ticket Desk renders the stored execution trace from `GET /tickets/{id}`. |
| **Offline first, AWS on demand** | Deterministic embeddings and a fake triage model for tests/evals. Live worker talks to Titan + Claude Haiku. Terraform describes VPC, RDS, ECS, and Bedrock IAM. |

## Local setup

**Prerequisites:** Python 3.12+, Node 20+, Docker. Live Ticket Desk triage also needs AWS credentials with Bedrock access. `/evals`, `pytest`, and the eval gate do not.

```bash
cp .env.example .env
docker compose up -d --wait
python3.12 -m venv .venv
source .venv/bin/activate
pip install -e ".[dev]"
alembic upgrade head
```

`DATABASE_URL` defaults to `postgresql://triage:triage@localhost:5432/triage`.

Seed the fixture corpus (`tests/fixtures/`) so retrieval has documents and historical issues to cite. Use deterministic embeddings for offline work; use Titan when the live worker will search:

```bash
python - <<'PY'
from pathlib import Path
from issue_triage.corpus.sources import FixtureCorpusSource
from issue_triage.db import connect
from issue_triage.embeddings import DeterministicEmbeddingProvider
from issue_triage.ingest import ingest_corpus
from issue_triage.settings import Settings

conn = connect(Settings().database_url)
stats = ingest_corpus(
    conn,
    FixtureCorpusSource(Path("tests/fixtures")),
    DeterministicEmbeddingProvider(),
)
conn.commit()
conn.close()
print(stats)
PY
```

`python -m issue_triage eval` also ingests that fixture corpus with the deterministic provider.

## Try it out

Three terminals, repo root, venv activated.

**API**

```bash
uvicorn issue_triage.api.app:app --host 127.0.0.1 --port 8000
```

**Worker** (needs AWS credentials; default region `us-east-1`)

```bash
python -m issue_triage worker
```

For live retrieval, re-ingest the fixture corpus with `BedrockEmbeddingProvider` so query vectors match Titan. The snippet above is the offline/eval path.

**UI**

```bash
cd web
npm ci
npm run dev
```

Open [http://localhost:3000](http://localhost:3000). Ticket Desk ships three sample issues (JSON Schema, mypy plugin, serialization). Submit one and wait for category, citations, and the execution trace. Eval Metrics is [http://localhost:3000/evals](http://localhost:3000/evals) and reads the committed report at `web/public/evals/latest.json` — no API required.

The Next.js app proxies `/api/*` to `API_BASE_URL` (default `http://127.0.0.1:8000`). Health: `GET /health/live` and `GET /health/ready`.

Optional traces: `docker compose --profile observability up -d --wait` starts Jaeger on `16686` and the OTLP collector on `4317`/`4318`. `.env.example` already points `OTEL_EXPORTER_OTLP_ENDPOINT` at `http://localhost:4318`.

### Tests and the eval gate

```bash
pytest
python -m issue_triage eval
python -m issue_triage eval-gate
```

`eval` scores [`evals/golden.jsonl`](evals/golden.jsonl) offline and writes `evals/out/report.json`. `eval-gate` checks that report against [`evals/thresholds.json`](evals/thresholds.json) and prints `passed` on the committed baseline. Refresh the UI report with:

```bash
python -m issue_triage eval-gate --write-report web/public/evals/latest.json
```

Lint (same gates as CI):

```bash
ruff check .
mypy src
python scripts/check_no_comments.py
cd web && npm run lint && npx tsc --noEmit && npm run build && npm run test:e2e
```

## Learn more

- [Architecture](docs/architecture.md) — request lifecycle, Postgres design choices, repo map
- [Evals](docs/evals.md) — golden dataset, eight-metric gate, how to add a case
- [Deployment](docs/deployment.md) — offline Terraform checks, Bedrock env, apply/destroy
- [Roadmap](ROADMAP.md) — milestone DAG
- [Specs](specs/) — behaviour specs
- [Glossary](GLOSSARY.md) — domain vocabulary
- [Query benchmarks](benchmarks/m15-explain.md) — `EXPLAIN (ANALYZE, BUFFERS)` evidence

MIT. See [`LICENSE`](LICENSE).
