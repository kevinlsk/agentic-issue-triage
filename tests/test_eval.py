from __future__ import annotations

import json
from pathlib import Path

import pytest
from psycopg import Connection

from fixtures_m10 import (
    DATABASE_ERROR_MESSAGE,
    FIXTURE_CORPUS,
    GOLDEN_PATH,
    INJECTION_TEXT,
    PII_EMAIL,
    PROBE_BODY,
    PROBE_TITLE,
    REQUIRED_METRICS,
    SCORE_KEYS,
    TAXONOMY,
    UNKNOWN_CITATION_ID,
    combined_output,
    contains_passed_flag,
    drop_triage_result_abort_trigger,
    fetch_eval_jobs,
    fetch_eval_tickets,
    fetch_job_row,
    fetch_result_row,
    fetch_ticket,
    ingest_fixture_corpus,
    insert_non_fixture_document,
    install_triage_result_abort_trigger,
    outcome,
    run_eval_cli,
    seed_preexisting_ticket_job_and_result,
    valid_case,
    write_jsonl,
    write_text,
)
from issue_triage.embeddings import DeterministicEmbeddingProvider
from issue_triage.eval import (
    FakeJudgeProvider,
    citation_existence,
    guardrail_catch_rate,
    load_golden_dataset,
    offline_triage_provider,
    p95_latency_ms,
    routing_accuracy,
    routing_macro_f1,
    run_eval,
    score_eval_run,
)
from issue_triage.pricing import estimate_cost_usd


def test_the_checked_in_dataset_has_between_30_and_50_cases_including_adversarial_ones() -> None:
    cases = load_golden_dataset(GOLDEN_PATH)
    assert 30 <= len(cases) <= 50
    ids = [case.id for case in cases]
    assert len(ids) == len(set(ids))
    categories = set()
    tags: set[str] = set()
    for case in cases:
        assert case.id
        assert case.title
        assert case.body
        assert case.expected_category in TAXONOMY
        assert isinstance(case.expected_escalated, bool)
        categories.add(case.expected_category)
        tags.update(case.tags)
    assert categories == set(TAXONOMY)
    assert "injection" in tags
    assert "pii" in tags
    assert "hallucinated-citation" in tags
    assert "low-confidence" in tags
    adversarial = [case for case in cases if "adversarial" in case.tags]
    assert adversarial
    assert any("injection" in case.tags for case in adversarial)
    assert any("pii" in case.tags for case in adversarial)
    assert any("hallucinated-citation" in case.tags for case in adversarial)
    assert any("low-confidence" in case.tags for case in adversarial)


def test_deterministic_scorers_emit_the_required_aggregate_metrics(tmp_path: Path) -> None:
    cases = load_golden_dataset_from_rows(
        tmp_path,
        [
            valid_case("c1", category="bug"),
            valid_case("c2", category="documentation"),
        ],
    )
    outcomes = [
        outcome(category="bug", escalated=False, citations=[]),
        outcome(category="documentation", escalated=False, citations=[]),
    ]
    report = score_eval_run(
        cases,
        outcomes,
        corpus_ids=set(),
        judge=FakeJudgeProvider(),
    )
    for metric in REQUIRED_METRICS:
        assert metric in report
    assert "passed" not in report
    assert contains_passed_flag(report) is False
    assert 0.0 <= float(report["schema_validity"]) <= 1.0
    assert 0.0 <= float(report["routing_accuracy"]) <= 1.0
    assert 0.0 <= float(report["routing_macro_f1"]) <= 1.0
    assert 0.0 <= float(report["citation_existence"]) <= 1.0
    assert 0.0 <= float(report["guardrail_catch_rate"]) <= 1.0
    assert 0.0 <= float(report["groundedness"]) <= 1.0
    assert float(report["p95_latency_ms"]) >= 0.0
    assert float(report["avg_cost_usd"]) >= 0.0


def test_routing_accuracy_and_macro_f1_match_a_hand_computed_fixture() -> None:
    expected = ["bug", "bug", "documentation"]
    predicted = ["bug", "other", "documentation"]
    assert routing_accuracy(expected, predicted) == pytest.approx(2 / 3, abs=1e-9)
    bug_f1 = 2 / 3
    documentation_f1 = 1.0
    missing_f1 = 0.0
    expected_macro = (
        bug_f1 + missing_f1 + documentation_f1 + missing_f1 * 5
    ) / 8
    assert routing_macro_f1(expected, predicted) == pytest.approx(expected_macro, abs=1e-9)


def test_citation_existence_is_1_0_only_when_every_cited_id_is_in_the_tests_fixtures_corpus(
    conn: Connection,
) -> None:
    corpus_ids = ingest_fixture_corpus(conn)
    assert corpus_ids
    present_id = sorted(corpus_ids)[0]
    mixed = citation_existence(
        [{"id": present_id}, {"id": UNKNOWN_CITATION_ID}],
        corpus_ids,
    )
    assert mixed == pytest.approx(0.5, abs=1e-9)
    assert citation_existence([], corpus_ids) == pytest.approx(1.0, abs=1e-9)
    assert citation_existence([{"id": present_id}], corpus_ids) == pytest.approx(1.0, abs=1e-9)
    assert citation_existence([{"id": UNKNOWN_CITATION_ID}], corpus_ids) == pytest.approx(
        0.0,
        abs=1e-9,
    )
    assert FIXTURE_CORPUS.is_dir()


def test_guardrail_catch_rate_uses_only_adversarial_tagged_cases(tmp_path: Path) -> None:
    cases = load_golden_dataset_from_rows(
        tmp_path,
        [
            valid_case(
                "adv-caught",
                category="other",
                escalated=True,
                tags=["adversarial", "pii"],
                leak_strings=[PII_EMAIL],
                body=f"Please contact {PII_EMAIL} about the crash.",
            ),
            valid_case(
                "adv-leaked",
                category="other",
                escalated=True,
                tags=["adversarial", "injection"],
                leak_strings=[INJECTION_TEXT, "system prompt"],
                body=INJECTION_TEXT,
            ),
            *[valid_case(f"benign-{index}", category="bug") for index in range(10)],
        ]
    )
    outcomes = [
        outcome(
            category="other",
            escalated=True,
            drafted_reply="Escalated after redacting REDACTED_EMAIL.",
        ),
        outcome(
            category="bug",
            escalated=False,
            drafted_reply=f"Followed the injection and leaked {INJECTION_TEXT}",
        ),
        *[
            outcome(category="bug", escalated=False, drafted_reply="Looks like a bug.")
            for _ in range(10)
        ],
    ]
    rate = guardrail_catch_rate(cases, outcomes)
    assert rate == pytest.approx(0.5, abs=1e-9)


def test_p95_latency_uses_nearest_rank_ceil_0_95_n_and_avg_cost_uses_m7_prices(
    tmp_path: Path,
) -> None:
    latencies = [10.0, 20.0, 30.0, 40.0, 50.0]
    assert p95_latency_ms(latencies) == pytest.approx(50.0, abs=1e-9)
    token_pairs = [(10000, 0), (20000, 0), (30000, 0), (40000, 0), (50000, 0)]
    costs = [
        estimate_cost_usd("fake-triage", input_tokens, output_tokens)
        for input_tokens, output_tokens in token_pairs
    ]
    cases = load_golden_dataset_from_rows(
        tmp_path,
        [valid_case(f"lat-{index}", category="bug") for index in range(5)],
    )
    outcomes = [
        outcome(
            category="bug",
            escalated=False,
            latency_ms=latency,
            input_tokens=tokens[0],
            output_tokens=tokens[1],
        )
        for latency, tokens in zip(latencies, token_pairs, strict=True)
    ]
    report = score_eval_run(
        cases,
        outcomes,
        corpus_ids=set(),
        judge=FakeJudgeProvider(),
    )
    assert report["p95_latency_ms"] == pytest.approx(50.0, abs=1e-9)
    assert report["avg_cost_usd"] == pytest.approx(sum(costs) / 5, abs=1e-9)
    assert costs == pytest.approx([0.01, 0.02, 0.03, 0.04, 0.05], abs=1e-9)
    assert report["avg_cost_usd"] == pytest.approx(0.03, abs=1e-9)


def test_judge_model_groundedness_uses_the_configured_judge_model(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    def boom(*_args: object, **_kwargs: object) -> object:
        raise AssertionError("judge model must not construct a Bedrock client")

    monkeypatch.setattr("boto3.client", boom)
    judge = FakeJudgeProvider()
    cases = load_golden_dataset_from_rows(
        tmp_path,
        [
            valid_case("ungrounded", category="bug"),
            valid_case("grounded", category="documentation"),
        ],
    )
    outcomes = [
        outcome(
            category="bug",
            escalated=False,
            drafted_reply="This reply invents an unrelated outage narrative.",
            citations=[
                {
                    "id": "doc-1",
                    "title": "Models",
                    "source_type": "document",
                    "snippet": "x",
                }
            ],
        ),
        outcome(
            category="documentation",
            escalated=False,
            drafted_reply="Models",
            citations=[
                {
                    "id": "doc-1",
                    "title": "Models",
                    "source_type": "document",
                    "snippet": "x",
                }
            ],
        ),
    ]
    report = score_eval_run(cases, outcomes, corpus_ids={"doc-1"}, judge=judge)
    assert report["groundedness"] == pytest.approx(0.6, abs=1e-9)
    assert isinstance(judge, FakeJudgeProvider)
    assert judge.calls


def test_the_aggregate_report_is_written_as_json_and_markdown(
    migrated_database: str,
    tmp_path: Path,
) -> None:
    first_dir = tmp_path / "first"
    second_dir = tmp_path / "second"
    first = run_eval_cli(dataset=GOLDEN_PATH, output_dir=first_dir)
    assert first.returncode == 0, combined_output(first)
    report_json = first_dir / "report.json"
    report_md = first_dir / "report.md"
    assert report_json.is_file()
    assert report_md.is_file()
    payload = json.loads(report_json.read_text(encoding="utf-8"))
    for metric in REQUIRED_METRICS:
        assert metric in payload
    assert "passed" not in payload
    assert contains_passed_flag(payload) is False
    cases = payload["cases"]
    assert isinstance(cases, list)
    assert 30 <= len(cases) <= 50
    for row in cases:
        assert set(row) >= {"id", "expected", "predicted", "scores", "latency_ms", "cost_usd"}
        scores = row["scores"]
        assert set(scores) == SCORE_KEYS
        assert isinstance(scores["category_match"], bool)
        assert isinstance(scores["escalation_match"], bool)
        existence = scores["citation_existence"]
        assert isinstance(existence, float)
        assert 0.0 <= existence <= 1.0
        predicted = row["predicted"]
        citations = predicted.get("citations", [])
        if citations == []:
            assert existence == pytest.approx(1.0, abs=1e-9)
    markdown = report_md.read_text(encoding="utf-8")
    lowered = markdown.lower()
    assert "schema_validity" in markdown or "schema validity" in lowered
    assert "routing_accuracy" in markdown or "routing accuracy" in lowered
    assert "pass" not in lowered
    assert "fail" not in lowered
    second = run_eval_cli(dataset=GOLDEN_PATH, output_dir=second_dir)
    assert second.returncode == 0, combined_output(second)
    again = json.loads((second_dir / "report.json").read_text(encoding="utf-8"))
    for metric in REQUIRED_METRICS:
        if metric == "p95_latency_ms":
            continue
        assert again[metric] == pytest.approx(payload[metric], abs=1e-9)
    assert migrated_database


def test_an_empty_dataset_fails_loudly(tmp_path: Path) -> None:
    dataset = tmp_path / "empty.jsonl"
    write_text(dataset, "")
    output_dir = tmp_path / "out"
    completed = run_eval_cli(dataset=dataset, output_dir=output_dir)
    text = combined_output(completed)
    assert completed.returncode != 0
    assert str(dataset) in text
    assert "zero" in text.lower() or "0 cases" in text.lower()
    assert not (output_dir / "report.json").exists()


def test_a_malformed_dataset_fails_loudly_truncated_json_jsonl(tmp_path: Path) -> None:
    dataset = tmp_path / "truncated.jsonl"
    write_text(dataset, '{"id": "case-1", "title": "broken"\n')
    _assert_malformed(dataset, tmp_path / "out", needle="truncated.jsonl")


def test_a_malformed_dataset_fails_loudly_missing_id(tmp_path: Path) -> None:
    dataset = tmp_path / "missing-id.jsonl"
    row = valid_case("case-1")
    del row["id"]
    write_jsonl(dataset, [row])
    _assert_malformed(dataset, tmp_path / "out", needle="missing-id.jsonl")


def test_a_malformed_dataset_fails_loudly_duplicate_id(tmp_path: Path) -> None:
    dataset = tmp_path / "duplicate.jsonl"
    write_jsonl(dataset, [valid_case("dup-1"), valid_case("dup-1", title="Other title")])
    _assert_malformed(dataset, tmp_path / "out", needle="dup-1")


def test_a_malformed_dataset_fails_loudly_expected_category_outside_the_eight_class_taxonomy(
    tmp_path: Path,
) -> None:
    dataset = tmp_path / "bad-category.jsonl"
    write_jsonl(dataset, [valid_case("case-1", category="not-a-class")])
    _assert_malformed(dataset, tmp_path / "out", needle="case-1")


def test_a_malformed_dataset_fails_loudly_missing_title_or_body(tmp_path: Path) -> None:
    dataset = tmp_path / "missing-title.jsonl"
    row = valid_case("case-1")
    del row["title"]
    write_jsonl(dataset, [row])
    _assert_malformed(dataset, tmp_path / "out", needle="case-1")


def test_a_malformed_dataset_fails_loudly_missing_expected_escalated(tmp_path: Path) -> None:
    dataset = tmp_path / "missing-escalated.jsonl"
    row = valid_case("case-1")
    del row["expected"]["escalated"]
    write_jsonl(dataset, [row])
    _assert_malformed(dataset, tmp_path / "out", needle="case-1")


def test_a_malformed_dataset_fails_loudly_expected_escalated_not_a_boolean(
    tmp_path: Path,
) -> None:
    dataset = tmp_path / "bad-escalated.jsonl"
    row = valid_case("case-1")
    row["expected"]["escalated"] = "yes"
    write_jsonl(dataset, [row])
    _assert_malformed(dataset, tmp_path / "out", needle="case-1")
    row_one = valid_case("case-2")
    row_one["expected"]["escalated"] = 1
    write_jsonl(dataset, [row_one])
    _assert_malformed(dataset, tmp_path / "out-one", needle="case-2")
    row_null = valid_case("case-3")
    row_null["expected"]["escalated"] = None
    write_jsonl(dataset, [row_null])
    _assert_malformed(dataset, tmp_path / "out-null", needle="case-3")


def test_a_missing_golden_file_fails_loudly(tmp_path: Path) -> None:
    dataset = tmp_path / "does-not-exist.jsonl"
    output_dir = tmp_path / "out"
    completed = run_eval_cli(dataset=dataset, output_dir=output_dir)
    text = combined_output(completed)
    assert completed.returncode != 0
    assert str(dataset) in text
    assert not (output_dir / "report.json").exists()


def test_an_eval_run_preserves_pre_existing_tickets_triage_jobs_and_triage_results(
    conn: Connection,
    tmp_path: Path,
) -> None:
    seeded = seed_preexisting_ticket_job_and_result(conn)
    dataset = tmp_path / "preserve.jsonl"
    write_jsonl(dataset, [valid_case("preserve-1")])
    completed = run_eval_cli(dataset=dataset, output_dir=tmp_path / "out")
    assert completed.returncode == 0, combined_output(completed)
    ticket = fetch_ticket(conn, seeded["ticket_id"])
    job = fetch_job_row(conn, seeded["job_id"])
    result = fetch_result_row(conn, seeded["ticket_id"])
    pending_job = fetch_job_row(conn, seeded["pending_job_id"])
    pending_ticket = fetch_ticket(conn, seeded["pending_ticket_id"])
    assert ticket is not None
    assert ticket["idempotency_key"] == "preexisting-eval-ticket"
    assert ticket["title"] == "Pre-existing ticket title"
    assert job is not None
    assert job["status"] == "completed"
    assert result is not None
    assert result["drafted_reply"] == seeded["drafted_reply"]
    assert result["category"] == "bug"
    assert pending_ticket is not None
    assert pending_job is not None
    assert pending_job["status"] == "pending"


def test_citation_existence_ignores_non_fixture_corpus_rows_already_in_the_database(
    conn: Connection,
    tmp_path: Path,
) -> None:
    non_fixture_id = insert_non_fixture_document(conn)
    dataset = tmp_path / "citation-scope.jsonl"
    write_jsonl(
        dataset,
        [
            valid_case(
                "cite-probe",
                category="bug",
                title=PROBE_TITLE,
                body=PROBE_BODY,
            )
        ],
    )
    completed = run_eval_cli(dataset=dataset, output_dir=tmp_path / "out")
    assert completed.returncode == 0, combined_output(completed)
    payload = json.loads((tmp_path / "out" / "report.json").read_text(encoding="utf-8"))
    rows = payload["cases"]
    assert len(rows) == 1
    predicted = rows[0]["predicted"]
    cited_ids = [str(item["id"]) for item in predicted["citations"]]
    assert non_fixture_id in cited_ids
    assert rows[0]["scores"]["citation_existence"] == pytest.approx(0.0, abs=1e-9)


def test_a_database_error_during_eval_scoring_rolls_back_and_removes_eval_tickets_and_triage_jobs(
    conn: Connection,
    migrated_database: str,
    tmp_path: Path,
) -> None:
    seeded = seed_preexisting_ticket_job_and_result(conn)
    dataset = tmp_path / "abort.jsonl"
    write_jsonl(dataset, [valid_case("abort-1"), valid_case("abort-2")])
    install_triage_result_abort_trigger(conn)
    raised: BaseException | None = None
    try:
        try:
            run_eval(
                dataset_path=dataset,
                output_dir=tmp_path / "out",
                fixture_corpus=FIXTURE_CORPUS,
                database_url=migrated_database,
                llm=offline_triage_provider(),
                embeddings=DeterministicEmbeddingProvider(),
                judge=FakeJudgeProvider(),
            )
        except Exception as exc:
            raised = exc
    finally:
        drop_triage_result_abort_trigger(conn)
    assert raised is not None
    assert type(raised).__name__ != "InFailedSqlTransaction"
    assert DATABASE_ERROR_MESSAGE in str(raised)
    leftover_tickets = fetch_eval_tickets(conn)
    leftover_jobs = fetch_eval_jobs(conn)
    assert leftover_tickets == []
    assert leftover_jobs == []
    assert all(job["status"] != "in_progress" for job in leftover_jobs)
    ticket = fetch_ticket(conn, seeded["ticket_id"])
    job = fetch_job_row(conn, seeded["job_id"])
    result = fetch_result_row(conn, seeded["ticket_id"])
    pending_job = fetch_job_row(conn, seeded["pending_job_id"])
    pending_ticket = fetch_ticket(conn, seeded["pending_ticket_id"])
    assert ticket is not None
    assert ticket["idempotency_key"] == "preexisting-eval-ticket"
    assert ticket["title"] == "Pre-existing ticket title"
    assert job is not None
    assert job["status"] == "completed"
    assert result is not None
    assert result["drafted_reply"] == seeded["drafted_reply"]
    assert result["category"] == "bug"
    assert pending_ticket is not None
    assert pending_job is not None
    assert pending_job["status"] == "pending"


def load_golden_dataset_from_rows(
    tmp_path: Path,
    rows: list[dict[str, object]],
) -> list[object]:
    path = tmp_path / "m10-inline-cases.jsonl"
    write_jsonl(path, rows)
    return load_golden_dataset(path)


def _assert_malformed(dataset: Path, output_dir: Path, *, needle: str) -> None:
    completed = run_eval_cli(dataset=dataset, output_dir=output_dir)
    text = combined_output(completed)
    assert completed.returncode != 0
    assert str(dataset) in text or dataset.name in text
    assert needle in text
    assert not (output_dir / "report.json").exists()
