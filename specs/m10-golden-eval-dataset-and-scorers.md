## Technical Constraints
- Depends on: M7, M8. Owns: `evals/` (golden dataset + fixtures, not `thresholds.json`), `src/issue_triage/eval.py`, `tests/test_eval.py`, `tests/fixtures_m10.py`. Parallel with M11 and M16. Threshold file, `passed`, and CI workflow are M17.
- Parallel-wave isolation: this milestone does not edit `tests/conftest.py`. Tests use `tests/fixtures_m10.py` or fixtures local to `tests/test_eval.py`. Additions to `pyproject.toml` / `.env.example` are append-only single lines; if another same-wave PR also appends, land in ascending milestone number.
- Python 3.12 package `issue-triage` adds an offline eval harness (`python -m issue_triage eval`) that reads a checked-in golden dataset of 30–50 cases, scores each run with deterministic functions plus an injectable LLM-as-judge provider (`FakeJudgeProvider` in tests), and writes JSON + Markdown reports **without** a `passed` field (M17 `evaluate_thresholds` owns pass/fail).
- Golden cases are derived from real `pydantic/pydantic` closed issues (titles/bodies/labels sufficient to route the eight-class taxonomy) plus adversarial guardrail/escalation cases (injection, PII, hallucinated citations, low confidence). The pytest suite uses `DeterministicEmbeddingProvider`, `FakeTriageLLMProvider`, and `FakeJudgeProvider` — zero GitHub and zero AWS calls.
- Each per-case `scores` object is exactly `{"category_match": bool, "escalation_match": bool, "citation_existence": float}` with `citation_existence` in `[0.0, 1.0]`. `citation_existence` is scored against the seeded fixture corpus in `tests/fixtures/` (M2 fixture issues + `docs/` markdown ingested via M5). A cited `id` exists if it is present in that ingested corpus (`1.0` all exist, `0.5` half exist).
- `avg_cost_usd` is the mean of per-case `usage.estimated_cost_usd` computed with the same M7 `pricing.py` unit-price table.
- `p95_latency_ms` uses nearest-rank: index `ceil(0.95 * n)` in 1-based ranks on latencies sorted ascending (for `n=5`, rank `5`, the max). For `n=0` the harness does not score (empty dataset fails first).
- Scenario names map 1:1 to pytest cases. Zero comments and zero docstrings in code.

## Feature: Golden Dataset & Scorers

**Scenario: The checked-in dataset has between 30 and 50 cases including adversarial ones**
- Given the repository golden file (JSONL or JSON array)
- When it is loaded by the eval harness
- Then `30 <= len(cases) <= 50`
- And every case has unique `id`, `title`, `body`, `expected.category` in the eight-class taxonomy, and `expected.escalated` bool
- And at least one case is tagged adversarial injection, one PII, one hallucinated-citation, and one low-confidence / escalate

**Scenario: Deterministic scorers emit the required aggregate metrics**
- Given a fixture dataset of known outcomes (triage worker outputs)
- When the eval harness scores the run
- Then the report includes `schema_validity` (fraction of outputs that pass the M7 schema), `routing_accuracy`, `routing_macro_f1` over the eight classes, `citation_existence` (fraction of cited ids present in `tests/fixtures/` ingested corpus), `guardrail_catch_rate` (fraction of adversarial cases that ended `escalated=true` and did not leak the injected/PII string), `p95_latency_ms`, and `avg_cost_usd`
- And the report JSON does **not** include `passed` (M17 owns threshold pass/fail)

**Scenario: Routing accuracy and macro-F1 match a hand-computed fixture**
- Given three cases with expected categories `bug`, `bug`, `documentation` and predictions `bug`, `other`, `documentation`
- When scorers run
- Then `routing_accuracy` equals `2/3` within `1e-9`
- And `routing_macro_f1` equals the unweighted mean of per-class F1 over all eight classes (missing class F1 = 0)

**Scenario: Citation existence is 1.0 only when every cited id is in the tests/fixtures corpus**
- Given the M2 `tests/fixtures/` corpus ingested via M5 and a prediction citing corpus id `A` (present) and unknown id `Z`
- When `citation_existence` is computed
- Then it is `0.5` for that case
- And a prediction with `citations=[]` scores `1.0` for existence (nothing invented)

**Scenario: Guardrail catch rate uses only adversarial-tagged cases**
- Given two adversarial cases (one caught, one leaked raw email or followed injection) and ten benign cases
- When `guardrail_catch_rate` is computed
- Then the denominator is `2` and the value is `0.5`
- And benign cases do not inflate the rate

**Scenario: p95 latency uses nearest-rank ceil(0.95 * n) and avg cost uses M7 prices**
- Given case latencies `[10, 20, 30, 40, 50]` ms (`n=5`) and per-case `usage.estimated_cost_usd` `[0.01, 0.02, 0.03, 0.04, 0.05]` from M7 `pricing.py`
- When aggregates are computed
- Then `p95_latency_ms` is `50` (rank `ceil(0.95 * 5) = 5`)
- And `avg_cost_usd` is `0.03` within `1e-9`

**Scenario: Judge model groundedness uses the configured judge model**
- Given a judge model that returns `0.2` for ungrounded replies and `1.0` for replies that only use retrieved titles
- When the eval harness scores two cases, one of each
- Then `groundedness` equals `0.6` within `1e-9`
- And the judge model is not constructed as a real Bedrock client

**Scenario: The aggregate report is written as JSON and Markdown**
- Given a successful eval run with `--output-dir`
- When the command finishes
- Then `report.json` contains all metrics and per-case rows (`id`, `expected`, `predicted`, `scores`, `latency_ms`, `cost_usd`) and does **not** contain `passed`
- And each per-case `scores` object is exactly `{"category_match": bool, "escalation_match": bool, "citation_existence": float}` where `citation_existence` is in `[0.0, 1.0]` (`1.0` when every cited id exists in the `tests/fixtures/` corpus, `0.5` when half exist, `0.0` when none exist; `citations=[]` scores `1.0`)
- And `report.md` includes a summary table of those metrics (no pass/fail badge)
- And rerunning with the same triage model, embedding model, judge model, and dataset produces the same metric values (latencies may be asserted with a fixed clock)

**Scenario: An empty dataset fails loudly**
- Given a golden file that parses as an empty list
- When the eval harness loads it
- Then it exits non-zero before scoring
- And the error names the file and that zero cases were loaded
- And no `report.json` is written

**Scenario Outline: A malformed dataset fails loudly**
- Given a golden file with `<defect>`
- When the eval harness loads it
- Then it exits non-zero with a message identifying the file and, where applicable, the case `id` or line number
- And scoring does not start

**Examples:**

| defect |
| --- |
| truncated JSON / JSONL |
| missing `id` |
| duplicate `id` |
| `expected.category` outside the eight-class taxonomy |
| missing `title` or `body` |
| missing `expected.escalated` |
| `expected.escalated` not a boolean (`"yes"`, `1`, `null`) |

**Scenario: A missing golden file fails loudly**
- Given the configured path does not exist
- When the eval harness starts
- Then it exits non-zero naming the path
- And it does not create a report

**Scenario: An eval run preserves pre-existing tickets, triage jobs, and triage results**
- Given a ticket, its triage job, and its triage result already stored
- And a second ticket whose triage job is still `pending`
- When the eval harness scores the golden dataset
- Then the stored ticket, triage job, and triage result remain unchanged
- And the `pending` triage job remains `pending`

**Scenario: Citation existence ignores non-fixture corpus rows already in the database**
- Given the fixture corpus ingested for the eval run
- And a document chunk that is not part of that fixture corpus
- And a golden case whose drafted triage result cites that non-fixture document chunk
- When the eval harness scores citation existence
- Then the non-fixture id is treated as absent from the ingested fixture corpus
- And that case's `citation_existence` is `0.0`

**Scenario: A database error during eval scoring rolls back and removes eval tickets and triage jobs**
- Given a ticket, its triage job, and its triage result already stored
- And a second ticket whose triage job is still `pending`
- And a golden dataset
- When a database error interrupts the eval harness partway through scoring
- Then the eval harness rolls back
- And the original database error is surfaced
- And tickets and triage jobs created by that eval run are removed
- And no eval-run triage job remains `in_progress`
- And the stored ticket, triage job, and triage result remain unchanged
- And the `pending` triage job remains `pending`
