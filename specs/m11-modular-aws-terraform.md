## Technical Constraints
- Terraform (language version compatible with native `terraform test`) under `infra/` composes five modules: `network`, `database`, `queue`, `compute`, `observability`. The stack provisions a VPC with private subnets, encrypted Amazon RDS PostgreSQL 16 (pgvector-capable), SQS + DLQ, ECS Fargate API service and worker, least-privilege Bedrock IAM, and CloudWatch / OTLP export. No application Python in this milestone.
- Offline verifier: `terraform test` with `mock_provider "aws"` (no live AWS), plus `terraform fmt -check` and `terraform validate`. Deploy-on-demand is a documented `up` / `down` script using local state for demo mode. Scenario names map 1:1 to `*.tftest.hcl` cases or scripted CLI assertions. Zero comments and zero docstrings in `.tf` / `.hcl` / shell.

## Feature: Modular AWS Stack

**Scenario: Root module composes the five named modules**
- Given `infra/`
- When the root module is inspected by `terraform test` / `terraform validate`
- Then it instantiates modules `network`, `database`, `queue`, `compute`, and `observability` as separate `module` blocks (not a single flat file of all resources)
- And `database`, `queue`, and `compute` take the VPC / subnet ids from `network` outputs rather than hard-coding cidrs inside those modules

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

**Scenario: SQS queue has a DLQ with maxReceiveCount**
- Given the `queue` module plan
- When the main queue is inspected
- Then a redrive policy targets a distinct DLQ ARN
- And `maxReceiveCount` is an integer `>= 1` (locked in tests to the module variable, default at least `3`)
- And both queues have server-side encryption enabled

**Scenario: ECS Fargate runs an API service and a worker task**
- Given the `compute` module plan
- When ECS resources are inspected
- Then an ECS cluster exists
- And a Fargate service runs the API task definition
- And a worker task definition (service or scheduled service) runs the triage worker
- And tasks are not assigned public IPs (`assign_public_ip=false`) unless attached through an ALB in public subnets

**Scenario: Bedrock IAM is least-privilege and scoped to configured model ARNs**
- Given variables `bedrock_embedding_model_arn` and `bedrock_triage_model_arn`
- When the task role policy document is asserted
- Then `bedrock:InvokeModel` (and `bedrock:InvokeModelWithResponseStream` if present) `Resource` is exactly those ARNs
- And no statement with `Action` prefix `bedrock:` has `Resource="*"`
- And the policy does not include `Action="*"` or `Resource="*"` for IAM/Bedrock

**Scenario: Observability module wires CloudWatch log groups and OTLP export**
- Given the `observability` module plan
- When resources are inspected
- Then CloudWatch log groups exist for the API and worker
- And the compute task definition is granted only the log-write actions on those group ARNs
- And an OTLP endpoint variable is plumbed into the task environment (`OTEL_EXPORTER_OTLP_ENDPOINT`) without embedding credentials in state outputs

**Scenario: Outputs do not include passwords or secret strings**
- Given a successful plan
- When root outputs are listed
- Then outputs may include `vpc_id`, `rds_endpoint`, `queue_url`, `cluster_name`, `service_name`
- And no output is a database password, access key, or secret ARN **value** (ARNs as identifiers are allowed)

**Scenario: Demo vs non-demo deletion protection**
- Given variable `demo_mode=true`
- When the RDS instance is planned
- Then `deletion_protection` is `false`
- And given `demo_mode=false`, `deletion_protection` is `true`

## Feature: terraform test / Policy Checks & Spin-Up/Tear-Down Workflow

**Scenario: terraform test with mock_provider aws verifies the security invariants offline**
- Given `infra/tests` (or module `tests/*.tftest.hcl`) using `mock_provider "aws"`
- When `terraform test` is run with no AWS credentials
- Then the run exits `0`
- And assertions cover: RDS `publicly_accessible=false`, `storage_encrypted=true`, `backup_retention_period >= 7`, no `0.0.0.0/0` on 5432, SQS redrive `maxReceiveCount`, Bedrock resources not `*`, private subnets used by RDS, `demo_mode` deletion-protection matrix

**Scenario: terraform fmt -check and terraform validate pass**
- Given a clean checkout of `infra/`
- When `terraform fmt -check -recursive` and `terraform validate` (after `terraform init -backend=false`) run
- Then both commands exit `0`

**Scenario: A mocked test fails if someone introduces a wildcard Bedrock resource**
- Given a unit test that feeds a policy document with `Resource="*"` for `bedrock:InvokeModel`
- When that assertion runs (as a negative fixture or `expect_failures` on a helper)
- Then the test fails unless the module rejects the wildcard
- And the default module plan's policy never contains that wildcard

**Scenario: up script applies the stack with local demo state**
- Given `scripts/tf-up.sh` (or `make infra-up`) documented in `infra/README.md`
- When the script is inspected and dry-run (`terraform plan` path) is executed with mocks where live apply is not required
- Then it runs `terraform init` and `terraform apply` against local state
- And it passes `-var demo_mode=true` (or equivalent) so destroy is not blocked
- And it does not require a pre-existing remote backend for demo mode

**Scenario: down script destroys without dangling buckets or deletion-protection traps**
- Given `demo_mode=true` and `scripts/tf-down.sh` (or `make infra-down`)
- When the destroy path is planned under `mock_provider "aws"`
- Then RDS `deletion_protection` is `false`
- And any S3 bucket used for demo logs/state has `force_destroy=true` so `terraform destroy` is not blocked on a non-empty bucket
- And the script runs `terraform destroy -auto-approve`
- And it does not skip destroy of the DLQ, log groups, or NAT/EIP resources that would otherwise leak

**Scenario: Non-demo mode does not silently force-destroy production buckets**
- Given `demo_mode=false`
- When the plan is asserted
- Then S3 `force_destroy` is `false` if a bucket exists
- And RDS `deletion_protection` is `true`
- And the down script refuses to run without an explicit extra confirmation env var (for example `CONFIRM_DESTROY=1`) so a demo `down` cannot be pointed at a non-demo workspace by accident

**Scenario: GitHub Actions (or the M9 workflow) can run terraform test offline**
- Given `.github/workflows/ci.yml` after this milestone
- When the workflow is read
- Then a job runs `terraform fmt -check`, `terraform validate`, and `terraform test` with no AWS credentials
- And that job does not `terraform apply`
