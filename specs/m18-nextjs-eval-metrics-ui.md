## Technical Constraints
- Depends on: M10, M13. Owns: `web/app/evals/`, `web/e2e/evals.spec.ts`. Does not rewrite M13 ticket routes.
- Next.js eval-metrics view renders the latest M10 golden eval run (via `GET /evals/latest` or the static latest report). Playwright functional tests query **only** accessible roles, names, labels, and text.
- Scenario names map 1:1 to Playwright tests. Zero comments and zero docstrings in application TypeScript. Functional suite must pass without a visual baseline directory present.

## Feature: Eval Metrics View

**Scenario: The eval view renders the latest golden-run summary**
- Given `GET /evals/latest` (or the static latest report) returns `passed=true`, `routing_accuracy=0.84`, `groundedness=0.9`, `guardrail_catch_rate=1.0`, `p95_latency_ms=120`, `avg_cost_usd=0.01`
- When the user opens the eval metrics view (`role=link` / heading `/eval/i`)
- Then a pass badge is shown (`/pass/i`)
- And accuracy, groundedness, guardrail catch rate, p95 latency, and average cost are visible as accessible text with those values

**Scenario: A failing latest run shows a fail badge**
- Given the latest report has `passed=false`
- When the eval view is opened
- Then a fail badge is shown (`/fail/i`)
- And the numeric metrics still render

**Scenario: A per-case table lists golden cases**
- Given a report with two cases `case-1` (pass) and `case-2` (fail)
- When the eval view is opened
- Then a `role=table` (or grid) includes those case ids
- And expected vs predicted category are shown
- And pass/fail is distinguishable per row via accessible text

**Scenario: Empty / no-eval-run state renders without crashing**
- Given the latest-eval endpoint returns `404` or an empty payload
- When the eval view is opened
- Then the page does not crash or show an uncaught error overlay
- And an accessible empty-state message explains that no eval run is available
- And the ticket-submit view still remains reachable
