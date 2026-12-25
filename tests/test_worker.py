from __future__ import annotations

import json
import threading
from datetime import timedelta
from typing import Any
from uuid import UUID

import psycopg
import pytest
from fastapi.testclient import TestClient
from psycopg import Connection

from fixtures_m7 import (
    DOC_TITLE,
    EMBEDDINGS,
    ISSUE_TITLE,
    always_tool_turn,
    claim_as,
    connect_worker,
    conversation_contains_hit_fields,
    count_triage_results,
    db_now,
    expire_lease,
    fetch_job,
    fetch_triage_result,
    final_json_from_tools,
    hits_from_messages,
    insert_existing_triage_result,
    parallel_tool_use_turn,
    run_worker,
    seed_matching_corpus,
    stored_payload,
    submit_pending_ticket,
    text_turn,
    tool_result_payloads,
    tool_use_turn,
    triage_json,
)
from fixtures_m7 import api_client as api_client
from fixtures_m7 import api_db as api_db
from fixtures_m7 import worker_conn as worker_conn
from issue_triage.llm import FakeTriageLLMProvider, TransientLLMError
from issue_triage.pricing import estimate_cost_usd
from issue_triage.queue import claim_jobs
from issue_triage.worker import persist_owned_result, poll_once, transient_backoff_seconds


def _payload(conn: Connection, ticket_id: UUID) -> dict[str, Any]:
    row = fetch_triage_result(conn, ticket_id)
    assert row is not None
    return stored_payload(row)


def test_a_claimed_job_is_completed_with_schema_validated_triage_output(
    worker_conn: Connection,
) -> None:
    ids = seed_matching_corpus(worker_conn)
    worker_conn.commit()
    ticket_id, job_id = submit_pending_ticket(worker_conn, idempotency_key="complete-1")
    llm = FakeTriageLLMProvider(
        [
            tool_use_turn("search_docs", {"query_text": "BaseModel extra"}, tool_use_id="docs-1"),
            tool_use_turn(
                "search_similar_issues",
                {"query_text": "json schema extra fields"},
                tool_use_id="issues-1",
            ),
            final_json_from_tools(
                category="json_schema",
                priority="high",
                confidence=0.9,
                drafted_reply="Forbid extra fields on the model.",
            ),
        ]
    )
    processed = run_worker(worker_conn, llm)
    assert processed is not None
    job = fetch_job(worker_conn, job_id)
    assert job["status"] == "completed"
    assert job["last_error"] is None
    payload = _payload(worker_conn, ticket_id)
    assert payload["category"] == "json_schema"
    assert payload["priority"] == "high"
    assert payload["confidence"] == pytest.approx(0.9)
    assert payload["drafted_reply"] == "Forbid extra fields on the model."
    assert payload["escalated"] is False
    citations = payload["citations"]
    assert isinstance(citations, list)
    assert citations
    cited_ids = {str(item["id"]) for item in citations}
    assert str(ids["document_id"]) in cited_ids or str(ids["issue_id"]) in cited_ids
    for citation in citations:
        assert set(citation) >= {"id", "source_type", "title", "snippet"}
        assert citation["source_type"] in {"document", "historical_issue"}
        assert isinstance(citation["title"], str)
        assert isinstance(citation["snippet"], str)
        assert len(citation["snippet"]) <= 240
        if str(citation["id"]) == str(ids["document_id"]):
            assert citation["source_type"] == "document"
            assert citation["title"] == DOC_TITLE
        if str(citation["id"]) == str(ids["issue_id"]):
            assert citation["source_type"] == "historical_issue"
            assert citation["title"] == ISSUE_TITLE
    trace = payload["trace"]
    tool_names = {"search_docs", "search_similar_issues"}
    tool_trace = [step for step in trace if step["name"] in tool_names]
    assert [step["name"] for step in tool_trace] == ["search_docs", "search_similar_issues"]
    assert tool_trace[0]["arguments"] == {"query_text": "BaseModel extra"}
    assert tool_trace[1]["arguments"] == {"query_text": "json schema extra fields"}
    for step in tool_trace:
        assert isinstance(step["duration_ms"], int)
        assert step["duration_ms"] >= 0
        assert "error" in step
    usage = payload["usage"]
    assert usage["model_id"] == "fake-triage"
    assert isinstance(usage["input_tokens"], int)
    assert isinstance(usage["output_tokens"], int)
    assert usage["estimated_cost_usd"] == pytest.approx(
        estimate_cost_usd(
            usage["model_id"],
            usage["input_tokens"],
            usage["output_tokens"],
        ),
        abs=1e-9,
    )


def test_tools_are_invoked_with_the_models_arguments_and_results_are_fed_back(
    worker_conn: Connection,
) -> None:
    ids = seed_matching_corpus(worker_conn)
    worker_conn.commit()
    submit_pending_ticket(worker_conn, idempotency_key="tools-1")
    llm = FakeTriageLLMProvider(
        [
            tool_use_turn("search_docs", {"query_text": "BaseModel extra"}, tool_use_id="docs-1"),
            tool_use_turn(
                "search_similar_issues",
                {"query_text": "json schema extra fields"},
                tool_use_id="issues-1",
            ),
            final_json_from_tools(),
        ]
    )
    run_worker(worker_conn, llm)
    assert len(llm.calls) >= 3
    second = llm.calls[1]
    assert conversation_contains_hit_fields(second)
    second_hits = hits_from_messages(second["messages"])
    assert any(str(hit.get("id")) == str(ids["document_id"]) for hit in second_hits)
    assert any(hit.get("title") == DOC_TITLE for hit in second_hits)
    third = llm.calls[2]
    third_hits = hits_from_messages(third["messages"])
    assert any(str(hit.get("id")) == str(ids["issue_id"]) for hit in third_hits)
    assert any(hit.get("title") == ISSUE_TITLE for hit in third_hits)
    document_count = worker_conn.execute("SELECT count(*) FROM documents").fetchone()
    issue_count = worker_conn.execute("SELECT count(*) FROM historical_issues").fetchone()
    assert document_count is not None
    assert int(document_count[0]) == 1
    assert issue_count is not None
    assert int(issue_count[0]) == 1


def test_parallel_tool_results_are_sent_in_one_user_message(
    worker_conn: Connection,
) -> None:
    seed_matching_corpus(worker_conn)
    worker_conn.commit()
    submit_pending_ticket(worker_conn, idempotency_key="parallel-tools")
    llm = FakeTriageLLMProvider(
        [
            parallel_tool_use_turn(
                [
                    ("search_docs", {"query_text": "BaseModel extra"}, "docs-1"),
                    (
                        "search_similar_issues",
                        {"query_text": "json schema extra fields"},
                        "issues-1",
                    ),
                ]
            ),
            final_json_from_tools(),
        ]
    )
    run_worker(worker_conn, llm)
    assert len(llm.calls) >= 2
    follow_up = llm.calls[1]["messages"]
    roles = [message["role"] for message in follow_up]
    assert roles == ["user", "assistant", "user"]
    trailing = follow_up[-1]
    assert trailing["role"] == "user"
    tool_results = [
        block["toolResult"]
        for block in trailing["content"]
        if isinstance(block, dict) and "toolResult" in block
    ]
    assert [item["toolUseId"] for item in tool_results] == ["docs-1", "issues-1"]


def test_an_unknown_tool_name_returns_a_structured_tool_error_and_does_not_crash(
    worker_conn: Connection,
) -> None:
    seed_matching_corpus(worker_conn)
    worker_conn.commit()
    ticket_id, job_id = submit_pending_ticket(worker_conn, idempotency_key="unknown-tool")
    llm = FakeTriageLLMProvider(
        [
            tool_use_turn("not_a_tool", {"query_text": "BaseModel extra"}, tool_use_id="bad-1"),
            final_json_from_tools(
                cite_tools=False,
                category="other",
                priority="low",
                confidence=0.1,
            ),
        ]
    )
    run_worker(worker_conn, llm)
    assert len(llm.calls) >= 2
    payloads = tool_result_payloads(llm.calls[1])
    assert payloads
    error_payload = payloads[0]
    assert isinstance(error_payload, dict)
    assert error_payload["error"]["code"] == "unknown_tool"
    assert isinstance(error_payload["error"]["message"], str)
    job = fetch_job(worker_conn, job_id)
    assert job["status"] != "dead_letter"
    assert job["status"] == "completed"
    payload = _payload(worker_conn, ticket_id)
    assert payload["category"] in {
        "bug",
        "feature_request",
        "documentation",
        "json_schema",
        "type_checking",
        "performance",
        "serialization",
        "other",
    }


def test_invalid_tool_arguments_return_a_structured_tool_error_and_do_not_crash(
    worker_conn: Connection,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    seed_matching_corpus(worker_conn)
    worker_conn.commit()
    invoked: list[dict[str, Any]] = []

    def tracking_search(*args: Any, **kwargs: Any) -> Any:
        invoked.append({"args": args, "kwargs": kwargs})
        raise AssertionError("hybrid_search must not run with invalid tool arguments")

    monkeypatch.setattr("issue_triage.worker.hybrid_search", tracking_search)
    for index, arguments in enumerate(({"query_text": 123}, {})):
        ticket_id, job_id = submit_pending_ticket(
            worker_conn,
            idempotency_key=f"invalid-args-{index}",
        )
        llm = FakeTriageLLMProvider(
            [
                tool_use_turn("search_docs", arguments, tool_use_id="bad-args"),
                final_json_from_tools(
                    cite_tools=False,
                    category="other",
                    priority="low",
                    confidence=0.2,
                ),
            ]
        )
        run_worker(worker_conn, llm)
        assert invoked == []
        payloads = tool_result_payloads(llm.calls[1])
        assert payloads
        error_payload = payloads[0]
        assert error_payload["error"]["code"] == "invalid_tool_arguments"
        assert isinstance(error_payload["error"]["message"], str)
        assert error_payload["error"]["field"] == "query_text"
        job = fetch_job(worker_conn, job_id)
        assert job["status"] == "completed"
        payload = _payload(worker_conn, ticket_id)
        assert payload["category"] == "other"


def test_the_tool_call_loop_stops_at_the_cap_with_explicit_fallback_values(
    worker_conn: Connection,
) -> None:
    seed_matching_corpus(worker_conn)
    worker_conn.commit()
    ticket_id, job_id = submit_pending_ticket(worker_conn, idempotency_key="tool-cap")
    llm = FakeTriageLLMProvider([always_tool_turn("search_docs")])
    run_worker(worker_conn, llm)
    assert len(llm.calls) == 8
    job = fetch_job(worker_conn, job_id)
    assert job["status"] == "completed"
    payload = _payload(worker_conn, ticket_id)
    assert payload["category"] == "other"
    assert payload["priority"] == "low"
    assert payload["confidence"] == pytest.approx(0.0)
    assert payload["escalated"] is True
    assert payload["citations"] == []
    json.dumps(payload)


def test_transient_llm_failure_triggers_fail_job_with_exponential_backoff(
    worker_conn: Connection,
) -> None:
    cases = ((0, 1.0), (5, 32.0), (10, 60.0))
    for retry_count, expected_backoff in cases:
        ticket_id, job_id = submit_pending_ticket(
            worker_conn,
            idempotency_key=f"llm-backoff-{retry_count}",
            retry_count=retry_count,
            max_retries=20,
        )
        llm = FakeTriageLLMProvider([TransientLLMError("timeout 429")])
        before = db_now(worker_conn)
        run_worker(worker_conn, llm)
        job = fetch_job(worker_conn, job_id)
        after = db_now(worker_conn)
        assert job["status"] == "failed"
        assert job["retry_count"] == retry_count + 1
        assert job["last_error"]
        assert job["available_at"] >= before + timedelta(seconds=expected_backoff - 0.5)
        assert job["available_at"] <= after + timedelta(seconds=expected_backoff + 0.5)
        assert count_triage_results(worker_conn, ticket_id) == 0
        assert transient_backoff_seconds(retry_count) == pytest.approx(expected_backoff)


def test_transient_tool_failure_triggers_fail_job_with_backoff(
    worker_conn: Connection,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    seed_matching_corpus(worker_conn)
    worker_conn.commit()
    ticket_id, job_id = submit_pending_ticket(worker_conn, idempotency_key="tool-fail")

    def boom(*_args: Any, **_kwargs: Any) -> Any:
        raise psycopg.OperationalError("transient database error")

    monkeypatch.setattr("issue_triage.worker.hybrid_search", boom)
    llm = FakeTriageLLMProvider(
        [tool_use_turn("search_docs", {"query_text": "BaseModel extra"})]
    )
    before = db_now(worker_conn)
    run_worker(worker_conn, llm)
    job = fetch_job(worker_conn, job_id)
    after = db_now(worker_conn)
    assert job["status"] == "failed"
    assert job["last_error"]
    expected_backoff = 1.0
    assert job["available_at"] >= before + timedelta(seconds=expected_backoff - 0.5)
    assert job["available_at"] <= after + timedelta(seconds=expected_backoff + 0.5)
    assert count_triage_results(worker_conn, ticket_id) == 0


def test_invalid_json_on_the_first_try_followed_by_valid_json_on_retry_persists_the_valid_result(
    worker_conn: Connection,
) -> None:
    seed_matching_corpus(worker_conn)
    worker_conn.commit()
    ticket_id, job_id = submit_pending_ticket(worker_conn, idempotency_key="json-retry-ok")
    llm = FakeTriageLLMProvider(
        [
            tool_use_turn("search_docs", {"query_text": "BaseModel extra"}),
            text_turn("this is not json"),
            final_json_from_tools(category="bug", escalated=False, drafted_reply="Retry reply"),
        ]
    )
    run_worker(worker_conn, llm)
    assert len(llm.calls) == 3
    job = fetch_job(worker_conn, job_id)
    assert job["status"] == "completed"
    payload = _payload(worker_conn, ticket_id)
    assert payload["category"] == "bug"
    assert payload["escalated"] is False
    assert payload["drafted_reply"] == "Retry reply"


def test_invalid_json_is_retried_once_then_escalated_without_persisting_corrupted_output(
    worker_conn: Connection,
) -> None:
    seed_matching_corpus(worker_conn)
    worker_conn.commit()
    ticket_id, job_id = submit_pending_ticket(worker_conn, idempotency_key="json-retry-fail")
    llm = FakeTriageLLMProvider(
        [
            text_turn("{not valid"),
            text_turn("still not json"),
        ]
    )
    run_worker(worker_conn, llm)
    assert len(llm.calls) == 2
    job = fetch_job(worker_conn, job_id)
    assert job["status"] == "completed"
    payload = _payload(worker_conn, ticket_id)
    assert payload["escalated"] is True
    assert payload["category"] == "other"
    stored = json.dumps(payload)
    assert "{not valid" not in stored
    assert "still not json" not in stored


def test_invalid_schema_unknown_category_bad_confidence_is_retried_once_then_escalated(
    worker_conn: Connection,
) -> None:
    invalid_payloads = (
        triage_json(category="not-a-class", confidence=0.9),
        triage_json(category="bug", confidence=1.5),
    )
    for index, invalid in enumerate(invalid_payloads):
        ticket_id, job_id = submit_pending_ticket(
            worker_conn,
            idempotency_key=f"schema-retry-{index}",
        )
        llm = FakeTriageLLMProvider([text_turn(invalid), text_turn(invalid)])
        run_worker(worker_conn, llm)
        assert len(llm.calls) == 2
        job = fetch_job(worker_conn, job_id)
        assert job["status"] == "completed"
        payload = _payload(worker_conn, ticket_id)
        assert payload["escalated"] is True
        assert payload["category"] == "other"
        assert payload["category"] != "not-a-class"
        assert payload["confidence"] <= 1.0


def test_the_worker_claims_with_for_update_skip_locked_and_does_not_double_process(
    migrated_database: str,
    worker_conn: Connection,
) -> None:
    seed_matching_corpus(worker_conn)
    worker_conn.commit()
    ticket_id, job_id = submit_pending_ticket(worker_conn, idempotency_key="skip-locked")
    barrier = threading.Barrier(2)
    outcomes: list[Any] = []
    errors: list[BaseException] = []

    def run_once(worker_id: str) -> None:
        conn = connect_worker(migrated_database)
        try:
            llm = FakeTriageLLMProvider(
                [
                    tool_use_turn("search_docs", {"query_text": "BaseModel extra"}),
                    final_json_from_tools(),
                ]
            )
            barrier.wait(timeout=10)
            outcomes.append(poll_once(conn, worker_id=worker_id, llm=llm, embeddings=EMBEDDINGS))
        except BaseException as exc:
            errors.append(exc)
        finally:
            conn.close()

    threads = [
        threading.Thread(target=run_once, args=("worker-a",)),
        threading.Thread(target=run_once, args=("worker-b",)),
    ]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(timeout=15)
    assert errors == []
    claimed = [item for item in outcomes if item is not None]
    empty = [item for item in outcomes if item is None]
    assert len(claimed) == 1
    assert len(empty) == 1
    job = fetch_job(worker_conn, job_id)
    assert job["status"] == "completed"
    assert count_triage_results(worker_conn, ticket_id) == 1


def test_a_retried_job_upserts_triage_results_on_ticket_id(
    worker_conn: Connection,
) -> None:
    seed_matching_corpus(worker_conn)
    worker_conn.commit()
    ticket_id, job_id = submit_pending_ticket(worker_conn, idempotency_key="upsert-1")
    insert_existing_triage_result(worker_conn, ticket_id, category="bug", drafted_reply="old")
    llm = FakeTriageLLMProvider(
        [
            tool_use_turn("search_docs", {"query_text": "BaseModel extra"}),
            final_json_from_tools(
                category="json_schema",
                drafted_reply="latest validated payload",
            ),
        ]
    )
    run_worker(worker_conn, llm)
    assert count_triage_results(worker_conn, ticket_id) == 1
    payload = _payload(worker_conn, ticket_id)
    assert payload["category"] == "json_schema"
    assert payload["drafted_reply"] == "latest validated payload"
    job = fetch_job(worker_conn, job_id)
    assert job["status"] == "completed"


def test_an_empty_search_result_set_still_produces_a_schema_valid_result(
    worker_conn: Connection,
) -> None:
    ticket_id, job_id = submit_pending_ticket(
        worker_conn,
        idempotency_key="empty-search",
        title="zzzz-no-corpus-match",
        body="zzzz-no-corpus-match",
    )
    llm = FakeTriageLLMProvider(
        [
            tool_use_turn("search_docs", {"query_text": "zzzz-no-corpus-match"}),
            final_json_from_tools(
                category="other",
                priority="low",
                confidence=0.1,
                cite_tools=True,
                drafted_reply="No matching documents were found.",
            ),
        ]
    )
    run_worker(worker_conn, llm)
    job = fetch_job(worker_conn, job_id)
    assert job["status"] == "completed"
    payload = _payload(worker_conn, ticket_id)
    assert payload["citations"] == []


def test_token_and_model_metadata_come_from_the_provider_usage_object_and_pricing_py(
    worker_conn: Connection,
    api_client: TestClient,
) -> None:
    ticket_id, job_id = submit_pending_ticket(worker_conn, idempotency_key="usage-1")
    llm = FakeTriageLLMProvider(
        [
            text_turn(
                triage_json(
                    category="other",
                    priority="low",
                    confidence=0.2,
                    citations=[],
                    drafted_reply="usage reply",
                ),
                input_tokens=100,
                output_tokens=40,
            )
        ],
        model_id="fake-triage",
    )
    run_worker(worker_conn, llm)
    job = fetch_job(worker_conn, job_id)
    assert job["status"] == "completed"
    payload = _payload(worker_conn, ticket_id)
    assert payload["usage"]["model_id"] == "fake-triage"
    assert payload["usage"]["input_tokens"] == 100
    assert payload["usage"]["output_tokens"] == 40
    assert payload["usage"]["estimated_cost_usd"] == pytest.approx(0.00018, abs=1e-9)
    response = api_client.get(f"/tickets/{ticket_id}")
    assert response.status_code == 200
    triage_result = response.json()["triage_result"]
    assert triage_result["usage"] == payload["usage"]
    assert triage_result["category"] == payload["category"]
    assert triage_result["priority"] == payload["priority"]
    assert triage_result["confidence"] == pytest.approx(payload["confidence"])
    assert triage_result["citations"] == payload["citations"]
    assert triage_result["drafted_reply"] == payload["drafted_reply"]
    assert triage_result["escalated"] == payload["escalated"]
    assert triage_result["trace"] == payload["trace"]


def test_get_tickets_id_joins_triage_results_when_present_and_stays_null_otherwise(
    worker_conn: Connection,
    api_client: TestClient,
) -> None:
    seed_matching_corpus(worker_conn)
    worker_conn.commit()
    ticket_t, _job_t = submit_pending_ticket(worker_conn, idempotency_key="join-t")
    ticket_u, _job_u = submit_pending_ticket(
        worker_conn,
        idempotency_key="join-u",
        title="unrelated ticket",
        body="no result yet",
    )
    llm = FakeTriageLLMProvider(
        [
            tool_use_turn("search_docs", {"query_text": "BaseModel extra"}),
            final_json_from_tools(),
        ]
    )
    run_worker(worker_conn, llm)
    present = api_client.get(f"/tickets/{ticket_t}")
    missing = api_client.get(f"/tickets/{ticket_u}")
    assert present.status_code == 200
    assert missing.status_code == 200
    triage_result = present.json()["triage_result"]
    stored = _payload(worker_conn, ticket_t)
    assert triage_result["category"] == stored["category"]
    assert triage_result["priority"] == stored["priority"]
    assert triage_result["confidence"] == pytest.approx(stored["confidence"])
    assert triage_result["citations"] == stored["citations"]
    assert triage_result["drafted_reply"] == stored["drafted_reply"]
    assert triage_result["escalated"] == stored["escalated"]
    assert triage_result["trace"] == stored["trace"]
    assert triage_result["usage"] == stored["usage"]
    assert missing.json()["triage_result"] is None


def test_a_worker_whose_lease_was_reclaimed_does_not_overwrite_triage_results(
    worker_conn: Connection,
) -> None:
    seed_matching_corpus(worker_conn)
    worker_conn.commit()
    ticket_id, job_id = submit_pending_ticket(worker_conn, idempotency_key="stale-lease")
    claimed_a = claim_as(worker_conn, "a")
    expire_lease(worker_conn, job_id)
    claimed_b = claim_jobs(worker_conn, worker_id="b", batch_size=1, claim_timeout_seconds=300)
    worker_conn.commit()
    assert [job.id for job in claimed_b] == [job_id]
    result = {
        "category": "json_schema",
        "priority": "high",
        "confidence": 0.9,
        "citations": [],
        "drafted_reply": "from stale worker a",
        "escalated": False,
        "trace": [],
        "usage": {
            "model_id": "fake-triage",
            "input_tokens": 1,
            "output_tokens": 1,
            "estimated_cost_usd": 0.0,
        },
    }
    persist_owned_result(
        worker_conn,
        job_id=claimed_a.id,
        worker_id="a",
        ticket_id=ticket_id,
        result=result,
    )
    worker_conn.commit()
    job = fetch_job(worker_conn, job_id)
    assert job["status"] == "in_progress"
    assert job["claimed_by"] == "b"
    assert count_triage_results(worker_conn, ticket_id) == 0
    inspect = worker_conn.execute(
        "SELECT drafted_reply FROM triage_results WHERE ticket_id = %s",
        (ticket_id,),
    ).fetchone()
    assert inspect is None


def test_worker_idle_on_an_empty_queue_is_a_clean_no_op(
    worker_conn: Connection,
) -> None:
    llm = FakeTriageLLMProvider([text_turn(triage_json())])
    processed = poll_once(
        worker_conn,
        worker_id="idle-worker",
        llm=llm,
        embeddings=EMBEDDINGS,
    )
    assert processed is None
    assert llm.calls == []
    assert count_triage_results(worker_conn) == 0
    remaining_jobs = worker_conn.execute("SELECT count(*) FROM triage_jobs").fetchone()
    assert remaining_jobs is not None
    assert int(remaining_jobs[0]) == 0
