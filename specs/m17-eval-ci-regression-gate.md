## Technical Constraints
- Depends on: M10. Owns: `src/issue_triage/eval_gate.py` (`evaluate_thresholds`), `.github/workflows/backend.yml`, `evals/thresholds.json`. Wave 7 (M18 follows in Wave 8). Does not own `.github/workflows/terraform.yml` (M16).
- Parallel-wave isolation: this milestone does not edit `tests/conftest.py`. Tests live in `tests/test_eval_gate.py` (or `tests/fixtures_m17.py`). Additions to `pyproject.toml` / `.env.example` are append-only single lines; if another same-wave PR also appends, land in ascending milestone number.
- `evaluate_thresholds(metrics: dict, thresholds: dict) -> GateResult` lives in `src/issue_triage/eval_gate.py`. `GateResult.passed` is the sole pass/fail bit consumed by CI and by the static eval report. M10 reports do not include `passed`. **M18 commits a fixture** `web/public/evals/latest.json` for offline UI tests and local dev. **M17's eval-gate script/workflow may write/refresh that same file** (M10 `report.json` schema plus `passed`) when producing an eval report — there is no unowned file-copy step.
- Threshold evaluator consumes M10 aggregate metrics. GitHub Actions workflow on every pull request and every push to `main`: ruff, mypy, pytest against a `pgvector/pgvector:pg16` service container, then the offline golden eval gate (`python -m issue_triage eval` then `evaluate_thresholds`).
- Scenario names map 1:1 to pytest cases (workflow shape is asserted by reading the YAML plus a dry composition where practical). Zero comments and zero docstrings in code.

## Feature: GitHub Actions Regression Gate

**Scenario: The regression gate passes when every metric meets its floor or ceiling**
- Given metrics at or better than checked-in thresholds (floors for `schema_validity`, `routing_accuracy`, `routing_macro_f1`, `citation_existence`, `guardrail_catch_rate`, `groundedness`; ceilings for `p95_latency_ms`, `avg_cost_usd`)
- When `issue_triage.eval_gate.evaluate_thresholds(metrics, thresholds)` runs
- Then it returns `passed=true`
- And the process exit code is `0`

**Scenario: The regression gate fails with an exact per-metric diff when any metric regresses**
- Given `routing_accuracy` threshold floor `0.80` and actual `0.70`, and all other metrics in bounds
- When `evaluate_thresholds` runs
- Then it returns `passed=false` and exit code non-zero
- And the message includes metric name `routing_accuracy`, actual `0.70`, threshold `0.80`, and signed diff `-0.10`
- And in-bound metrics are not reported as failures

**Scenario Outline: Each metric kind is compared with the correct inequality**
- Given threshold `<kind>` of `<metric>` equal to `<threshold>` and actual `<actual>`
- When `evaluate_thresholds` runs
- Then `<passed>` is the result

**Examples:**

| metric | kind | threshold | actual | passed |
| --- | --- | --- | --- | --- |
| `routing_accuracy` | floor | `0.80` | `0.80` | `true` |
| `routing_accuracy` | floor | `0.80` | `0.799` | `false` |
| `p95_latency_ms` | ceiling | `2000` | `2000` | `true` |
| `p95_latency_ms` | ceiling | `2000` | `2001` | `false` |
| `avg_cost_usd` | ceiling | `0.05` | `0.05` | `true` |
| `groundedness` | floor | `0.70` | `0.70` | `true` |

**Scenario: Multiple failing metrics are all listed**
- Given `routing_accuracy` and `guardrail_catch_rate` both below floor
- When `evaluate_thresholds` runs
- Then the failure output names both metrics with actual, threshold, and diff
- And `passed=false`

**Scenario: GitHub Actions runs lint, typecheck, pytest, and the eval gate on every PR**
- Given `.github/workflows/backend.yml`
- When a pull_request event would run (asserted by workflow YAML)
- Then jobs or steps run `ruff check .`, `mypy src`, `pytest` against a `pgvector/pgvector:pg16` service container with `DATABASE_URL` pointing at that service, and `python -m issue_triage eval` (or equivalent) using the golden file, the embedding model, the triage model, and the judge model
- And the eval step is gated so a threshold failure from `evaluate_thresholds` fails the workflow
- And the workflow also runs on `push` to `main`
- And no step requires `GITHUB_TOKEN` for corpus fetch or AWS credentials for Bedrock

**Scenario: CI pytest is offline**
- Given the CI workflow environment
- When pytest runs
- Then it does not call `api.github.com` or `bedrock-runtime`
- And it uses the embedding model, the triage model, and the judge model
