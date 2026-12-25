from __future__ import annotations

import argparse
import json
import sys
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

PACKAGE_ROOT = Path(__file__).resolve().parent
REPO_ROOT = PACKAGE_ROOT.parents[1]
DEFAULT_METRICS = REPO_ROOT / "evals" / "out" / "report.json"
DEFAULT_THRESHOLDS = REPO_ROOT / "evals" / "thresholds.json"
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


class EvalGateError(Exception):
    pass


@dataclass(frozen=True)
class MetricFailure:
    metric: str
    actual: float
    threshold: float
    diff: float


@dataclass(frozen=True)
class GateResult:
    passed: bool
    failures: tuple[MetricFailure, ...]

    def message(self) -> str:
        if self.passed:
            return "passed"
        lines = [
            (
                f"{failure.metric} {format_number(failure.actual)} "
                f"{format_number(failure.threshold)} {format_signed(failure.diff)}"
            )
            for failure in self.failures
        ]
        return "\n".join(lines)


def format_number(value: float) -> str:
    number = float(value)
    if abs(number - round(number)) < 1e-12 and abs(number) >= 1.0:
        return str(round(number))
    text = f"{number:.10f}".rstrip("0")
    negative = text.startswith("-")
    unsigned = text[1:] if negative else text
    if unsigned.endswith("."):
        unsigned = f"{unsigned}00"
    elif "." in unsigned:
        whole, frac = unsigned.split(".", 1)
        if len(frac) < 2:
            frac = frac + ("0" * (2 - len(frac)))
        unsigned = f"{whole}.{frac}"
    else:
        unsigned = f"{unsigned}.00"
    if negative:
        return f"-{unsigned}"
    return unsigned


def format_signed(value: float) -> str:
    rendered = format_number(abs(value))
    if value > 0:
        return f"+{rendered}"
    if value < 0:
        return f"-{rendered}"
    if abs(float(value)) < 1.0:
        return "0.00"
    return "0"


def evaluate_thresholds(metrics: dict, thresholds: dict) -> GateResult:  # type: ignore[type-arg]
    failures: list[MetricFailure] = []
    for metric in REQUIRED_METRICS:
        if metric not in thresholds:
            raise EvalGateError(f"thresholds missing {metric}")
        threshold = float(thresholds[metric])
        if metric not in metrics:
            actual = 0.0
            diff = actual - threshold
            failures.append(
                MetricFailure(
                    metric=metric,
                    actual=actual,
                    threshold=threshold,
                    diff=diff,
                )
            )
            continue
        actual = float(metrics[metric])
        diff = actual - threshold
        missed = actual < threshold if metric in FLOOR_METRICS else actual > threshold
        if missed:
            failures.append(
                MetricFailure(
                    metric=metric,
                    actual=actual,
                    threshold=threshold,
                    diff=diff,
                )
            )
    return GateResult(passed=not failures, failures=tuple(failures))


def load_json_object(path: Path) -> dict[str, Any]:
    if not path.is_file():
        raise EvalGateError(f"file does not exist: {path}")
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise EvalGateError(f"{path}: invalid JSON") from exc
    if not isinstance(payload, dict):
        raise EvalGateError(f"{path}: expected a JSON object")
    return payload


def metrics_from_payload(payload: Mapping[str, Any]) -> dict[str, float]:
    extracted: dict[str, float] = {}
    for metric in REQUIRED_METRICS:
        if metric in payload:
            extracted[metric] = float(payload[metric])
    return extracted


def write_combined_report(
    output_path: Path,
    report: Mapping[str, Any],
    result: GateResult,
) -> None:
    combined = dict(report)
    combined["passed"] = result.passed
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(
        json.dumps(combined, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )


def eval_gate_main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m issue_triage eval-gate")
    parser.add_argument("--metrics", default=str(DEFAULT_METRICS))
    parser.add_argument("--thresholds", default=str(DEFAULT_THRESHOLDS))
    parser.add_argument("--write-report", default=None)
    parser.add_argument("--output", default=None)
    args = parser.parse_args(list(argv) if argv is not None else None)
    try:
        report = load_json_object(Path(args.metrics))
        thresholds = load_json_object(Path(args.thresholds))
        result = evaluate_thresholds(metrics_from_payload(report), thresholds)
        output = args.write_report if args.write_report is not None else args.output
        if output is not None:
            write_combined_report(Path(output), report, result)
    except EvalGateError as exc:
        sys.stderr.write(f"{exc}\n")
        return 1
    if result.passed:
        sys.stdout.write(f"{result.message()}\n")
        return 0
    sys.stderr.write(f"{result.message()}\n")
    return 1


if __name__ == "__main__":
    raise SystemExit(eval_gate_main())
