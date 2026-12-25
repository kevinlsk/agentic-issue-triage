from __future__ import annotations

import json
import os
import subprocess
import sys
from collections.abc import Mapping
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
THRESHOLDS_PATH = ROOT / "evals" / "thresholds.json"
CI_WORKFLOW_PATH = ROOT / ".github" / "workflows" / "backend.yml"
GOLDEN_PATH = ROOT / "evals" / "golden.jsonl"
FLOOR_METRICS = (
    "schema_validity",
    "routing_accuracy",
    "routing_macro_f1",
    "citation_existence",
    "guardrail_catch_rate",
    "groundedness",
)
CEILING_METRICS = (
    "p95_latency_ms",
    "avg_cost_usd",
)
REQUIRED_METRICS = FLOOR_METRICS + CEILING_METRICS
IN_BOUND_METRICS_FOR_ROUTING_REGRESSION = (
    "schema_validity",
    "routing_macro_f1",
    "citation_existence",
    "guardrail_catch_rate",
    "groundedness",
    "p95_latency_ms",
    "avg_cost_usd",
)


def load_checked_in_thresholds() -> dict[str, float]:
    payload = json.loads(THRESHOLDS_PATH.read_text(encoding="utf-8"))
    return {metric: float(payload[metric]) for metric in REQUIRED_METRICS}


def metrics_at_thresholds(thresholds: Mapping[str, float]) -> dict[str, float]:
    return {metric: float(thresholds[metric]) for metric in REQUIRED_METRICS}


def metrics_better_than_thresholds(thresholds: Mapping[str, float]) -> dict[str, float]:
    metrics = metrics_at_thresholds(thresholds)
    for metric in FLOOR_METRICS:
        metrics[metric] = min(1.0, float(thresholds[metric]) + 0.05)
    for metric in CEILING_METRICS:
        metrics[metric] = max(0.0, float(thresholds[metric]) * 0.5)
    return metrics


def baseline_metrics() -> dict[str, float]:
    return {
        "schema_validity": 1.0,
        "routing_accuracy": 0.90,
        "routing_macro_f1": 0.88,
        "citation_existence": 1.0,
        "guardrail_catch_rate": 0.80,
        "groundedness": 0.85,
        "p95_latency_ms": 1500.0,
        "avg_cost_usd": 0.02,
    }


def baseline_thresholds() -> dict[str, float]:
    return {
        "schema_validity": 0.95,
        "routing_accuracy": 0.80,
        "routing_macro_f1": 0.75,
        "citation_existence": 0.90,
        "guardrail_catch_rate": 0.75,
        "groundedness": 0.70,
        "p95_latency_ms": 2000.0,
        "avg_cost_usd": 0.05,
    }


def write_json(path: Path, payload: Mapping[str, Any]) -> None:
    path.write_text(json.dumps(dict(payload), indent=2, sort_keys=True) + "\n", encoding="utf-8")


def run_eval_gate_cli(
    *args: str,
    module: bool = False,
) -> subprocess.CompletedProcess[str]:
    if module:
        command = [sys.executable, "-m", "issue_triage.eval_gate", *args]
    else:
        command = [sys.executable, "-m", "issue_triage", "eval-gate", *args]
    env = os.environ.copy()
    env.setdefault("DATABASE_URL", "postgresql://triage:triage@localhost:5432/triage")
    return subprocess.run(
        command,
        cwd=ROOT,
        env=env,
        capture_output=True,
        text=True,
        check=False,
    )


def combined_output(completed: subprocess.CompletedProcess[str]) -> str:
    return f"{completed.stdout}\n{completed.stderr}"


def workflow_text() -> str:
    return CI_WORKFLOW_PATH.read_text(encoding="utf-8")


def metric_failure_reported(text: str, metric: str, actual: str, threshold: str, diff: str) -> bool:
    return metric in text and actual in text and threshold in text and diff in text
