## Technical Constraints
- Depends on: M10, M13, M17. Owns: `web/app/evals/`, `web/public/evals/latest.json`, `web/e2e/evals.spec.ts`. Does not rewrite M13 ticket routes. Does not add a FastAPI `GET /evals/latest` route (keeps M18 purely inside `web/`).
- Parallel-wave isolation: this milestone does not edit `tests/conftest.py`, `api/app.py`, or M13 ticket routes.
- Next.js eval-metrics view reads a **static bundled JSON file** at `web/public/evals/latest.json`. **M18 commits a fixture** `web/public/evals/latest.json` used for offline UI tests and local dev. **M17's eval-gate script/workflow may write/refresh that same file** (same JSON schema: M10 `report.json` plus `passed` from `evaluate_thresholds`) when producing an eval report — there is no unowned file-copy step. Playwright functional tests query **only** accessible roles, names, labels, and text. Tests stub or replace that static file; they never call an unowned HTTP eval endpoint.
- Scenario names map 1:1 to Playwright tests. Zero comments and zero docstrings in application TypeScript. Functional suite must pass without a visual baseline directory present.

## Feature: Eval Metrics View

**Scenario: The eval view renders the latest golden-run summary**
- Given `web/public/evals/latest.json` contains `passed=true`, `routing_accuracy=0.84`, `groundedness=0.9`, `guardrail_catch_rate=1.0`, `p95_latency_ms=120`, `avg_cost_usd=0.01`
- When the demo user opens the eval metrics view (`role=link` / heading `/eval/i`)
- Then a pass badge is shown (`/pass/i`) (`passed` is the M17 gate result, not an M10 scorer field)
- And accuracy, groundedness, guardrail catch rate, p95 latency, and average cost are visible as accessible text with those values

**Scenario: A failing latest run shows a fail badge**
- Given the static report has `passed=false`
- When the eval view is opened
- Then a fail badge is shown (`/fail/i`)
- And the numeric metrics still render

**Scenario: A per-case table lists golden cases**
- Given a report with two cases whose M10 per-case `scores` are: `case-1` with `category_match=true`, `escalation_match=true`, `citation_existence=1.0`; `case-2` with `category_match=true`, `escalation_match=false`, `citation_existence=1.0`
- When the eval view is opened
- Then a `role=table` (or grid) includes those case ids
- And expected vs predicted category are shown
- And a case row **passes** iff `category_match === true && escalation_match === true && citation_existence === 1.0`, computed deterministically from those M10 per-case scores (`case-1` pass, `case-2` fail)
- And pass/fail is distinguishable per row via accessible text

**Scenario: Empty / missing static report renders without crashing**
- Given `web/public/evals/latest.json` is absent or is `{}`
- When the eval view is opened
- Then the page does not crash or show an uncaught error overlay
- And an accessible empty-state message explains that no eval run is available
- And the ticket-submit view still remains reachable

**Scenario: Long floating-point metric values render without raw float noise**
- Given a report whose KPI values are the long unrounded floats `routing_accuracy=0.6111111111111112`, `routing_macro_f1=0.5418248418248418`, `groundedness=0.9555555555555555`, `p95_latency_ms=11.87918299999069`, and `avg_cost_usd=0.00004666666666666667`
- When the eval view is opened
- Then those raw 16-digit strings are not shown
- And score cards render rounded to three decimal places (`0.611`, `0.542`, `0.956`)
- And fractional p95 latency renders rounded to two decimal places (`11.88`)
- And average cost renders without scientific notation or a long fractional tail (`0.000047`)
- And a report whose metrics are the concise stored numbers `routing_accuracy=0.84`, `groundedness=0.9`, `guardrail_catch_rate=1.0`, `p95_latency_ms=120`, and `avg_cost_usd=0.01` still shows those exact strings (`0.84`, `0.9`, `1.0`, `120`, `0.01`)
