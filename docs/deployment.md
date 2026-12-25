# Deployment

Local development does not need AWS. The live worker and any Terraform apply do. Offline Terraform checks need Terraform 1.11 or newer and no AWS account. Apply/destroy details that this page does not repeat live in [`infra/README.md`](../infra/README.md).

## What the stack is

[`infra/`](../infra/) composes four modules:

| Module | Role |
| --- | --- |
| `network` | VPC, public/private subnets, API/worker/ALB security groups |
| `database` | Private encrypted RDS PostgreSQL 16; credentials in Secrets Manager |
| `compute` | ECS Fargate API (`uvicorn`) and worker (`python -m issue_triage worker`), ALB, least-privilege Bedrock IAM |
| `observability` | CloudWatch log groups and the OTLP endpoint injected into both tasks |

The job queue remains Postgres `SKIP LOCKED`. Demo apply uses local Terraform state.

## Offline checks (no AWS account)

Same commands as [`.github/workflows/terraform.yml`](../.github/workflows/terraform.yml):

```bash
cd infra
terraform fmt -check -recursive
terraform init -backend=false
terraform validate
terraform test
```

Module tests:

```bash
terraform -chdir=modules/network init -backend=false && terraform -chdir=modules/network test
terraform -chdir=modules/database init -backend=false && terraform -chdir=modules/database test
terraform -chdir=modules/compute init -backend=false && terraform -chdir=modules/compute test
terraform -chdir=modules/observability init -backend=false && terraform -chdir=modules/observability test
```

`terraform test` uses `mock_provider "aws"`. Coverage includes RDS privacy and encryption, backup retention, Postgres security-group ingress, Bedrock IAM model ARNs, the `demo_mode` deletion-protection matrix, and the lifecycle scripts.

## Switch from offline mode to live Bedrock

Tests and `python -m issue_triage eval` ignore AWS. The process entrypoint `python -m issue_triage worker` always constructs `boto3.client("bedrock-runtime")` and uses:

| Variable | Used by | Default / notes |
| --- | --- | --- |
| `DATABASE_URL` | API, worker, eval, Alembic | `postgresql://triage:triage@localhost:5432/triage` |
| `AWS_REGION` | worker Bedrock client | `us-east-1` |
| `BEDROCK_TRIAGE_MODEL` | `BedrockTriageLLMProvider` | `anthropic.claude-3-5-haiku-20241022-v1:0` |
| `TRIAGE_CONFIDENCE_THRESHOLD` | output guardrails | `0.5` |
| `WORKER_ID` | claim lease owner | `issue-triage-worker` |
| `OTEL_EXPORTER_OTLP_ENDPOINT` | traces/metrics export | unset disables OTLP export; `.env.example` sets `http://localhost:4318` |
| `OTEL_SERVICE_NAME` | OTel resource | `issue-triage` |
| `OTEL_SDK_DISABLED` | telemetry setup | `1` / `true` / `yes` turns the SDK off |
| AWS credential chain | boto3 | env keys, shared config, or task role |

`.env.example` also lists `BEDROCK_EMBEDDING_MODEL=amazon.titan-embed-text-v2:0`. The embedding adapter defaults to that Titan model id in code; the worker constructs `BedrockEmbeddingProvider(client)` with that default.

Live Ticket Desk retrieval needs the corpus embedded with Titan, not the deterministic test provider. Ingest with `BedrockEmbeddingProvider` after AWS credentials work. Eval can keep using deterministic embeddings.

On ECS, task definitions set `AWS_REGION` and `OTEL_EXPORTER_OTLP_ENDPOINT` as plain environment values, and inject only `DATABASE_URL` as a secret from Secrets Manager (`var.database_secret_arn`). The task role is limited to the configured Bedrock model ARNs.

Next.js uses `API_BASE_URL` (default `http://127.0.0.1:8000`) to proxy `/api/*`.

## On-demand deploy and tear-down

From the repository root, with AWS credentials:

```bash
scripts/tf-up.sh
scripts/tf-down.sh
```

`scripts/tf-up.sh` runs `terraform init` and `terraform apply` with `-var demo_mode=true` (RDS deletion protection off, skip final snapshot). `TF_PLAN_ONLY=1 scripts/tf-up.sh` plans instead of applying.

Optional overrides: `AWS_REGION`, `NAME_PREFIX`, `BEDROCK_EMBEDDING_MODEL_ARN`, `BEDROCK_TRIAGE_MODEL_ARN`, `OTEL_EXPORTER_OTLP_ENDPOINT`, `CONTAINER_IMAGE`. Script defaults for the triage model ARN use `anthropic.claude-3-haiku-20240307-v1:0`; the Python worker default is `anthropic.claude-3-5-haiku-20241022-v1:0`. Set `BEDROCK_TRIAGE_MODEL_ARN` (and the worker env) to the model you actually invoke.

Demo destroy:

```bash
scripts/tf-down.sh
```

A non-demo workspace (`demo_mode=false`) keeps RDS deletion protection on. Tear-down then requires:

```bash
DEMO_MODE=false CONFIRM_DESTROY=1 scripts/tf-down.sh
```

Full lifecycle notes: [`infra/README.md`](../infra/README.md).
