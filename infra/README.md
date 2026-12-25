# AWS Terraform stack

The `infra/` root module composes `network`, `database`, `compute`, and `observability`. Demo apply and destroy use local state. There is no remote backend, no S3 bucket, and no SQS queue.

## Offline checks

These commands need Terraform 1.11 or newer and no AWS credentials:

```bash
cd infra
terraform fmt -check -recursive
terraform init -backend=false
terraform validate
terraform test
```

`terraform test` uses `mock_provider "aws"` and covers RDS privacy and encryption, backup retention, PostgreSQL security-group ingress, Bedrock IAM model ARNs, the `demo_mode` deletion-protection matrix, and the lifecycle scripts.

## Demo spin-up

From the repository root:

```bash
scripts/tf-up.sh
```

`scripts/tf-up.sh` runs `terraform init` and `terraform apply` against local state and passes `-var demo_mode=true`. That plan sets RDS `deletion_protection=false` and `skip_final_snapshot=true`. Live apply needs AWS credentials. Set `TF_PLAN_ONLY=1` to run the `terraform plan` path instead of apply.

Optional overrides: `AWS_REGION`, `NAME_PREFIX`, `BEDROCK_EMBEDDING_MODEL_ARN`, `BEDROCK_TRIAGE_MODEL_ARN`, `OTEL_EXPORTER_OTLP_ENDPOINT`, `CONTAINER_IMAGE`.

## Demo tear-down

```bash
scripts/tf-down.sh
```

`scripts/tf-down.sh` runs `terraform destroy -auto-approve` for the demo stack, including CloudWatch log groups, the NAT gateway, and the NAT EIP. Demo mode skips the RDS final snapshot and leaves deletion protection off, so destroy is not blocked on those traps.

## Non-demo destroy

A stack planned with `demo_mode=false` keeps RDS `deletion_protection=true` and `skip_final_snapshot=false`. `scripts/tf-down.sh` refuses to destroy that workspace unless `CONFIRM_DESTROY=1` is set:

```bash
DEMO_MODE=false CONFIRM_DESTROY=1 scripts/tf-down.sh
```

The default demo down path cannot tear down a non-demo workspace by accident.
