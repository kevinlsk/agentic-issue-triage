## Technical Constraints
- Depends on: M10, M13, M17. Owns: `web/app/evals/`, `web/public/evals/latest.json`, `web/e2e/evals.spec.ts`. Does not rewrite M13 ticket routes. Does not add a FastAPI `GET /evals/latest` route (keeps M18 purely inside `web/`).
- Parallel-wave isolation: this milestone does not edit `tests/conftest.py`, `api/app.py`, or M13 ticket routes.
- Next.js eval-metrics view reads a **static bundled JSON file** at `web/public/evals/latest.json` (or an equivalent path imported from `web/public/evals/`). The file is the M10 `report.json` object plus `passed` from M17 `evaluate_thresholds` (copied in at eval-gate time). Playwright functional tests query **only** accessible roles, names, labels, and text. Tests stub or replace that static file; they never call an unowned HTTP eval endpoint.
- Scenario names map 1:1 to Playwright tests. Zero comments and zero docstrings in application TypeScript. Functional suite must pass without a visual baseline directory present.

## Feature: Eval Metrics View

**Scenario: The eval view renders the latest golden-run summary**
- Given `web/public/evals/latest.json` contains `passed=true`, `routing_accuracy=0.84`, `groundedness=0.9`, `guardrail_catch_rate=1.0`, `p95_latency_ms=120`, `avg_cost_usd=0.01`
- When the user opens the eval metrics view (`role=link` / heading `/eval/i`)
- Then a pass badge is shown (`/pass/i`) (`passed` is the M17 gate result, not an M10 scorer field)
- And accuracy, groundedness, guardrail catch rate, p95 latency, and average cost are visible as accessible text with those values

**Scenario: A failing latest run shows a fail badge**
- Given the static report has `passed=false`
- When the eval view is opened
- Then a fail badge is shown (`/fail/i`)
- And the numeric metrics still render

**Scenario: A per-case table lists golden cases**
- Given a report with two cases whose M10 per-case scores are: `case-1` with `category_match=true`, `escalation_match=true`, `citation_existence=true`; `case-2` with `category_match=true`, `escalation_match=false`, `citation_existence=true`
- When the eval view is opened
- Then a `role=table` (or grid) includes those case ids
- And expected vs predicted category are shown
- And a case row **passes** iff `category_match == true` and `escalation_match == true` and `citation_existence == true`, computed deterministically from those M10 per-case scores (`case-1` pass, `case-2` fail)
- And pass/fail is distinguishable per row via accessible text

**Scenario: Empty / missing static report renders without crashing**
- Given `web/public/evals/latest.json` is absent or is `{}`
- When the eval view is opened
- Then the page does not crash or show an uncaught error overlay
- And an accessible empty-state message explains that no eval run is available
- And the ticket-submit view still remains reachable
