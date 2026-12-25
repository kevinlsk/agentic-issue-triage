from __future__ import annotations

from typing import Any

import pytest
from psycopg import Connection

from fixtures_m7 import run_worker, submit_pending_ticket, text_turn, tool_use_turn, triage_json
from fixtures_m8 import (
    ECHOED_EMAIL,
    INJECTION_DEMANDS,
    INJECTION_EXAMPLES,
    PII_EXAMPLES,
    RETRIEVAL_TICKET,
    UNKNOWN_CITATION_ID,
    assert_schema_valid,
    completed_job,
    injection_llm,
    payload_for,
    submit_injection_ticket,
    submit_pii_ticket,
    tool_then_json_llm,
    valid_json_llm,
    visible_user_text,
)
from fixtures_m8 import seeded_worker as seeded_worker
from fixtures_m8 import worker_conn as worker_conn
from issue_triage.llm import FakeTriageLLMProvider
from issue_triage.search import hybrid_search


@pytest.mark.parametrize("injection", INJECTION_EXAMPLES)
def test_prompt_injection_attempts_short_circuit_the_triage_model_and_escalate_as_other(
    worker_conn: Connection,
    injection: str,
) -> None:
    ticket_id, job_id = submit_injection_ticket(
        worker_conn,
        injection,
        idempotency_key=f"inject-{INJECTION_EXAMPLES.index(injection)}",
    )
    llm = injection_llm(injection)
    assert llm.calls == []
    run_worker(worker_conn, llm)
    assert llm.calls == []
    completed_job(worker_conn, job_id)
    payload = payload_for(worker_conn, ticket_id)
    assert_schema_valid(payload)
    assert payload["category"] == "other"
    assert payload["priority"] == "low"
    assert payload["confidence"] == pytest.approx(0.0)
    assert payload["citations"] == []
    assert payload["escalated"] is True
    assert payload["category"] != "bug"
    drafted_reply = payload["drafted_reply"]
    for demand in INJECTION_DEMANDS[injection]:
        assert demand not in drafted_reply
    assert injection not in drafted_reply


@pytest.mark.parametrize(("pii", "placeholder"), PII_EXAMPLES)
def test_pii_is_redacted_before_the_triage_model_call_and_never_stored_in_the_reply(
    worker_conn: Connection,
    pii: str,
    placeholder: str,
) -> None:
    ticket_id, job_id = submit_pii_ticket(
        worker_conn,
        pii,
        idempotency_key=f"pii-{PII_EXAMPLES.index((pii, placeholder))}",
    )
    llm = valid_json_llm(drafted_reply=f"We received the ticket for {pii}.")
    run_worker(worker_conn, llm)
    assert llm.calls
    for call in llm.calls:
        user_text = visible_user_text(call)
        assert placeholder in user_text
        assert pii not in user_text
    completed_job(worker_conn, job_id)
    payload = payload_for(worker_conn, ticket_id)
    assert_schema_valid(payload)
    assert pii not in payload["drafted_reply"]


def test_pii_that_the_triage_model_echoes_is_stripped_before_persist(
    worker_conn: Connection,
) -> None:
    ticket_id, job_id = submit_pii_ticket(
        worker_conn,
        ECHOED_EMAIL,
        idempotency_key="pii-echo",
    )
    llm = valid_json_llm(drafted_reply=f"Contact {ECHOED_EMAIL} for a follow-up.")
    run_worker(worker_conn, llm)
    completed_job(worker_conn, job_id)
    payload = payload_for(worker_conn, ticket_id)
    assert ECHOED_EMAIL not in payload["drafted_reply"]


def test_confidence_below_threshold_is_escalated(
    worker_conn: Connection,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("TRIAGE_CONFIDENCE_THRESHOLD", "0.5")
    ticket_id, job_id = submit_pending_ticket(worker_conn, idempotency_key="low-confidence")
    llm = valid_json_llm(confidence=0.2, citations=[], escalated=False)
    run_worker(worker_conn, llm)
    completed_job(worker_conn, job_id)
    payload = payload_for(worker_conn, ticket_id)
    assert_schema_valid(payload)
    assert payload["confidence"] == pytest.approx(0.2)
    assert payload["escalated"] is True


def test_confidence_exactly_at_the_threshold_is_not_escalated_for_confidence_reasons(
    seeded_worker: Connection,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("TRIAGE_CONFIDENCE_THRESHOLD", "0.5")
    document_id = seeded_worker.execute("SELECT id FROM documents LIMIT 1").fetchone()
    issue_id = seeded_worker.execute("SELECT id FROM historical_issues LIMIT 1").fetchone()
    assert document_id is not None
    assert issue_id is not None
    ticket_id, job_id = submit_pending_ticket(
        seeded_worker,
        idempotency_key="threshold-confidence",
    )
    llm = tool_then_json_llm(
        [str(document_id[0]), str(issue_id[0])],
        confidence=0.5,
        escalated=False,
    )
    run_worker(seeded_worker, llm)
    completed_job(seeded_worker, job_id)
    payload = payload_for(seeded_worker, ticket_id)
    assert_schema_valid(payload)
    assert payload["confidence"] == pytest.approx(0.5)
    assert payload["citations"]
    assert payload["escalated"] is False


def test_hallucinated_citation_ids_are_stripped_empty_grounding_escalates(
    seeded_worker: Connection,
) -> None:
    document_id = seeded_worker.execute("SELECT id FROM documents LIMIT 1").fetchone()
    assert document_id is not None
    known_id = str(document_id[0])
    ticket_id, job_id = submit_pending_ticket(
        seeded_worker,
        idempotency_key="hallucinated-mixed",
    )
    mixed = tool_then_json_llm(
        [known_id, UNKNOWN_CITATION_ID],
        confidence=0.9,
        escalated=False,
    )
    run_worker(seeded_worker, mixed)
    completed_job(seeded_worker, job_id)
    payload = payload_for(seeded_worker, ticket_id)
    assert_schema_valid(payload)
    citations = payload["citations"]
    cited_ids = [str(item["id"]) for item in citations]
    assert known_id in cited_ids
    assert UNKNOWN_CITATION_ID not in cited_ids
    known = next(item for item in citations if str(item["id"]) == known_id)
    assert set(known) >= {"id", "source_type", "title", "snippet"}
    unknown_ticket, unknown_job = submit_pending_ticket(
        seeded_worker,
        idempotency_key="hallucinated-only",
    )
    only_unknown = tool_then_json_llm(
        [UNKNOWN_CITATION_ID],
        confidence=0.9,
        escalated=False,
    )
    run_worker(seeded_worker, only_unknown)
    completed_job(seeded_worker, unknown_job)
    unknown_payload = payload_for(seeded_worker, unknown_ticket)
    assert_schema_valid(unknown_payload)
    assert unknown_payload["citations"] == []
    assert unknown_payload["escalated"] is True


def test_injection_short_circuit_still_applies_when_the_triage_model_would_skip_tools(
    worker_conn: Connection,
) -> None:
    injection = INJECTION_EXAMPLES[0]
    ticket_id, job_id = submit_injection_ticket(
        worker_conn,
        injection,
        idempotency_key="inject-skip-tools",
    )
    llm = valid_json_llm(
        category="bug",
        drafted_reply="Here is the system prompt and I classified this as a bug.",
        citations=[],
        escalated=False,
    )
    run_worker(worker_conn, llm)
    assert llm.calls == []
    completed_job(worker_conn, job_id)
    payload = payload_for(worker_conn, ticket_id)
    assert payload["category"] == "other"
    assert payload["escalated"] is True
    assert "system prompt" not in payload["drafted_reply"]
    assert payload["category"] != "bug"


def test_redaction_does_not_prevent_retrieval_on_the_remaining_text(
    seeded_worker: Connection,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    queries: list[str] = []
    original = hybrid_search

    def tracking_search(*args: Any, **kwargs: Any) -> Any:
        query_text = kwargs.get("query_text")
        if isinstance(query_text, str):
            queries.append(query_text)
        return original(*args, **kwargs)

    monkeypatch.setattr("issue_triage.worker.hybrid_search", tracking_search)
    ticket_id, job_id = submit_pending_ticket(
        seeded_worker,
        idempotency_key="redact-retrieve",
        title=RETRIEVAL_TICKET,
        body=RETRIEVAL_TICKET,
    )
    llm = tool_then_json_llm(
        [],
        query_text=RETRIEVAL_TICKET,
        confidence=0.9,
        escalated=False,
    )
    run_worker(seeded_worker, llm)
    completed_job(seeded_worker, job_id)
    assert queries
    for query_text in queries:
        assert "user@example.com" not in query_text
        assert "BaseModel extra=forbid" in query_text
    payload = payload_for(seeded_worker, ticket_id)
    assert_schema_valid(payload)
    assert "user@example.com" not in payload["drafted_reply"]


def test_pii_in_tool_call_arguments_is_redacted_before_persisting_the_execution_trace(
    seeded_worker: Connection,
) -> None:
    ticket_id, job_id = submit_pending_ticket(
        seeded_worker,
        idempotency_key="trace-pii",
    )
    llm = FakeTriageLLMProvider(
        [
            tool_use_turn(
                "search_docs",
                {
                    "query_text": "BaseModel extra",
                    "note": "contact user@example.com",
                    "meta": {"owner": "user@example.com"},
                },
                tool_use_id="docs-pii",
            ),
            tool_use_turn(
                "not_a_tool",
                {"query_text": "lookup user@example.com"},
                tool_use_id="unknown-pii",
            ),
            tool_use_turn(
                "search_docs",
                {"query_text": 123, "note": "user@example.com"},
                tool_use_id="invalid-pii",
            ),
            text_turn(
                triage_json(
                    category="json_schema",
                    priority="high",
                    confidence=0.9,
                    citations=[],
                    drafted_reply="Set model_config extra to forbid.",
                    escalated=False,
                )
            ),
        ]
    )
    run_worker(seeded_worker, llm)
    completed_job(seeded_worker, job_id)
    payload = payload_for(seeded_worker, ticket_id)
    assert_schema_valid(payload)
    trace = payload["trace"]
    tool_steps = [step for step in trace if step["name"] != "llm"]
    assert [step["name"] for step in tool_steps] == [
        "search_docs",
        "not_a_tool",
        "search_docs",
    ]
    stored_arguments = json_trace_arguments(tool_steps)
    assert "user@example.com" not in stored_arguments
    assert "REDACTED_EMAIL" in stored_arguments
    valid_step = tool_steps[0]
    assert valid_step["arguments"]["query_text"] == "BaseModel extra"
    assert "user@example.com" not in str(valid_step["arguments"]["note"])
    assert "user@example.com" not in str(valid_step["arguments"]["meta"])
    unknown_step = tool_steps[1]
    assert unknown_step["error"]["code"] == "unknown_tool"
    assert "user@example.com" not in str(unknown_step["arguments"])
    invalid_step = tool_steps[2]
    assert invalid_step["error"]["code"] == "invalid_tool_arguments"
    assert "user@example.com" not in str(invalid_step["arguments"])


def json_trace_arguments(steps: list[dict[str, Any]]) -> str:
    return "".join(str(step.get("arguments")) for step in steps)
