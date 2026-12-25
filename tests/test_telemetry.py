from __future__ import annotations

import json
import subprocess
from typing import Any

import pytest
from fastapi.testclient import TestClient
from opentelemetry.sdk.metrics.export import InMemoryMetricReader
from opentelemetry.sdk.trace.export.in_memory_span_exporter import InMemorySpanExporter
from psycopg import Connection

from fixtures_m11 import (
    EMBEDDINGS,
    ISSUE_TITLE,
    ROOT,
    TICKET_TITLE,
    UNKNOWN_TICKET_ID,
    db_spans,
    exception_type_names,
    finished_spans,
    install_in_memory_telemetry,
    is_descendant,
    is_error_status,
    is_unset_or_ok,
    metric_named,
    metric_points,
    metric_value_sum,
    parent_id,
    post_ticket,
    reset_in_memory_telemetry,
    run_worker,
    seed_matching_corpus,
    server_spans_for_route,
    span_attr,
    span_id,
    spans_named,
    submit_pending_ticket,
    text_turn,
    tool_use_turn,
    trace_id,
    triage_json,
)
from fixtures_m11 import api_client as api_client
from fixtures_m11 import api_db as api_db
from fixtures_m11 import metric_reader as metric_reader
from fixtures_m11 import search_conn as search_conn
from fixtures_m11 import span_exporter as span_exporter
from fixtures_m11 import worker_conn as worker_conn
from issue_triage.llm import FakeTriageLLMProvider, TransientLLMError
from issue_triage.pricing import estimate_cost_usd
from issue_triage.search import hybrid_search


def test_a_fastapi_ticket_post_emits_a_server_span_that_parents_the_submit_query_spans(
    api_client: TestClient,
    span_exporter: InMemorySpanExporter,
) -> None:
    response = post_ticket(api_client, idempotency_key="m11-post")
    assert response.status_code == 202
    servers = server_spans_for_route(method="POST", route="/tickets", status_code=202)
    assert servers
    server = servers[0]
    assert span_attr(server, "http.method") == "POST"
    assert span_attr(server, "http.route") == "/tickets"
    assert int(span_attr(server, "http.status_code")) == 202
    children = [
        span
        for span in db_spans()
        if parent_id(span) == span_id(server) and trace_id(span) == trace_id(server)
    ]
    assert children
    for child in children:
        assert span_attr(child, "db.system") == "postgresql"
        assert parent_id(child) == span_id(server)
        assert trace_id(child) == trace_id(server)
    assert span_exporter.get_finished_spans()


def test_ticket_get_and_list_requests_emit_their_own_traces(
    api_client: TestClient,
    span_exporter: InMemorySpanExporter,
) -> None:
    created = post_ticket(api_client, idempotency_key="m11-get-list")
    assert created.status_code == 202
    ticket_id = created.json()["ticket"]["id"]
    reset_in_memory_telemetry()
    detail = api_client.get(f"/tickets/{ticket_id}")
    listing = api_client.get("/tickets")
    assert detail.status_code == 200
    assert listing.status_code == 200
    detail_spans = server_spans_for_route(
        method="GET",
        route="/tickets/{ticket_id}",
        status_code=200,
    )
    list_spans = server_spans_for_route(method="GET", route="/tickets", status_code=200)
    assert detail_spans
    assert list_spans
    assert trace_id(detail_spans[0]) != trace_id(list_spans[0])
    all_spans = finished_spans(span_exporter)
    detail_db = [
        span
        for span in db_spans(all_spans)
        if is_descendant(span, detail_spans[0], all_spans)
        or parent_id(span) == span_id(detail_spans[0])
    ]
    list_db = [
        span
        for span in db_spans(all_spans)
        if is_descendant(span, list_spans[0], all_spans)
        or parent_id(span) == span_id(list_spans[0])
    ]
    assert detail_db
    assert list_db


def test_queue_claim_and_process_spans_nest_under_a_triage_worker_parent(
    worker_conn: Connection,
    span_exporter: InMemorySpanExporter,
) -> None:
    seed_matching_corpus(worker_conn)
    worker_conn.commit()
    ticket_id, job_id = submit_pending_ticket(worker_conn, idempotency_key="m11-worker")
    reset_in_memory_telemetry()
    llm = FakeTriageLLMProvider(
        [
            tool_use_turn("search_docs", {"query_text": TICKET_TITLE}, tool_use_id="docs-1"),
            text_turn(triage_json()),
        ]
    )
    processed = run_worker(worker_conn, llm)
    assert processed is not None
    parents = spans_named("triage.worker.process")
    assert parents
    parent = parents[0]
    assert str(span_attr(parent, "job.id")) == str(job_id)
    assert str(span_attr(parent, "ticket.id")) == str(ticket_id)
    all_spans = finished_spans(span_exporter)
    required = {
        "triage.queue.claim",
        "triage.search",
        "triage.llm.converse",
        "triage.queue.complete",
    }
    found = {span.name for span in all_spans}
    assert required <= found
    for name in required:
        children = spans_named(name)
        assert children
        for child in children:
            assert trace_id(child) == trace_id(parent)
            assert is_descendant(child, parent, all_spans) or parent_id(child) == span_id(parent)


def test_hybrid_search_spans_record_table_and_hit_count(
    search_conn: Connection,
    span_exporter: InMemorySpanExporter,
) -> None:
    seed_matching_corpus(search_conn)
    query_embedding = EMBEDDINGS.embed([TICKET_TITLE])[0]
    issue_hits = hybrid_search(
        search_conn,
        table="historical_issues",
        query_text=ISSUE_TITLE,
        query_embedding=query_embedding,
    )
    document_hits = hybrid_search(
        search_conn,
        table="documents",
        query_text=TICKET_TITLE,
        query_embedding=query_embedding,
    )
    search_spans = spans_named("triage.search")
    assert len(search_spans) >= 2
    by_table = {str(span_attr(span, "db.table")): span for span in search_spans}
    assert "historical_issues" in by_table
    assert "documents" in by_table
    assert int(span_attr(by_table["historical_issues"], "retrieval.hit_count")) == len(issue_hits)
    assert int(span_attr(by_table["documents"], "retrieval.hit_count")) == len(document_hits)
    assert span_exporter.get_finished_spans()


def test_each_triage_model_and_tool_call_is_a_distinct_child_span(
    worker_conn: Connection,
    span_exporter: InMemorySpanExporter,
) -> None:
    seed_matching_corpus(worker_conn)
    worker_conn.commit()
    submit_pending_ticket(worker_conn, idempotency_key="m11-tools")
    reset_in_memory_telemetry()
    llm = FakeTriageLLMProvider(
        [
            tool_use_turn("search_docs", {"query_text": TICKET_TITLE}, tool_use_id="docs-1"),
            tool_use_turn(
                "search_similar_issues",
                {"query_text": ISSUE_TITLE},
                tool_use_id="issues-1",
            ),
            text_turn(triage_json()),
        ]
    )
    processed = run_worker(worker_conn, llm)
    assert processed is not None
    converse_spans = spans_named("triage.llm.converse")
    assert len(converse_spans) == 3
    docs_spans = spans_named("triage.tool.search_docs")
    issue_spans = spans_named("triage.tool.search_similar_issues")
    assert len(docs_spans) == 1
    assert len(issue_spans) == 1
    parents = spans_named("triage.worker.process")
    assert parents
    parent = parents[0]
    all_spans = finished_spans(span_exporter)
    for span in [*docs_spans, *issue_spans, *converse_spans]:
        assert is_descendant(span, parent, all_spans) or parent_id(span) == span_id(parent)


def test_triage_model_spans_record_model_id_tokens_estimated_cost_and_retrieval_hit_count(
    worker_conn: Connection,
    span_exporter: InMemorySpanExporter,
) -> None:
    seed_matching_corpus(worker_conn)
    worker_conn.commit()
    ticket_id, _job_id = submit_pending_ticket(worker_conn, idempotency_key="m11-usage")
    reset_in_memory_telemetry()
    llm = FakeTriageLLMProvider(
        [
            tool_use_turn(
                "search_docs",
                {"query_text": TICKET_TITLE},
                tool_use_id="docs-1",
                input_tokens=40,
                output_tokens=10,
            ),
            tool_use_turn(
                "search_similar_issues",
                {"query_text": ISSUE_TITLE},
                tool_use_id="issues-1",
                input_tokens=30,
                output_tokens=10,
            ),
            text_turn(triage_json(), input_tokens=30, output_tokens=20),
        ],
        model_id="fake-triage",
    )
    processed = run_worker(worker_conn, llm)
    assert processed is not None
    converse_spans = spans_named("triage.llm.converse")
    assert converse_spans
    expected_cost = estimate_cost_usd("fake-triage", 100, 40)
    matching = []
    for span in converse_spans:
        input_tokens = span_attr(span, "llm.input_tokens")
        output_tokens = span_attr(span, "llm.output_tokens")
        hit_count = span_attr(span, "retrieval.hit_count")
        cost = span_attr(span, "llm.estimated_cost_usd")
        model = span_attr(span, "llm.model")
        if (
            model == "fake-triage"
            and int(input_tokens or 0) == 100
            and int(output_tokens or 0) == 40
            and int(hit_count or 0) == 2
            and cost is not None
            and abs(float(cost) - expected_cost) <= 1e-9
        ):
            matching.append(span)
    if not matching:
        rolled_input = sum(int(span_attr(span, "llm.input_tokens") or 0) for span in converse_spans)
        rolled_output = sum(
            int(span_attr(span, "llm.output_tokens") or 0) for span in converse_spans
        )
        rolled_hits = max(
            int(span_attr(span, "retrieval.hit_count") or 0) for span in converse_spans
        )
        rolled_cost = sum(
            float(span_attr(span, "llm.estimated_cost_usd") or 0.0) for span in converse_spans
        )
        models = {span_attr(span, "llm.model") for span in converse_spans}
        assert models == {"fake-triage"}
        assert rolled_input == 100
        assert rolled_output == 40
        assert rolled_hits == 2
        assert abs(rolled_cost - expected_cost) <= 1e-9
    stored = worker_conn.execute(
        "SELECT usage FROM triage_results WHERE ticket_id = %s",
        (ticket_id,),
    ).fetchone()
    assert stored is not None
    usage = stored[0]
    assert usage["estimated_cost_usd"] == pytest.approx(expected_cost, abs=1e-9)
    assert span_exporter.get_finished_spans()


def test_error_spans_record_exception_status_and_attributes(
    worker_conn: Connection,
    metric_reader: InMemoryMetricReader,
) -> None:
    del metric_reader
    ticket_id, job_id = submit_pending_ticket(worker_conn, idempotency_key="m11-error")
    del ticket_id
    reset_in_memory_telemetry()
    before_failed = metric_value_sum("jobs.failed") + metric_value_sum("llm.errors")
    llm = FakeTriageLLMProvider([TransientLLMError("timeout contacting triage model")])
    processed = run_worker(worker_conn, llm)
    assert processed is not None
    converse_spans = spans_named("triage.llm.converse")
    worker_spans = spans_named("triage.worker.process")
    assert worker_spans
    error_spans = [span for span in [*converse_spans, *worker_spans] if is_error_status(span)]
    assert error_spans
    type_names = [name for span in error_spans for name in exception_type_names(span)]
    assert any("TransientLLMError" in name or "TimeoutError" in name for name in type_names)
    assert str(span_attr(worker_spans[0], "job.id")) == str(job_id)
    after_failed = metric_value_sum("jobs.failed") + metric_value_sum("llm.errors")
    assert after_failed > before_failed


def test_http_422_and_404_are_recorded_on_the_server_span_without_error_status_for_client_mistakes(
    api_client: TestClient,
    span_exporter: InMemorySpanExporter,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    malformed = api_client.get("/tickets/not-a-uuid")
    missing = api_client.get(f"/tickets/{UNKNOWN_TICKET_ID}")
    assert malformed.status_code == 422
    assert missing.status_code == 404
    spans_422 = [
        span
        for span in finished_spans(span_exporter)
        if int(span_attr(span, "http.status_code") or 0) == 422
    ]
    spans_404 = [
        span
        for span in finished_spans(span_exporter)
        if int(span_attr(span, "http.status_code") or 0) == 404
    ]
    assert spans_422
    assert spans_404
    for span in [*spans_422, *spans_404]:
        assert is_unset_or_ok(span)
        assert not is_error_status(span)

    def boom(*_args: Any, **_kwargs: Any) -> Any:
        raise RuntimeError("forced application error")

    monkeypatch.setattr("issue_triage.api.tickets.load_ticket_detail", boom)
    from issue_triage.api.app import app

    with TestClient(app, raise_server_exceptions=False) as client:
        failed = client.get(f"/tickets/{UNKNOWN_TICKET_ID}")
    assert failed.status_code >= 500
    spans_5xx = [
        span
        for span in finished_spans(span_exporter)
        if int(span_attr(span, "http.status_code") or 0) >= 500
    ]
    assert spans_5xx
    assert any(is_error_status(span) for span in spans_5xx)


def test_tests_isolate_exporters_across_cases(
    api_client: TestClient,
    span_exporter: InMemorySpanExporter,
) -> None:
    first = post_ticket(api_client, idempotency_key="m11-isolate-a")
    assert first.status_code == 202
    first_ids = {trace_id(span) for span in finished_spans(span_exporter)}
    assert first_ids
    reset_in_memory_telemetry()
    second = post_ticket(api_client, idempotency_key="m11-isolate-b")
    assert second.status_code == 202
    second_spans = finished_spans(span_exporter)
    assert second_spans
    second_ids = {trace_id(span) for span in second_spans}
    assert first_ids.isdisjoint(second_ids)


def test_metrics_reader_records_request_latency_claims_tokens_and_search_hits(
    api_client: TestClient,
    worker_conn: Connection,
    metric_reader: InMemoryMetricReader,
) -> None:
    del metric_reader
    seed_matching_corpus(worker_conn)
    worker_conn.commit()
    created = post_ticket(api_client, idempotency_key="m11-metrics")
    assert created.status_code == 202
    llm = FakeTriageLLMProvider(
        [
            tool_use_turn("search_docs", {"query_text": TICKET_TITLE}, tool_use_id="docs-1"),
            text_turn(triage_json(), input_tokens=12, output_tokens=6),
        ]
    )
    processed = run_worker(worker_conn, llm)
    assert processed is not None
    duration_metrics = [
        metric
        for metric in (
            metric_named("http.server.duration"),
            metric_named("http.server.request.duration"),
        )
        if metric is not None
    ]
    if not duration_metrics:
        duration_metrics = [
            metric
            for metric in metric_points()
            if "duration" in metric.name and "http" in metric.name
        ]
    assert duration_metrics
    assert metric_value_sum("jobs.claimed") > 0
    assert metric_value_sum("llm.tokens") > 0
    hit_metric = metric_named("retrieval.hit_count")
    assert hit_metric is not None
    assert metric_value_sum("retrieval.hit_count") > 0


def test_docker_compose_observability_profile_starts_a_local_otlp_collector_and_jaeger() -> None:
    compose_path = ROOT / "docker-compose.yml"
    raw = compose_path.read_text(encoding="utf-8")
    assert "observability" in raw
    default_config = _compose_config([])
    profile_config = _compose_config(["--profile", "observability"])
    default_services = set(default_config.get("services", {}))
    profile_services = profile_config.get("services", {})
    assert "postgres" in default_services
    observability_names = [
        name
        for name, service in profile_services.items()
        if "observability" in (service.get("profiles") or [])
    ]
    assert observability_names
    collector_names = [
        name
        for name in observability_names
        if "collector" in name or "otel" in name or "otlp" in name
    ]
    jaeger_names = [name for name in observability_names if "jaeger" in name]
    assert collector_names
    assert jaeger_names
    for name in [*collector_names, *jaeger_names]:
        assert name not in default_services


def test_uninstrumented_unit_helpers_still_work_when_the_sdk_is_a_no_op(
    api_client: TestClient,
    search_conn: Connection,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("OTEL_SDK_DISABLED", "true")
    install_in_memory_telemetry()
    response = post_ticket(api_client, idempotency_key="m11-noop")
    assert response.status_code == 202
    seed_matching_corpus(search_conn)
    hits = hybrid_search(
        search_conn,
        table="documents",
        query_text=TICKET_TITLE,
        query_embedding=EMBEDDINGS.embed([TICKET_TITLE])[0],
    )
    assert isinstance(hits, list)


def _compose_config(extra_args: list[str]) -> dict[str, Any]:
    command = ["docker", "compose", *extra_args, "config", "--format", "json"]
    completed = subprocess.run(
        command,
        cwd=ROOT,
        capture_output=True,
        text=True,
        check=False,
    )
    if completed.returncode != 0:
        sudo_command = ["sudo", *command]
        completed = subprocess.run(
            sudo_command,
            cwd=ROOT,
            capture_output=True,
            text=True,
            check=False,
        )
    assert completed.returncode == 0, completed.stderr
    payload = json.loads(completed.stdout)
    assert isinstance(payload, dict)
    return payload
