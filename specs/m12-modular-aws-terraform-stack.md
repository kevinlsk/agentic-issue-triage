## Technical Constraints
- Depends on: M1. Owns: `infra/modules/network`, `infra/modules/database`, `infra/modules/compute`, `infra/modules/observability`, root `infra/*.tf` (not `infra/tests/`, not `scripts/tf-*.sh`), plus this milestone's offline verifier (`terraform fmt -check`, `terraform validate`, and basic module variable/structure `terraform test` under each module's `tests/` **or** `infra/modules/*/tests/*.tftest.hcl` committed with the modules). Parallel with M3 and M4.
- Parallel-wave isolation: this milestone does not edit `tests/conftest.py` or application Python. Additions to `pyproject.toml` / `.env.example` are not required.
- Terraform (language version compatible with native `terraform test`) composes **four** modules: `network`, `database`, `compute`, `observability`. The stack provisions a VPC with private subnets, encrypted Amazon RDS PostgreSQL 16 (pgvector-capable), ECS Fargate API service **and** worker service, least-privilege Bedrock IAM, Secrets Manager, and CloudWatch / OTLP export.
- **No SQS and no S3.** The application job queue is Postgres `SELECT ... FOR UPDATE SKIP LOCKED` (M4) inside RDS, not SQS. Eval artifacts/logs are not stored in S3 in this stack. There is no `infra/modules/queue` and no `aws_s3_bucket`.
- Root variables include `demo_mode` (bool, default `false`). When `demo_mode=true`, the RDS instance is planned with `deletion_protection=false` and `skip_final_snapshot=true`. When `demo_mode=false`, `deletion_protection=true` and `skip_final_snapshot=false`. M16 only tests and scripts these variables; it does not edit M12 modules.
- Offline verifier for **this** milestone (M12) is `terraform fmt -check -recursive`, `terraform validate` after `terraform init -backend=false`, and basic `terraform test` assertions that modules exist, required variables are declared (`demo_mode`, Bedrock model ARNs, `otel_exporter_otlp_endpoint`), and there is no `aws_sqs_queue` / `aws_s3_bucket`. Full mocked plan/policy checks and spin-up/tear-down scripts are M16. Zero comments and zero docstrings in `.tf`.

## Feature: Modular AWS Stack

**Scenario: Root module composes the four named modules**
- Given `infra/`
- When the root module is inspected by `terraform test` / `terraform validate`
- Then it instantiates modules `network`, `database`, `compute`, and `observability` as separate `module` blocks (not a single flat file of all resources)
- And it does **not** instantiate a `queue` module or any `aws_sqs_queue` / `aws_s3_bucket`
- And `database` and `compute` take the VPC / subnet ids from `network` outputs rather than hard-coding cidrs inside those modules

**Scenario: Network module provides a VPC with private subnets**
- Given the `network` module plan under `mock_provider "aws"`
- When tests assert planned resources
- Then a `aws_vpc` exists
- And at least two `aws_subnet` resources have `map_public_ip_on_launch=false` (private)
- And RDS/ECS wiring uses those private subnet ids

**Scenario: RDS is PostgreSQL 16, encrypted, private, with backup retention of at least 7 days**
- Given the `database` module plan
- When tests assert the `aws_db_instance` values
- Then `engine` is `postgres` and `engine_version` starts with `16`
- And `storage_encrypted` is `true`
- And `publicly_accessible` is `false`
- And `backup_retention_period >= 7`
- And the instance is placed in the private subnet group, not a public subnet

**Scenario: RDS security group does not allow 0.0.0.0/0**
- Given the database security group rules in the plan
- When ingress is inspected
- Then no ingress rule has `cidr_blocks` containing `0.0.0.0/0` on `5432`
- And ingress is sourced from the compute / worker security group (or equivalent SG id reference)

**Scenario: ECS Fargate runs an API service and a triage worker task**
- Given the `compute` module plan
- When ECS resources are inspected
- Then an ECS cluster exists
- And a Fargate service runs the API task definition
- And a triage worker task definition (service) runs the triage worker (`python -m issue_triage worker`)
- And tasks are not assigned public IPs (`assign_public_ip=false`) unless attached through an ALB in public subnets
- And neither task definition references an SQS queue URL (jobs are claimed from Postgres)

**Scenario: Bedrock IAM is least-privilege and scoped to configured model ARNs**
- Given variables `bedrock_embedding_model_arn` and `bedrock_triage_model_arn`
- When the task role policy document is asserted
- Then `bedrock:InvokeModel` (and `bedrock:InvokeModelWithResponseStream` if present) `Resource` is exactly those ARNs
- And no statement with `Action` prefix `bedrock:` has `Resource="*"`
- And the policy does not include `Action="*"` or `Resource="*"` for IAM/Bedrock
- And a module input of a wildcard ARN is rejected by variable validation (M12 declares the validation; M16 asserts it with `terraform test`)

**Scenario: Secrets Manager holds the database URL without echoing the secret value**
- Given the `database` / `compute` modules
- When planned resources are inspected
- Then an `aws_secretsmanager_secret` (or equivalent) exists for the RDS connection
- And the ECS task definition references the secret ARN as a `valueFrom` / secrets block
- And root outputs do not include the secret **value**

**Scenario: Observability module wires CloudWatch log groups and OTLP export**
- Given the `observability` module plan
- When resources are inspected
- Then CloudWatch log groups exist for the API and worker
- And the compute task definition is granted only the log-write actions on those group ARNs
- And an OTLP endpoint variable is plumbed into the task environment (`OTEL_EXPORTER_OTLP_ENDPOINT`) without embedding credentials in state outputs

**Scenario: Outputs do not include passwords or secret strings**
- Given a successful plan
- When root outputs are listed
- Then outputs may include `vpc_id`, `rds_endpoint`, `cluster_name`, `service_name`
- And no output is a database password, access key, or secret ARN **value** (ARNs as identifiers are allowed)
- And there is no `queue_url` output

**Scenario: Demo vs non-demo RDS deletion settings**
- Given variable `demo_mode=true`
- When the RDS instance is planned
- Then `deletion_protection` is `false` and `skip_final_snapshot` is `true`
- And given `demo_mode=false`, `deletion_protection` is `true` and `skip_final_snapshot` is `false`

**Scenario: M12 offline verifier runs without AWS credentials**
- Given a clean checkout of `infra/`
- When `terraform fmt -check -recursive`, `terraform init -backend=false && terraform validate`, and the module-structure `terraform test` suite run
- Then each command exits `0`
- And the basic tests assert the four module names, required variables, and the absence of SQS/S3 resources
