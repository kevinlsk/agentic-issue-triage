## Technical Constraints
- Depends on: M7, M9. Owns: Next.js scaffold `web/package.json`, `web/next.config.*`, `web/tsconfig.json`, `web/app/layout.tsx`; `web/app/` ticket/home routes (not `web/app/evals/`); `web/e2e/tickets.spec.ts`, `web/e2e/tickets-visual.spec.ts`. Parallel with M8 and M14 (disjoint `web/` vs Python). Does **not** depend on M11: traces and cost come from M7-stored `triage_result.trace` and `triage_result.usage` on `GET /tickets/{id}`.
- Parallel-wave isolation: this milestone does not edit `tests/conftest.py`, `pyproject.toml`, `.env.example`, `worker.py`, or `api/app.py`.
- Next.js App Router demo UI (TypeScript) talks to the M9 FastAPI service. Playwright functional tests query **only** accessible roles, names, labels, and text — no DOM snapshots, no CSS-class selectors, no `page.locator('#id')` as the primary assertion. Visual tests use deterministic fixture data and are not locked as CI baselines until screenshots are human-signed-off.
- The UI covers ticket submit (sample issue picker or custom title/body), pending → completed triage card (category, priority, escalation badge, drafted reply, citations `{title, id}` with `snippet` revealed on click from the GET payload — no extra API route), an execution-trace panel (from `triage_result.trace` / `usage`), and error/retry. Eval-metrics view is M18.
- Citation objects follow the M7 contract `{id, source_type, title, snippet}`. Stub fixtures in Playwright must use that shape.
- Scenario names map 1:1 to Playwright tests. Zero comments and zero docstrings in application TypeScript (Playwright test titles may be the scenario names). Functional suite must pass without a visual baseline directory present.

## Feature: Ticket Submission & Live Trace/Citation View

**Scenario: A sample issue can be picked and submitted**
- Given the demo home page with a populated sample-issue control
- When the demo user chooses a sample whose accessible name includes `"json schema"` and activates the submit control (`role=button` name matching `/submit/i`)
- Then a loading/pending region is exposed (`role=status` or `aria-busy`) before completion
- And a completed triage region appears with accessible text for category, priority, drafted reply
- And the sample's title is shown as the ticket title

**Scenario: Custom title and body can be entered and submitted**
- Given the demo home page
- When the demo user fills the `Title` textbox with `"Custom crash"` and the `Body` textbox with `"repro steps"` and activates Submit
- Then the pending state appears
- And the completed triage card shows title `"Custom crash"`

**Scenario: Empty title blocks submit with an accessible error**
- Given the demo home page
- When the demo user leaves Title blank and activates Submit
- Then no pending/completed triage card is shown
- And an accessible alert/error names the title field
- And focus is moved to the title textbox (or the error is programmatically associated with it)

**Scenario: Completed triage card shows category, priority, escalation badge, reply, and citations**
- Given `GET /tickets/{id}` returns a completed triage result matching the M7 contract (`category="json_schema"`, `priority="high"`, `escalated=true`, `drafted_reply="..."`, citations `[{id: A, source_type: "document", title: "Extra fields", snippet: "..."}, {id: B, source_type: "historical_issue", title: "model_config", snippet: "..."}]`)
- When the demo user submits and the card completes
- Then the card exposes category `json_schema` and priority `high` as accessible text
- And an escalation badge/text is present (`role=status` or text matching `/escalat/i`)
- And the drafted reply text is visible
- And each citation is a `role=link` or `role=button` whose accessible name includes the citation title

**Scenario: Clicking a citation reveals the source snippet from the GET payload**
- Given a completed card with citation `"Extra fields"` whose fixture citation includes `snippet`
- When the demo user activates that citation
- Then a dialog, region, or expanded panel shows the citation title and that `snippet`
- And no additional HTTP route is requested for the snippet
- And it can be dismissed via an accessible close control

**Scenario: Non-escalated tickets do not show the escalation badge**
- Given a fixture triage result with `escalated=false`
- When the card renders
- Then no escalation badge is present
- And category, priority, and reply still render

**Scenario: The execution trace panel expands tool calls, timings, and token/cost from triage_result**
- Given a completed ticket whose `triage_result.trace` lists `search_docs` (12 ms) and `search_similar_issues` (8 ms) and `triage_result.usage` is `{model_id: "fake-triage", input_tokens: 100, output_tokens: 40, estimated_cost_usd: 0.002}`
- When the demo user activates the control named `/trace/i` (collapsed by default)
- Then the expanded region lists both tool names, their timings, and the token/cost breakdown from `usage` (not from OTel)
- And activating the control again collapses the region (tools no longer visible)

**Scenario: The execution trace panel renders structured tool error objects without crashing**
- Given a completed ticket whose triage result execution trace includes a tool step with `error: {code: "invalid_tool_arguments", message: "query_text must be a non-empty string", field: "query_text"}`
- When the demo user activates the control named `/trace/i`
- Then the expanded region displays the error code and message as accessible text
- And the demo home page remains usable without crashing

**Scenario: An API 500 surfaces an accessible error banner with retry**
- Given the submit API returns `500`
- When the demo user submits a valid ticket
- Then an `role=alert` banner describes the failure
- And a `role=button` named `/retry/i` is present
- And no completed triage card is shown

**Scenario: A network error surfaces the same accessible error banner with retry**
- Given the API is unreachable
- When the demo user submits a valid ticket
- Then an `role=alert` banner is shown with a Retry button
- And pending state is cleared

**Scenario: Retry after a failed submit re-attempts the request**
- Given the first submit failed with 500 and the banner is visible
- And the next API call will succeed
- When the demo user activates Retry
- Then the pending state appears
- And a completed triage card is shown
- And the error banner is gone

**Scenario: Poll failure after 202 does not create a second ticket on Retry**
- Given `POST /tickets` already returned `202` and subsequent `GET /tickets/{id}` fails
- When the demo user activates Retry
- Then the client retries **lookup**, not a new POST with a new idempotency key
- And at most one ticket exists for that attempt

**Scenario: Keyboard-only demo users can complete submit**
- Given the demo home page
- When the demo user tabs to Title, types, tabs to Body, types, and activates Submit with Enter/Space
- Then the pending → completed flow occurs without a pointer

**Scenario: Visual approval uses deterministic-data screenshots before baselines are locked**
- Given deterministic fixture data for empty, loading, populated, and error states
- When desktop (`1280x720`) and mobile (`390x844`) screenshots are captured for those four states
- Then the files are produced for human sign-off (empty/loading/populated/error × desktop/mobile)
- And the functional Playwright suite does **not** fail if visual baselines are absent
- And visual baselines are only asserted in CI after sign-off (flag or separate job that is allowed to skip until baselines exist)
