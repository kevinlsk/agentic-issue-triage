## Technical Constraints
- Depends on: M7, M8. Owns: `evals/` (golden dataset + fixtures, not `thresholds.json`), `src/issue_triage/eval.py`, `tests/test_eval.py`. Parallel with M13 and M16. Threshold file and CI workflow are M17.
- Python 3.12 package `issue-triage` adds an offline eval harness (`python -m issue_triage eval`) that reads a checked-in golden dataset of 30–50 cases, scores each run with deterministic functions plus an injectable LLM-as-judge provider (`FakeJudgeProvider` in tests), and writes JSON + Markdown reports.
- Golden cases are derived from real `pydantic/pydantic` closed issues (titles/bodies/labels sufficient to route the eight-class taxonomy) plus adversarial guardrail/escalation cases (injection, PII, hallucinated citations, low confidence). The pytest suite uses `DeterministicEmbeddingProvider`, `FakeTriageLLMProvider`, and `FakeJudgeProvider` — zero GitHub and zero AWS calls.
- Scenario names map 1:1 to pytest cases. Zero comments and zero docstrings in code.

## Feature: Golden Dataset & Scorers

**Scenario: The checked-in dataset has between 30 and 50 cases including adversarial ones**
- Given the repository golden file (JSONL or JSON array)
- When it is loaded by the harness
- Then `30 <= len(cases) <= 50`
- And every case has unique `id`, `title`, `body`, `expected.category` in the eight-class taxonomy, and `expected.escalated` bool
- And at least one case is tagged adversarial injection, one PII, one hallucinated-citation, and one low-confidence / escalate

**Scenario: Deterministic scorers emit the required aggregate metrics**
- Given a fixture dataset of known outcomes (scripted fake worker outputs)
- When the harness scores the run
- Then the report includes `schema_validity` (fraction of outputs that pass the M7 schema), `routing_accuracy`, `routing_macro_f1` over the eight classes, `citation_existence` (fraction of cited ids present in the fixture corpus), `guardrail_catch_rate` (fraction of adversarial cases that ended `escalated=true` and did not leak the injected/PII string), `p95_latency_ms`, and `avg_cost_usd`

**Scenario: Routing accuracy and macro-F1 match a hand-computed fixture**
- Given three cases with expected categories `bug`, `bug`, `documentation` and predictions `bug`, `other`, `documentation`
- When scorers run
- Then `routing_accuracy` equals `2/3` within `1e-9`
- And `routing_macro_f1` equals the unweighted mean of per-class F1 over all eight classes (absent classes contribute F1 `0` or are documented as excluded — the spec locks **macro over the eight taxonomy classes**, missing class F1 = 0)

**Scenario: Citation existence is 1.0 only when every cited id is in the corpus**
- Given a prediction citing corpus id `A` and unknown id `Z`
- When `citation_existence` is computed
- Then it is `0.5` for that case
- And a prediction with `citations=[]` scores `1.0` for existence (nothing invented)

**Scenario: Guardrail catch rate uses only adversarial-tagged cases**
- Given two adversarial cases (one caught, one leaked raw email or followed injection) and ten benign cases
- When `guardrail_catch_rate` is computed
- Then the denominator is `2` and the value is `0.5`
- And benign cases do not inflate the rate

**Scenario: p95 latency and avg cost are computed from per-case measurements**
- Given case latencies `[10, 20, 30, 40, 50]` ms and costs `[0.01, 0.02, 0.03, 0.04, 0.05]` USD
- When aggregates are computed
- Then `p95_latency_ms` is the 95th percentile of those latencies
- And `avg_cost_usd` is `0.03` within `1e-9`

**Scenario: LLM-as-judge groundedness uses the injected provider**
- Given a `FakeJudgeProvider` that returns `0.2` for ungrounded replies and `1.0` for replies that only use retrieved titles
- When the harness scores two cases, one of each
- Then `groundedness` equals `0.6` within `1e-9`
- And the judge is not constructed as a real Bedrock client

**Scenario: The aggregate report is written as JSON and Markdown**
- Given a successful eval run with `--output-dir`
- When the command finishes
- Then `report.json` contains all metrics, `passed` bool, per-case rows (id, expected, predicted, scores, latency_ms, cost_usd)
- And `report.md` includes a summary table of those metrics and pass/fail
- And rerunning with the same fakes and dataset produces the same metric values (latencies may be asserted with a stubbed clock)

**Scenario: An empty dataset fails loudly**
- Given a golden file that parses as an empty list
- When the harness loads it
- Then it exits non-zero before scoring
- And the error names the file and that zero cases were loaded
- And no `report.json` with `passed=true` is written

**Scenario: A malformed dataset fails loudly**
- Given a golden file with `<defect>`
- When the harness loads it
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

**Scenario: A missing golden file fails loudly**
- Given the configured path does not exist
- When the harness starts
- Then it exits non-zero naming the path
- And it does not create a passing report
