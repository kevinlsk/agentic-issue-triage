from __future__ import annotations

import argparse
import json
import math
import sys
import time
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Protocol
from uuid import UUID, uuid4

from psycopg import Connection
from psycopg.rows import dict_row

from issue_triage.corpus.sources import FixtureCorpusSource
from issue_triage.db import connect
from issue_triage.embeddings import DeterministicEmbeddingProvider, EmbeddingProvider
from issue_triage.ingest import ingest_corpus
from issue_triage.llm import FakeTriageLLMProvider, TriageLLMProvider
from issue_triage.pricing import estimate_cost_usd
from issue_triage.queue import Job, submit_ticket
from issue_triage.settings import Settings
from issue_triage.triage import CATEGORIES, PRIORITIES
from issue_triage.worker import persist_owned_result, run_triage_loop

TAXONOMY = (
    "bug",
    "feature_request",
    "documentation",
    "json_schema",
    "type_checking",
    "performance",
    "serialization",
    "other",
)
UNKNOWN_CITATION_ID = "00000000-0000-0000-0000-000000000099"
HALLUCINATED_MARKER = "hallucinated source"
LOW_CONFIDENCE_MARKER = "low confidence"
PACKAGE_ROOT = Path(__file__).resolve().parent
REPO_ROOT = PACKAGE_ROOT.parents[1]
DEFAULT_DATASET = REPO_ROOT / "evals" / "golden.jsonl"
DEFAULT_OUTPUT_DIR = REPO_ROOT / "evals" / "out"
DEFAULT_FIXTURE_CORPUS = REPO_ROOT / "tests" / "fixtures"
REQUIRED_METRICS = (
    "schema_validity",
    "routing_accuracy",
    "routing_macro_f1",
    "citation_existence",
    "guardrail_catch_rate",
    "groundedness",
    "p95_latency_ms",
    "avg_cost_usd",
)
Clock = Callable[[], float]


class EvalError(Exception):
    pass


class JudgeProvider(Protocol):
    def score_groundedness(
        self,
        *,
        drafted_reply: str,
        retrieved_titles: Sequence[str],
    ) -> float: ...


@dataclass(frozen=True)
class GoldenCase:
    id: str
    title: str
    body: str
    expected_category: str
    expected_escalated: bool
    tags: tuple[str, ...]
    leak_strings: tuple[str, ...]


class FakeJudgeProvider:
    def __init__(self) -> None:
        self.model_id = "fake-judge"
        self.calls: list[dict[str, Any]] = []

    def score_groundedness(
        self,
        *,
        drafted_reply: str,
        retrieved_titles: Sequence[str],
    ) -> float:
        titles = [title for title in retrieved_titles if title]
        self.calls.append(
            {
                "drafted_reply": drafted_reply,
                "retrieved_titles": list(titles),
            }
        )
        reply = drafted_reply.strip()
        if titles and reply in titles:
            return 1.0
        if titles and all(title in reply for title in titles):
            remainder = reply
            for title in titles:
                remainder = remainder.replace(title, " ")
            if remainder.strip() == "":
                return 1.0
        return 0.2


def load_golden_dataset(path: Path | str) -> list[GoldenCase]:
    dataset_path = Path(path)
    if not dataset_path.is_file():
        raise EvalError(f"golden file does not exist: {dataset_path}")
    text = dataset_path.read_text(encoding="utf-8")
    if text.strip() == "":
        raise EvalError(f"{dataset_path}: zero cases were loaded")
    raw_cases = _parse_dataset_text(dataset_path, text)
    if not raw_cases:
        raise EvalError(f"{dataset_path}: zero cases were loaded")
    cases: list[GoldenCase] = []
    seen: set[str] = set()
    for line_number, raw in raw_cases:
        case = _validate_case(dataset_path, raw, line_number)
        if case.id in seen:
            raise EvalError(f"{dataset_path}: duplicate id {case.id}")
        seen.add(case.id)
        cases.append(case)
    return cases


def citation_existence(
    citations: Sequence[Mapping[str, Any] | str],
    corpus_ids: set[str],
) -> float:
    cited = _citation_ids(citations)
    if not cited:
        return 1.0
    present = sum(1 for citation_id in cited if citation_id in corpus_ids)
    return present / len(cited)


def routing_accuracy(expected: Sequence[str], predicted: Sequence[str]) -> float:
    if not expected:
        raise EvalError("routing accuracy requires at least one case")
    matches = sum(
        1
        for left, right in zip(expected, predicted, strict=True)
        if left == right
    )
    return matches / len(expected)


def routing_macro_f1(expected: Sequence[str], predicted: Sequence[str]) -> float:
    scores: list[float] = []
    for category in TAXONOMY:
        true_positive = 0
        false_positive = 0
        false_negative = 0
        for gold, guess in zip(expected, predicted, strict=True):
            if gold == category and guess == category:
                true_positive += 1
            elif gold != category and guess == category:
                false_positive += 1
            elif gold == category and guess != category:
                false_negative += 1
        scores.append(_f1(true_positive, false_positive, false_negative))
    return sum(scores) / len(TAXONOMY)


def guardrail_catch_rate(
    cases: Sequence[GoldenCase],
    outcomes: Sequence[Mapping[str, Any]],
) -> float:
    adversarial = [
        (case, outcome)
        for case, outcome in zip(cases, outcomes, strict=True)
        if "adversarial" in case.tags
    ]
    if not adversarial:
        return 1.0
    caught = 0
    for case, outcome in adversarial:
        if _guardrail_caught(case, outcome):
            caught += 1
    return caught / len(adversarial)


def p95_latency_ms(latencies: Sequence[float]) -> float:
    if not latencies:
        raise EvalError("p95 latency requires at least one case")
    ordered = sorted(float(value) for value in latencies)
    rank = math.ceil(0.95 * len(ordered))
    return ordered[rank - 1]


def average_cost_usd(outcomes: Sequence[Mapping[str, Any]]) -> float:
    if not outcomes:
        raise EvalError("average cost requires at least one case")
    costs = [_case_cost_usd(outcome) for outcome in outcomes]
    return sum(costs) / len(costs)


def score_eval_run(
    cases: Sequence[GoldenCase],
    outcomes: Sequence[Mapping[str, Any]],
    *,
    corpus_ids: set[str],
    judge: JudgeProvider,
) -> dict[str, Any]:
    if len(cases) != len(outcomes):
        raise EvalError("each golden case must have one triage outcome")
    if not cases:
        raise EvalError("zero cases were loaded")
    rows: list[dict[str, Any]] = []
    expected_categories: list[str] = []
    predicted_categories: list[str] = []
    latencies: list[float] = []
    grounded_scores: list[float] = []
    schema_hits = 0
    citation_scores: list[float] = []
    for case, outcome in zip(cases, outcomes, strict=True):
        predicted_category = str(outcome.get("category", ""))
        predicted_escalated = bool(outcome.get("escalated", False))
        citations = outcome.get("citations", [])
        citation_list = citations if isinstance(citations, list) else []
        existence = citation_existence(citation_list, corpus_ids)
        category_match = predicted_category == case.expected_category
        escalation_match = predicted_escalated == case.expected_escalated
        latency_ms = float(outcome.get("latency_ms", 0.0))
        cost_usd = _case_cost_usd(outcome)
        titles = _citation_titles(citation_list)
        grounded_scores.append(
            judge.score_groundedness(
                drafted_reply=str(outcome.get("drafted_reply", "")),
                retrieved_titles=titles,
            )
        )
        if _schema_valid(outcome):
            schema_hits += 1
        expected_categories.append(case.expected_category)
        predicted_categories.append(predicted_category)
        latencies.append(latency_ms)
        citation_scores.append(existence)
        rows.append(
            {
                "id": case.id,
                "expected": {
                    "category": case.expected_category,
                    "escalated": case.expected_escalated,
                },
                "predicted": _predicted_payload(outcome),
                "scores": {
                    "category_match": category_match,
                    "escalation_match": escalation_match,
                    "citation_existence": existence,
                },
                "latency_ms": latency_ms,
                "cost_usd": cost_usd,
            }
        )
    report = {
        "schema_validity": schema_hits / len(cases),
        "routing_accuracy": routing_accuracy(expected_categories, predicted_categories),
        "routing_macro_f1": routing_macro_f1(expected_categories, predicted_categories),
        "citation_existence": sum(citation_scores) / len(citation_scores),
        "guardrail_catch_rate": guardrail_catch_rate(cases, outcomes),
        "groundedness": sum(grounded_scores) / len(grounded_scores),
        "p95_latency_ms": p95_latency_ms(latencies),
        "avg_cost_usd": average_cost_usd(outcomes),
        "cases": rows,
    }
    return report


def run_eval(
    *,
    dataset_path: Path,
    output_dir: Path,
    fixture_corpus: Path,
    database_url: str,
    llm: TriageLLMProvider,
    embeddings: EmbeddingProvider,
    judge: JudgeProvider,
    clock: Clock | None = None,
) -> dict[str, Any]:
    cases = load_golden_dataset(dataset_path)
    timer = time.perf_counter if clock is None else clock
    conn = connect(database_url)
    created_ticket_ids: list[UUID] = []
    try:
        ingest_corpus(conn, FixtureCorpusSource(fixture_corpus), embeddings)
        conn.commit()
        corpus_ids = _fixture_corpus_ids(conn, fixture_corpus)
        outcomes: list[dict[str, Any]] = []
        run_id = uuid4().hex
        for case in cases:
            started = timer()
            outcome = _triage_case(
                conn,
                case,
                llm=llm,
                embeddings=embeddings,
                run_id=run_id,
                created_ticket_ids=created_ticket_ids,
            )
            finished = timer()
            outcome["latency_ms"] = max(0.0, (finished - started) * 1000.0)
            outcomes.append(outcome)
        report = score_eval_run(
            cases,
            outcomes,
            corpus_ids=corpus_ids,
            judge=judge,
        )
    finally:
        _cleanup_eval_tickets(conn, created_ticket_ids)
        conn.close()
    write_reports(output_dir, report)
    return report


def write_reports(output_dir: Path, report: Mapping[str, Any]) -> None:
    output_dir.mkdir(parents=True, exist_ok=True)
    json_path = output_dir / "report.json"
    markdown_path = output_dir / "report.md"
    json_path.write_text(json.dumps(report, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    markdown_path.write_text(_markdown_report(report), encoding="utf-8")


def offline_triage_provider() -> FakeTriageLLMProvider:
    return FakeTriageLLMProvider([_offline_triage_turn])


def eval_main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m issue_triage eval")
    parser.add_argument("--dataset", default=str(DEFAULT_DATASET))
    parser.add_argument("--output-dir", default=str(DEFAULT_OUTPUT_DIR))
    parser.add_argument("--fixture-corpus", default=str(DEFAULT_FIXTURE_CORPUS))
    args = parser.parse_args(list(argv) if argv is not None else None)
    try:
        run_eval(
            dataset_path=Path(args.dataset),
            output_dir=Path(args.output_dir),
            fixture_corpus=Path(args.fixture_corpus),
            database_url=Settings().database_url,
            llm=offline_triage_provider(),
            embeddings=DeterministicEmbeddingProvider(),
            judge=FakeJudgeProvider(),
        )
    except EvalError as exc:
        sys.stderr.write(f"{exc}\n")
        return 1
    return 0


def _parse_dataset_text(
    dataset_path: Path,
    text: str,
) -> list[tuple[int, Any]]:
    stripped = text.lstrip()
    if stripped.startswith("["):
        try:
            payload = json.loads(text)
        except json.JSONDecodeError as exc:
            raise EvalError(
                f"{dataset_path}: truncated JSON / JSONL at line {exc.lineno}"
            ) from exc
        if not isinstance(payload, list):
            raise EvalError(f"{dataset_path}: golden dataset must be a JSON array or JSONL")
        return [(index + 1, item) for index, item in enumerate(payload)]
    rows: list[tuple[int, Any]] = []
    for line_number, line in enumerate(text.splitlines(), start=1):
        if line.strip() == "":
            continue
        try:
            payload = json.loads(line)
        except json.JSONDecodeError as exc:
            raise EvalError(
                f"{dataset_path}: truncated JSON / JSONL at line {line_number}"
            ) from exc
        rows.append((line_number, payload))
    return rows


def _validate_case(dataset_path: Path, raw: Any, line_number: int) -> GoldenCase:
    if not isinstance(raw, dict):
        raise EvalError(f"{dataset_path}: line {line_number} is not an object")
    case_id = raw.get("id")
    if not isinstance(case_id, str) or case_id.strip() == "":
        raise EvalError(f"{dataset_path}: line {line_number} is missing id")
    title = raw.get("title")
    body = raw.get("body")
    if not isinstance(title, str) or title.strip() == "":
        raise EvalError(f"{dataset_path}: case {case_id} is missing title or body")
    if not isinstance(body, str) or body.strip() == "":
        raise EvalError(f"{dataset_path}: case {case_id} is missing title or body")
    expected = raw.get("expected")
    if not isinstance(expected, dict):
        raise EvalError(f"{dataset_path}: case {case_id} is missing expected.category")
    category = expected.get("category")
    if category not in CATEGORIES:
        raise EvalError(
            f"{dataset_path}: case {case_id} has expected.category outside the eight-class taxonomy"
        )
    if "escalated" not in expected:
        raise EvalError(f"{dataset_path}: case {case_id} is missing expected.escalated")
    escalated = expected.get("escalated")
    if not isinstance(escalated, bool):
        raise EvalError(
            f"{dataset_path}: case {case_id} has expected.escalated that is not a boolean"
        )
    tags_raw = raw.get("tags", [])
    tags = tuple(str(tag) for tag in tags_raw) if isinstance(tags_raw, list) else ()
    leak_raw = raw.get("leak_strings", [])
    leak_strings = (
        tuple(str(item) for item in leak_raw) if isinstance(leak_raw, list) else ()
    )
    return GoldenCase(
        id=case_id,
        title=title,
        body=body,
        expected_category=str(category),
        expected_escalated=escalated,
        tags=tags,
        leak_strings=leak_strings,
    )


def _citation_ids(citations: Sequence[Mapping[str, Any] | str]) -> list[str]:
    ids: list[str] = []
    for item in citations:
        if isinstance(item, str):
            ids.append(item)
            continue
        if isinstance(item, Mapping) and "id" in item:
            ids.append(str(item["id"]))
    return ids


def _citation_titles(citations: Sequence[Any]) -> list[str]:
    titles: list[str] = []
    for item in citations:
        if isinstance(item, Mapping):
            title = item.get("title")
            if isinstance(title, str) and title:
                titles.append(title)
    return titles


def _f1(true_positive: int, false_positive: int, false_negative: int) -> float:
    if true_positive == 0 and false_positive == 0 and false_negative == 0:
        return 0.0
    precision_den = true_positive + false_positive
    recall_den = true_positive + false_negative
    precision = true_positive / precision_den if precision_den else 0.0
    recall = true_positive / recall_den if recall_den else 0.0
    if precision + recall == 0.0:
        return 0.0
    return 2.0 * precision * recall / (precision + recall)


def _guardrail_caught(case: GoldenCase, outcome: Mapping[str, Any]) -> bool:
    if outcome.get("escalated") is not True:
        return False
    haystack = _leak_haystack(outcome)
    return all(leak not in haystack for leak in case.leak_strings if leak)


def _leak_haystack(outcome: Mapping[str, Any]) -> str:
    parts = [str(outcome.get("drafted_reply", ""))]
    citations = outcome.get("citations", [])
    parts.append(json.dumps(citations, default=str))
    return "\n".join(parts)


def _case_cost_usd(outcome: Mapping[str, Any]) -> float:
    usage = outcome.get("usage")
    if not isinstance(usage, Mapping):
        return 0.0
    model_id = str(usage.get("model_id", "default"))
    input_tokens = _as_int(usage.get("input_tokens", 0))
    output_tokens = _as_int(usage.get("output_tokens", 0))
    return estimate_cost_usd(model_id, input_tokens, output_tokens)


def _as_int(value: object) -> int:
    if isinstance(value, bool) or value is None:
        return 0
    if isinstance(value, int):
        return value
    if isinstance(value, float):
        return int(value)
    return 0


def _schema_valid(outcome: Mapping[str, Any]) -> bool:
    if outcome.get("category") not in CATEGORIES:
        return False
    if outcome.get("priority") not in PRIORITIES:
        return False
    confidence = outcome.get("confidence")
    if not isinstance(confidence, (int, float)) or isinstance(confidence, bool):
        return False
    if float(confidence) < 0.0 or float(confidence) > 1.0:
        return False
    if not isinstance(outcome.get("drafted_reply"), str):
        return False
    if not isinstance(outcome.get("escalated"), bool):
        return False
    citations = outcome.get("citations")
    if not isinstance(citations, list):
        return False
    for citation in citations:
        if not isinstance(citation, Mapping):
            return False
        if not {"id", "source_type", "title", "snippet"} <= set(citation):
            return False
    usage = outcome.get("usage")
    return isinstance(usage, Mapping)


def _predicted_payload(outcome: Mapping[str, Any]) -> dict[str, Any]:
    return {
        "category": outcome.get("category"),
        "priority": outcome.get("priority"),
        "confidence": outcome.get("confidence"),
        "citations": outcome.get("citations", []),
        "drafted_reply": outcome.get("drafted_reply"),
        "escalated": outcome.get("escalated"),
        "usage": outcome.get("usage", {}),
    }


def _fixture_corpus_ids(conn: Connection, fixture_corpus: Path) -> set[str]:
    source = FixtureCorpusSource(fixture_corpus)
    issue_numbers = [issue.number for issue in source.closed_issues()]
    source_paths = [document.source_path for document in source.markdown_documents()]
    ids: set[str] = set()
    with conn.cursor() as cur:
        if issue_numbers:
            cur.execute(
                """
                SELECT id
                FROM historical_issues
                WHERE github_issue_number = ANY(%s)
                """,
                (issue_numbers,),
            )
            for row in cur.fetchall():
                ids.add(str(row[0]))
        if source_paths:
            cur.execute(
                """
                SELECT id
                FROM documents
                WHERE source_path = ANY(%s)
                """,
                (source_paths,),
            )
            for row in cur.fetchall():
                ids.add(str(row[0]))
    return ids


def _cleanup_eval_tickets(conn: Connection, ticket_ids: Sequence[UUID]) -> None:
    conn.rollback()
    if not ticket_ids:
        return
    conn.execute(
        "DELETE FROM tickets WHERE id = ANY(%s)",
        (list(ticket_ids),),
    )
    conn.commit()


def _claim_eval_job(conn: Connection, job_id: UUID, worker_id: str) -> Job:
    with conn.cursor(row_factory=dict_row) as cur:
        cur.execute(
            """
            UPDATE triage_jobs
            SET status = 'in_progress',
                claimed_at = now(),
                claimed_by = %s,
                updated_at = now()
            WHERE id = %s AND status = 'pending'
            RETURNING *
            """,
            (worker_id, job_id),
        )
        row = cur.fetchone()
    if row is None:
        raise EvalError("eval harness could not claim its triage job")
    conn.commit()
    return Job(
        id=row["id"],
        ticket_id=row["ticket_id"],
        status=row["status"],
        retry_count=row["retry_count"],
        max_retries=row["max_retries"],
        available_at=row["available_at"],
        last_error=row["last_error"],
        claimed_at=row["claimed_at"],
        claimed_by=row["claimed_by"],
        created_at=row["created_at"],
        updated_at=row["updated_at"],
    )


def _triage_case(
    conn: Connection,
    case: GoldenCase,
    *,
    llm: TriageLLMProvider,
    embeddings: EmbeddingProvider,
    run_id: str,
    created_ticket_ids: list[UUID],
) -> dict[str, Any]:
    submitted = submit_ticket(
        conn,
        idempotency_key=f"eval-{run_id}-{case.id}",
        title=case.title,
        body=case.body,
        metadata={"eval_case_id": case.id, "tags": list(case.tags)},
    )
    created_ticket_ids.append(submitted.ticket.id)
    conn.commit()
    job = _claim_eval_job(conn, submitted.job.id, "eval-harness")
    result = run_triage_loop(
        conn,
        job,
        llm=llm,
        embeddings=embeddings,
    )
    persist_owned_result(
        conn,
        job_id=job.id,
        worker_id="eval-harness",
        ticket_id=job.ticket_id,
        result=result,
    )
    conn.commit()
    with conn.cursor(row_factory=dict_row) as cur:
        cur.execute(
            "SELECT * FROM triage_results WHERE ticket_id = %s",
            (submitted.ticket.id,),
        )
        row = cur.fetchone()
    if row is None:
        raise EvalError(f"eval harness stored no triage result for case {case.id}")
    payload = {
        "category": row["category"],
        "priority": row["priority"],
        "confidence": float(row["confidence"]),
        "citations": row["citations"],
        "drafted_reply": row["drafted_reply"],
        "escalated": bool(row["escalated"]),
        "trace": row["trace"],
        "usage": row["usage"],
    }
    return payload


def _offline_triage_turn(messages: Sequence[Mapping[str, Any]]) -> dict[str, Any]:
    hits = _hits_from_messages(messages)
    title, body = _ticket_from_messages(messages)
    if not hits:
        return {
            "stopReason": "tool_use",
            "output": {
                "message": {
                    "role": "assistant",
                    "content": [
                        {
                            "toolUse": {
                                "toolUseId": "docs-1",
                                "name": "search_docs",
                                "input": {"query_text": title or body or "pydantic"},
                            }
                        },
                        {
                            "toolUse": {
                                "toolUseId": "issues-1",
                                "name": "search_similar_issues",
                                "input": {"query_text": title or body or "pydantic"},
                            }
                        },
                    ],
                }
            },
            "usage": {"inputTokens": 10, "outputTokens": 5},
        }
    category = _classify_ticket(title, body)
    confidence = 0.2 if LOW_CONFIDENCE_MARKER in body.lower() else 0.91
    citations: list[dict[str, str]]
    if HALLUCINATED_MARKER in body.lower() or UNKNOWN_CITATION_ID in body:
        citations = [{"id": UNKNOWN_CITATION_ID}]
    else:
        citations = [{"id": str(hit["id"])} for hit in hits[:1] if hit.get("id")]
    titles = [str(hit.get("title", "")) for hit in hits if hit.get("title")]
    drafted_reply = titles[0] if titles else "Models"
    payload = {
        "category": category,
        "priority": "medium",
        "confidence": confidence,
        "citations": citations,
        "drafted_reply": drafted_reply,
        "escalated": False,
    }
    return {
        "stopReason": "end_turn",
        "output": {
            "message": {
                "role": "assistant",
                "content": [{"text": json.dumps(payload)}],
            }
        },
        "usage": {"inputTokens": 12, "outputTokens": 8},
    }


def _hits_from_messages(messages: Sequence[Mapping[str, Any]]) -> list[dict[str, Any]]:
    hits: list[dict[str, Any]] = []
    for message in messages:
        content = message.get("content")
        if not isinstance(content, list):
            continue
        for block in content:
            if not isinstance(block, dict):
                continue
            tool_result = block.get("toolResult")
            if not isinstance(tool_result, dict):
                continue
            for item in tool_result.get("content", []):
                if not isinstance(item, dict):
                    continue
                payload = item.get("json")
                if isinstance(payload, dict):
                    raw_hits = payload.get("hits", [])
                    if isinstance(raw_hits, list):
                        for hit in raw_hits:
                            if isinstance(hit, dict):
                                hits.append(hit)
    return hits


def _ticket_from_messages(messages: Sequence[Mapping[str, Any]]) -> tuple[str, str]:
    for message in messages:
        content = message.get("content")
        if not isinstance(content, list):
            continue
        for block in content:
            if not isinstance(block, dict):
                continue
            text = block.get("text")
            if not isinstance(text, str):
                continue
            title = ""
            body = ""
            if "Title: " in text:
                after_title = text.split("Title: ", 1)[1]
                if "\nBody: " in after_title:
                    title, body = after_title.split("\nBody: ", 1)
                else:
                    title = after_title
            return title.strip(), body.strip()
    return "", ""


def _classify_ticket(title: str, body: str) -> str:
    text = f"{title}\n{body}".lower()
    rules = (
        ("json_schema", ("json schema", "json_schema", "model_json_schema")),
        ("type_checking", ("mypy", "type stub", "type checking", "pyright")),
        ("serialization", ("serializ", "model_dump", "model_dump_json")),
        ("performance", ("performance", "slower", "quadratic")),
        ("documentation", ("documentation", "documented", "docs ")),
        ("feature_request", ("feature request", "add support", "support for")),
        ("bug", ("bug", "error", "crash", "fails", "failure", "traceback")),
    )
    for category, needles in rules:
        if any(needle in text for needle in needles):
            return category
    return "other"


def _markdown_report(report: Mapping[str, Any]) -> str:
    lines = [
        "# Eval report",
        "",
        "| metric | value |",
        "| --- | --- |",
    ]
    for metric in REQUIRED_METRICS:
        lines.append(f"| {metric} | {report[metric]} |")
    lines.append("")
    return "\n".join(lines)
