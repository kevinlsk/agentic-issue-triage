## Technical Constraints
- Depends on: M12. Owns: `infra/tests/`, `scripts/tf-up.sh`, `scripts/tf-down.sh`, `infra/README.md`, `.github/workflows/terraform.yml`. Parallel with M10 and M13. Does not edit M12 module sources except to add `force_destroy` / demo-mode wiring already declared as M12 variables; does not own `.github/workflows/ci.yml` (M17).
- Offline verifier: `terraform test` with `mock_provider "aws"` (no live AWS), plus `terraform fmt -check` and `terraform validate`. Deploy-on-demand is a documented `up` / `down` script using local state for demo mode. Scenario names map 1:1 to `*.tftest.hcl` cases or scripted CLI assertions. Zero comments and zero docstrings in `.tf` / `.hcl` / shell.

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

**Scenario: GitHub Actions can run terraform test offline**
- Given `.github/workflows/terraform.yml`
- When the workflow is read
- Then a job runs `terraform fmt -check`, `terraform validate`, and `terraform test` with no AWS credentials
- And that job does not `terraform apply`
- And it does not modify `.github/workflows/ci.yml`
