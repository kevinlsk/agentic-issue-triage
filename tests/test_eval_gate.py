from __future__ import annotations

import json
from pathlib import Path

import pytest

from fixtures_m17 import (
    CEILING_METRICS,
    CI_WORKFLOW_PATH,
    FLOOR_METRICS,
    GOLDEN_PATH,
    IN_BOUND_METRICS_FOR_ROUTING_REGRESSION,
    REQUIRED_METRICS,
    THRESHOLDS_PATH,
    baseline_metrics,
    baseline_thresholds,
    combined_output,
    load_checked_in_thresholds,
    metric_failure_reported,
    metrics_at_thresholds,
    metrics_better_than_thresholds,
    run_eval_gate_cli,
    workflow_text,
    write_json,
)
from issue_triage.eval_gate import evaluate_thresholds


def test_the_regression_gate_passes_when_every_metric_meets_its_floor_or_ceiling(
    tmp_path: Path,
) -> None:
    thresholds = load_checked_in_thresholds()
    for metric in REQUIRED_METRICS:
        assert metric in thresholds
    at_bound = metrics_at_thresholds(thresholds)
    better = metrics_better_than_thresholds(thresholds)
    at_result = evaluate_thresholds(at_bound, thresholds)
    better_result = evaluate_thresholds(better, thresholds)
    assert at_result.passed is True
    assert better_result.passed is True
    metrics_path = tmp_path / "metrics.json"
    write_json(metrics_path, better)
    completed = run_eval_gate_cli(
        "--metrics",
        str(metrics_path),
        "--thresholds",
        str(THRESHOLDS_PATH),
    )
    module_completed = run_eval_gate_cli(
        "--metrics",
        str(metrics_path),
        "--thresholds",
        str(THRESHOLDS_PATH),
        module=True,
    )
    assert completed.returncode == 0, combined_output(completed)
    assert module_completed.returncode == 0, combined_output(module_completed)


def test_the_regression_gate_fails_with_an_exact_per_metric_diff_when_any_metric_regresses(
    tmp_path: Path,
) -> None:
    metrics = baseline_metrics()
    thresholds = baseline_thresholds()
    metrics["routing_accuracy"] = 0.70
    thresholds["routing_accuracy"] = 0.80
    result = evaluate_thresholds(metrics, thresholds)
    assert result.passed is False
    metrics_path = tmp_path / "metrics.json"
    thresholds_path = tmp_path / "thresholds.json"
    write_json(metrics_path, metrics)
    write_json(thresholds_path, thresholds)
    completed = run_eval_gate_cli(
        "--metrics",
        str(metrics_path),
        "--thresholds",
        str(thresholds_path),
    )
    text = combined_output(completed)
    assert completed.returncode != 0
    assert metric_failure_reported(text, "routing_accuracy", "0.70", "0.80", "-0.10")
    for metric in IN_BOUND_METRICS_FOR_ROUTING_REGRESSION:
        assert metric not in text


@pytest.mark.parametrize(
    ("metric", "kind", "threshold", "actual", "passed"),
    [
        ("routing_accuracy", "floor", 0.80, 0.80, True),
        ("routing_accuracy", "floor", 0.80, 0.799, False),
        ("p95_latency_ms", "ceiling", 2000, 2000, True),
        ("p95_latency_ms", "ceiling", 2000, 2001, False),
        ("avg_cost_usd", "ceiling", 0.05, 0.05, True),
        ("groundedness", "floor", 0.70, 0.70, True),
    ],
)
def test_each_metric_kind_is_compared_with_the_correct_inequality(
    metric: str,
    kind: str,
    threshold: float,
    actual: float,
    passed: bool,
) -> None:
    metrics = baseline_metrics()
    thresholds = baseline_thresholds()
    thresholds[metric] = float(threshold)
    metrics[metric] = float(actual)
    if kind == "floor":
        assert metric in FLOOR_METRICS
    else:
        assert metric in CEILING_METRICS
        assert kind == "ceiling"
    result = evaluate_thresholds(metrics, thresholds)
    assert result.passed is passed


def test_multiple_failing_metrics_are_all_listed(tmp_path: Path) -> None:
    metrics = baseline_metrics()
    thresholds = baseline_thresholds()
    metrics["routing_accuracy"] = 0.70
    thresholds["routing_accuracy"] = 0.80
    metrics["guardrail_catch_rate"] = 0.50
    thresholds["guardrail_catch_rate"] = 0.75
    result = evaluate_thresholds(metrics, thresholds)
    assert result.passed is False
    metrics_path = tmp_path / "metrics.json"
    thresholds_path = tmp_path / "thresholds.json"
    write_json(metrics_path, metrics)
    write_json(thresholds_path, thresholds)
    completed = run_eval_gate_cli(
        "--metrics",
        str(metrics_path),
        "--thresholds",
        str(thresholds_path),
    )
    text = combined_output(completed)
    assert completed.returncode != 0
    assert metric_failure_reported(text, "routing_accuracy", "0.70", "0.80", "-0.10")
    assert metric_failure_reported(text, "guardrail_catch_rate", "0.50", "0.75", "-0.25")
    for metric in REQUIRED_METRICS:
        if metric not in {"routing_accuracy", "guardrail_catch_rate"}:
            assert metric not in text


def test_github_actions_runs_lint_typecheck_pytest_and_the_eval_gate_on_every_pr() -> None:
    assert CI_WORKFLOW_PATH.is_file()
    assert CI_WORKFLOW_PATH.name == "backend.yml"
    text = workflow_text()
    lowered = text.lower()
    assert "pull_request" in text
    assert "push:" in text
    assert "main" in text
    assert "ruff check ." in text
    assert "mypy src" in text
    assert "python scripts/check_no_comments.py" in text
    assert "alembic upgrade head" in text
    assert "pytest" in text
    assert "pgvector/pgvector:pg16" in text
    assert "DATABASE_URL" in text
    assert "python -m issue_triage eval" in text
    assert "eval-gate" in text or "eval_gate" in text or "evaluate_thresholds" in text
    assert "GITHUB_TOKEN" not in text
    assert "api.github.com" not in lowered
    assert "AWS_ACCESS_KEY_ID" not in text
    assert "AWS_SECRET_ACCESS_KEY" not in text
    assert "bedrock-runtime" not in lowered
    assert "aws-actions/configure-aws-credentials" not in text


def test_ci_pytest_is_offline() -> None:
    text = workflow_text()
    lowered = text.lower()
    pytest_index = text.find("pytest")
    assert pytest_index != -1
    pytest_window = text[max(0, pytest_index - 400) : pytest_index + 400]
    assert "api.github.com" not in pytest_window
    assert "bedrock-runtime" not in pytest_window
    assert "AWS_ACCESS_KEY_ID" not in text
    assert "AWS_SECRET_ACCESS_KEY" not in text
    assert "GITHUB_TOKEN" not in text
    assert "python -m issue_triage eval" in text
    assert GOLDEN_PATH.is_file()
    eval_path = Path(__file__).resolve().parents[1] / "src" / "issue_triage" / "eval.py"
    eval_source = eval_path.read_text(encoding="utf-8")
    assert "DeterministicEmbeddingProvider" in eval_source
    assert "offline_triage_provider" in eval_source
    assert "FakeJudgeProvider" in eval_source
    conftest = (Path(__file__).resolve().parents[1] / "tests" / "conftest.py").read_text(
        encoding="utf-8"
    )
    assert "DATABASE_URL" in conftest
    assert "api.github.com" not in lowered
    assert "bedrock-runtime" not in lowered
    report_probe = {
        "schema_validity": 1.0,
        "cases": [],
    }
    assert "passed" not in report_probe
    payload = json.loads(THRESHOLDS_PATH.read_text(encoding="utf-8"))
    for metric in REQUIRED_METRICS:
        assert metric in payload
