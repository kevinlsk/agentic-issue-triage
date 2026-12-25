from __future__ import annotations

import os
from collections.abc import Iterator, Mapping, Sequence
from pathlib import Path
from typing import Any
from uuid import UUID

import psycopg
import pytest
from fastapi.testclient import TestClient
from opentelemetry import metrics, trace
from opentelemetry.sdk.metrics import MeterProvider
from opentelemetry.sdk.metrics.export import InMemoryMetricReader
from opentelemetry.sdk.trace import ReadableSpan, TracerProvider
from opentelemetry.sdk.trace.export import SimpleSpanProcessor
from opentelemetry.sdk.trace.export.in_memory_span_exporter import InMemorySpanExporter
from opentelemetry.trace import StatusCode
from psycopg import Connection
from psycopg.types.json import Jsonb

from issue_triage.embeddings import DeterministicEmbeddingProvider
from issue_triage.llm import FakeTriageLLMProvider
from issue_triage.queue import submit_ticket
from issue_triage.worker import poll_once

ROOT = Path(__file__).resolve().parents[1]
EMBEDDINGS = DeterministicEmbeddingProvider()
WORKER_ID = "worker-m11"
UNKNOWN_TICKET_ID = "00000000-0000-0000-0000-000000000001"
TICKET_TITLE = "json schema extra fields"
TICKET_BODY = "BaseModel extra fields should be rejected"
DOC_TITLE = "BaseModel extra"
DOC_CONTENT = "Configure extra fields on BaseModel with model_config extra forbid"
ISSUE_TITLE = "json schema extra fields"
ISSUE_BODY = "BaseModel extra fields leaked into json schema output"

_SPAN_EXPORTER = InMemorySpanExporter()
_METRIC_READER = InMemoryMetricReader()
_PROVIDERS_READY = False


def sdk_disabled() -> bool:
    return os.environ.get("OTEL_SDK_DISABLED", "").strip().lower() == "true"


def install_in_memory_telemetry() -> tuple[InMemorySpanExporter, InMemoryMetricReader]:
    global _PROVIDERS_READY
    if sdk_disabled():
        return _SPAN_EXPORTER, _METRIC_READER
    if not _PROVIDERS_READY:
        provider = TracerProvider()
        provider.add_span_processor(SimpleSpanProcessor(_SPAN_EXPORTER))
        trace.set_tracer_provider(provider)
        metrics.set_meter_provider(MeterProvider(metric_readers=[_METRIC_READER]))
        _PROVIDERS_READY = True
    return _SPAN_EXPORTER, _METRIC_READER


def reset_in_memory_telemetry() -> None:
    _SPAN_EXPORTER.clear()


def finished_spans(exporter: InMemorySpanExporter | None = None) -> list[ReadableSpan]:
    source = _SPAN_EXPORTER if exporter is None else exporter
    return list(source.get_finished_spans())


def spans_named(name: str, exporter: InMemorySpanExporter | None = None) -> list[ReadableSpan]:
    return [span for span in finished_spans(exporter) if span.name == name]


def span_attr(span: ReadableSpan, key: str) -> Any:
    attributes = span.attributes or {}
    return attributes.get(key)


def span_id(span: ReadableSpan) -> int:
    assert span.context is not None
    return int(span.context.span_id)


def trace_id(span: ReadableSpan) -> int:
    assert span.context is not None
    return int(span.context.trace_id)


def parent_id(span: ReadableSpan) -> int | None:
    if span.parent is None:
        return None
    return int(span.parent.span_id)


def is_error_status(span: ReadableSpan) -> bool:
    return span.status.status_code == StatusCode.ERROR


def is_unset_or_ok(span: ReadableSpan) -> bool:
    return span.status.status_code in {StatusCode.UNSET, StatusCode.OK}


def exception_type_names(span: ReadableSpan) -> list[str]:
    names: list[str] = []
    for event in span.events:
        if event.name != "exception":
            continue
        attributes = event.attributes or {}
        value = attributes.get("exception.type")
        if isinstance(value, str):
            names.append(value)
    return names


def spans_by_id(spans: Sequence[ReadableSpan]) -> dict[int, ReadableSpan]:
    return {span_id(span): span for span in spans}


def is_descendant(
    span: ReadableSpan,
    ancestor: ReadableSpan,
    spans: Sequence[ReadableSpan],
) -> bool:
    indexed = spans_by_id(spans)
    current_parent = parent_id(span)
    ancestor_id = span_id(ancestor)
    seen: set[int] = set()
    while current_parent is not None and current_parent not in seen:
        if current_parent == ancestor_id:
            return True
        seen.add(current_parent)
        parent_span = indexed.get(current_parent)
        if parent_span is None:
            return False
        current_parent = parent_id(parent_span)
    return False


def db_spans(spans: Sequence[ReadableSpan] | None = None) -> list[ReadableSpan]:
    collected = finished_spans() if spans is None else list(spans)
    matched: list[ReadableSpan] = []
    for span in collected:
        system = span_attr(span, "db.system")
        if system == "postgresql":
            matched.append(span)
    return matched


def server_spans_for_route(
    *,
    method: str,
    route: str,
    status_code: int,
    exporter: InMemorySpanExporter | None = None,
) -> list[ReadableSpan]:
    matched: list[ReadableSpan] = []
    for span in finished_spans(exporter):
        if span_attr(span, "http.method") != method:
            continue
        if span_attr(span, "http.route") != route:
            continue
        if int(span_attr(span, "http.status_code") or 0) != status_code:
            continue
        matched.append(span)
    return matched


def metric_points() -> list[Any]:
    data = _METRIC_READER.get_metrics_data()
    points: list[Any] = []
    if data is None:
        return points
    for resource_metric in data.resource_metrics:
        for scope_metric in resource_metric.scope_metrics:
            for metric in scope_metric.metrics:
                points.append(metric)
    return points


def metric_named(name: str) -> Any | None:
    for metric in metric_points():
        if metric.name == name:
            return metric
    return None


def metric_value_sum(name: str) -> float:
    metric = metric_named(name)
    if metric is None:
        return 0.0
    total = 0.0
    for point in metric.data.data_points:
        if hasattr(point, "sum"):
            total += float(point.sum)
        elif hasattr(point, "value"):
            total += float(point.value)
        elif hasattr(point, "count"):
            total += float(point.count)
    return total


def truncate_m11_tables(url: str) -> None:
    with psycopg.connect(url, autocommit=True) as admin:
        admin.execute(
            "TRUNCATE historical_issues, documents, triage_jobs, tickets RESTART IDENTITY CASCADE"
        )


def embed_text(text: str) -> list[float]:
    return EMBEDDINGS.embed([text])[0]


def insert_document(
    conn: Connection,
    *,
    source_path: str,
    title: str,
    content: str,
    chunk_index: int = 0,
) -> UUID:
    row = conn.execute(
        """
        INSERT INTO documents (
            source_path, chunk_index, title, content, embedding, metadata
        ) VALUES (%s, %s, %s, %s, %s, %s)
        RETURNING id
        """,
        (
            source_path,
            chunk_index,
            title,
            content,
            embed_text(f"{title}\n{content}"),
            Jsonb({"kind": "markdown"}),
        ),
    ).fetchone()
    assert row is not None
    return row[0]


def insert_issue(
    conn: Connection,
    *,
    github_issue_number: int,
    title: str,
    body: str,
) -> UUID:
    row = conn.execute(
        """
        INSERT INTO historical_issues (
            github_issue_number, title, body, raw_labels, triage_category,
            embedding, metadata
        ) VALUES (%s, %s, %s, '[]'::jsonb, 'json_schema', %s, %s)
        RETURNING id
        """,
        (
            github_issue_number,
            title,
            body,
            embed_text(f"{title}\n{body}"),
            Jsonb({"kind": "issue"}),
        ),
    ).fetchone()
    assert row is not None
    return row[0]


def seed_matching_corpus(conn: Connection) -> dict[str, UUID]:
    document_id = insert_document(
        conn,
        source_path="docs/models.md",
        title=DOC_TITLE,
        content=DOC_CONTENT,
    )
    issue_id = insert_issue(
        conn,
        github_issue_number=101,
        title=ISSUE_TITLE,
        body=ISSUE_BODY,
    )
    return {"document_id": document_id, "issue_id": issue_id}


def submit_pending_ticket(
    conn: Connection,
    *,
    idempotency_key: str,
    title: str = TICKET_TITLE,
    body: str = TICKET_BODY,
) -> tuple[UUID, UUID]:
    submitted = submit_ticket(
        conn,
        idempotency_key=idempotency_key,
        title=title,
        body=body,
    )
    conn.commit()
    return submitted.ticket.id, submitted.job.id


def run_worker(
    conn: Connection,
    llm: FakeTriageLLMProvider,
    *,
    worker_id: str = WORKER_ID,
) -> Any:
    return poll_once(
        conn,
        worker_id=worker_id,
        llm=llm,
        embeddings=EMBEDDINGS,
    )


def post_ticket(
    client: TestClient,
    *,
    idempotency_key: str,
    payload: Mapping[str, Any] | None = None,
) -> Any:
    body = (
        {"title": TICKET_TITLE, "body": TICKET_BODY, "metadata": {"source": "m11"}}
        if payload is None
        else dict(payload)
    )
    return client.post(
        "/tickets",
        headers={"Idempotency-Key": idempotency_key},
        json=body,
    )


def converse_usage(*, input_tokens: int, output_tokens: int) -> dict[str, int]:
    return {"inputTokens": input_tokens, "outputTokens": output_tokens}


def tool_use_turn(
    name: str,
    arguments: Mapping[str, Any],
    *,
    tool_use_id: str,
    input_tokens: int = 10,
    output_tokens: int = 5,
) -> dict[str, Any]:
    return {
        "stopReason": "tool_use",
        "output": {
            "message": {
                "role": "assistant",
                "content": [
                    {
                        "toolUse": {
                            "toolUseId": tool_use_id,
                            "name": name,
                            "input": dict(arguments),
                        }
                    }
                ],
            }
        },
        "usage": converse_usage(input_tokens=input_tokens, output_tokens=output_tokens),
    }


def text_turn(
    text: str,
    *,
    input_tokens: int = 10,
    output_tokens: int = 5,
) -> dict[str, Any]:
    return {
        "stopReason": "end_turn",
        "output": {
            "message": {
                "role": "assistant",
                "content": [{"text": text}],
            }
        },
        "usage": converse_usage(input_tokens=input_tokens, output_tokens=output_tokens),
    }


def triage_json() -> str:
    return (
        '{"category":"json_schema","priority":"high","confidence":0.9,'
        '"citations":[],"drafted_reply":"Set model_config extra to forbid.",'
        '"escalated":false}'
    )


@pytest.fixture
def span_exporter() -> Iterator[InMemorySpanExporter]:
    exporter, _reader = install_in_memory_telemetry()
    reset_in_memory_telemetry()
    yield exporter
    reset_in_memory_telemetry()


@pytest.fixture
def metric_reader(span_exporter: InMemorySpanExporter) -> InMemoryMetricReader:
    del span_exporter
    _exporter, reader = install_in_memory_telemetry()
    return reader


@pytest.fixture
def api_db(migrated_database: str, span_exporter: InMemorySpanExporter) -> Iterator[Connection]:
    del span_exporter
    truncate_m11_tables(migrated_database)
    connection = psycopg.connect(migrated_database, autocommit=True)
    try:
        yield connection
    finally:
        connection.close()


@pytest.fixture
def api_client(api_db: Connection) -> Iterator[TestClient]:
    del api_db
    from issue_triage.api.app import app

    with TestClient(app) as client:
        yield client


@pytest.fixture
def worker_conn(
    migrated_database: str,
    span_exporter: InMemorySpanExporter,
) -> Iterator[Connection]:
    del span_exporter
    truncate_m11_tables(migrated_database)
    connection = psycopg.connect(migrated_database, autocommit=False)
    try:
        yield connection
    finally:
        connection.close()


@pytest.fixture
def search_conn(
    migrated_database: str,
    span_exporter: InMemorySpanExporter,
) -> Iterator[Connection]:
    del span_exporter
    truncate_m11_tables(migrated_database)
    connection = psycopg.connect(migrated_database, autocommit=True)
    try:
        yield connection
    finally:
        connection.close()


install_in_memory_telemetry()
