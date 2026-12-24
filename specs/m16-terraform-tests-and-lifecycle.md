## Technical Constraints
- Depends on: M12. Owns: `infra/tests/`, `scripts/tf-up.sh`, `scripts/tf-down.sh`, `infra/README.md`, `.github/workflows/terraform.yml`. Parallel with M10 and M11. Does not edit M12 module sources; it only tests and scripts the `demo_mode` / RDS `deletion_protection` / `skip_final_snapshot` variables already declared in M12. Does not own `.github/workflows/ci.yml` (M17).
- Parallel-wave isolation: this milestone does not edit `tests/conftest.py` or M12 `.tf` modules. Additions to `pyproject.toml` / `.env.example` are not required.
- The stack has **no S3 buckets and no SQS queues**. Lifecycle tests assert RDS demo destroy (`deletion_protection=false`, `skip_final_snapshot=true`) and that `terraform destroy` is not blocked on snapshot/protection traps. Do not introduce S3 `force_destroy` claims.
- Offline verifier: full `terraform test` with `mock_provider "aws"` (no live AWS) covering plan/policy checks beyond M12's basic module-structure tests. `terraform fmt -check` and `terraform validate` remain required here as a regression net and in GitHub Actions. Deploy-on-demand is a documented `up` / `down` script using local state for demo mode. Scenario names map 1:1 to `*.tftest.hcl` cases or scripted CLI assertions. Zero comments and zero docstrings in `.tf` / `.hcl` / shell.

## Feature: terraform test / Policy Checks & Spin-Up/Tear-Down Workflow

**Scenario: terraform test with mock_provider aws verifies the security invariants offline**
- Given `infra/tests` (or module `tests/*.tftest.hcl`) using `mock_provider "aws"`
- When `terraform test` is run with no AWS credentials
- Then the run exits `0`
- And assertions cover: RDS `publicly_accessible=false`, `storage_encrypted=true`, `backup_retention_period >= 7`, no `0.0.0.0/0` on 5432, no `aws_sqs_queue`, no `aws_s3_bucket`, Bedrock `aws_iam_policy_document` never emits `Resource = "*"` for `bedrock:InvokeModel`, private subnets used by RDS, `demo_mode` deletion-protection / `skip_final_snapshot` matrix

**Scenario: terraform fmt -check and terraform validate pass**
- Given a clean checkout of `infra/`
- When `terraform fmt -check -recursive` and `terraform validate` (after `terraform init -backend=false`) run
- Then both commands exit `0`

**Scenario: Bedrock InvokeModel resources are never wildcard and wildcard ARNs fail validation**
- Given the compute task-role `aws_iam_policy_document` in the default module plan
- When `terraform test` asserts that document
- Then no statement whose `Action` includes `bedrock:InvokeModel` has `Resource = "*"`
- And a `terraform test` case that passes `bedrock_embedding_model_arn="*"` (or `bedrock_triage_model_arn="*"`) **fails validation** (`expect_failures` on the variable / module apply)
- And the default plan's policy `Resource` list equals the configured model ARNs

**Scenario: up script applies the stack with local demo state**
- Given `scripts/tf-up.sh` (or `make infra-up`) documented in `infra/README.md`
- When the script is inspected and dry-run (`terraform plan` path) is executed with mocks where live apply is not required
- Then it runs `terraform init` and `terraform apply` against local state
- And it passes `-var demo_mode=true` (or equivalent) so RDS `deletion_protection` is false and `skip_final_snapshot` is true
- And it does not require a pre-existing remote backend for demo mode

**Scenario: down script destroys without RDS snapshot or deletion-protection traps**
- Given `demo_mode=true` and `scripts/tf-down.sh` (or `make infra-down`)
- When the destroy path is planned under `mock_provider "aws"`
- Then RDS `deletion_protection` is `false` and `skip_final_snapshot` is `true`
- And the script runs `terraform destroy -auto-approve`
- And it does not skip destroy of log groups or NAT/EIP resources that would otherwise leak
- And there is no S3 bucket whose `force_destroy` would be required

**Scenario: Non-demo mode does not silently disable deletion protection**
- Given `demo_mode=false`
- When the plan is asserted
- Then RDS `deletion_protection` is `true` and `skip_final_snapshot` is `false`
- And the down script refuses to run without an explicit extra confirmation env var (for example `CONFIRM_DESTROY=1`) so a demo `down` cannot be pointed at a non-demo workspace by accident

**Scenario: GitHub Actions can run terraform test offline**
- Given `.github/workflows/terraform.yml`
- When the workflow is read
- Then a job runs `terraform fmt -check`, `terraform validate`, and `terraform test` with no AWS credentials
- And that job does not `terraform apply`
- And it does not modify `.github/workflows/ci.yml`
