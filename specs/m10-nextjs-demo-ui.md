## Technical Constraints
- Next.js App Router demo UI (TypeScript) talks to the M6 FastAPI service. Playwright functional tests live under `web/` (or `ui/`) and query **only** accessible roles, names, labels, and text — no DOM snapshots, no CSS-class selectors, no `page.locator('#id')` as the primary assertion. Visual tests use deterministic fixture data and are not locked as CI baselines until screenshots are human-signed-off.
- The UI covers ticket submit (sample issue picker or custom title/body), pending → completed triage card (category, priority, escalation badge, drafted reply, citations), an execution-trace panel, error/retry, and an eval-metrics view of the latest M9 report. Tests start the UI against a stub or real local API with deterministic data.
- Scenario names map 1:1 to Playwright tests. Zero comments and zero docstrings in application TypeScript (Playwright test titles may be the scenario names). Functional suite must pass without a visual baseline directory present.

## Feature: Ticket Submission & Live Trace/Citation View

**Scenario: A sample issue can be picked and submitted**
- Given the demo home page with a populated sample-issue control
- When the user chooses a sample whose accessible name includes `"json schema"` and activates the submit control (`role=button` name matching `/submit/i`)
- Then a loading/pending region is exposed (`role=status` or `aria-busy`) before completion
- And a completed triage region appears with accessible text for category, priority, drafted reply
- And the sample's title is shown as the ticket title

**Scenario: Custom title and body can be entered and submitted**
- Given the demo home page
- When the user fills the `Title` textbox with `"Custom crash"` and the `Body` textbox with `"repro steps"` and activates Submit
- Then the pending state appears
- And the completed triage card shows title `"Custom crash"`

**Scenario: Empty title blocks submit with an accessible error**
- Given the demo home page
- When the user leaves Title blank and activates Submit
- Then no pending/completed triage card is shown
- And an accessible alert/error names the title field
- And focus is moved to the title textbox (or the error is programmatically associated with it)

**Scenario: Completed triage card shows category, priority, escalation badge, reply, and citations**
- Given a stub API that returns a completed ticket with `category="json_schema"`, `priority="high"`, `escalated=true`, `drafted_reply="..."`, and two citations `{title: "Extra fields", id: A}` and `{title: "model_config", id: B}`
- When the user submits and the card completes
- Then the card exposes category `json_schema` and priority `high` as accessible text
- And an escalation badge/text is present (`role=status` or text matching `/escalat/i`)
- And the drafted reply text is visible
- And each citation is a `role=link` or `role=button` whose accessible name includes the citation title

**Scenario: Clicking a citation reveals the source snippet**
- Given a completed card with citation `"Extra fields"`
- When the user activates that citation
- Then a dialog, region, or expanded panel shows the citation title and a content snippet
- And it can be dismissed via an accessible close control

**Scenario: Non-escalated tickets do not show the escalation badge**
- Given a stub completed result with `escalated=false`
- When the card renders
- Then no escalation badge is present
- And category, priority, and reply still render

**Scenario: The execution trace panel expands tool calls, timings, and token/cost**
- Given a completed ticket whose `trace` lists `search_docs` (12 ms) and `search_similar_issues` (8 ms) and usage `{input_tokens: 100, output_tokens: 40, estimated_cost_usd: 0.002}`
- When the user activates the control named `/trace/i` (collapsed by default)
- Then the expanded region lists both tool names, their timings, and the token/cost breakdown
- And activating the control again collapses the region (tools no longer visible)

**Scenario: An API 500 surfaces an accessible error banner with retry**
- Given the submit API returns `500`
- When the user submits a valid ticket
- Then an `role=alert` banner describes the failure
- And a `role=button` named `/retry/i` is present
- And no completed triage card is shown

**Scenario: A network error surfaces the same accessible error banner with retry**
- Given the API is unreachable
- When the user submits a valid ticket
- Then an `role=alert` banner is shown with a Retry button
- And pending state is cleared

**Scenario: Retry after a failed submit re-attempts the request**
- Given the first submit failed with 500 and the banner is visible
- And the next API call will succeed
- When the user activates Retry
- Then the pending state appears
- And a completed triage card is shown
- And the error banner is gone

**Scenario: Poll failure after 202 does not create a second ticket on Retry**
- Given `POST /tickets` already returned `202` and subsequent `GET /tickets/{id}` fails
- When the user activates Retry
- Then the client retries **lookup**, not a new POST with a new idempotency key
- And at most one ticket exists for that attempt

**Scenario: Keyboard-only users can complete submit**
- Given the demo home page
- When the user tabs to Title, types, tabs to Body, types, and activates Submit with Enter/Space
- Then the pending → completed flow occurs without a pointer

**Scenario: Visual approval uses deterministic-data screenshots before baselines are locked**
- Given deterministic stub data for empty, loading, populated, and error states
- When desktop (`1280x720`) and mobile (`390x844`) screenshots are captured for those four states
- Then the files are produced for human sign-off (empty/loading/populated/error × desktop/mobile)
- And the functional Playwright suite does **not** fail if visual baselines are absent
- And visual baselines are only asserted in CI after sign-off (flag or separate job that is allowed to skip until baselines exist)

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
