from __future__ import annotations

import os
from collections.abc import Iterator, Mapping
from contextlib import contextmanager
from typing import Any

from fastapi import FastAPI
from opentelemetry import metrics, trace
from opentelemetry.exporter.otlp.proto.http.metric_exporter import OTLPMetricExporter
from opentelemetry.exporter.otlp.proto.http.trace_exporter import OTLPSpanExporter
from opentelemetry.instrumentation.fastapi import FastAPIInstrumentor
from opentelemetry.instrumentation.psycopg import PsycopgInstrumentor
from opentelemetry.sdk.metrics import MeterProvider
from opentelemetry.sdk.metrics.export import PeriodicExportingMetricReader
from opentelemetry.sdk.resources import Resource
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import BatchSpanProcessor
from opentelemetry.trace import Span, Status, StatusCode

DEFAULT_SERVICE_NAME = "issue-triage"
_PSYCOPG_INSTRUMENTED = False
_INSTRUMENTED_APP_IDS: set[int] = set()
_METER = None
_JOBS_CLAIMED = None
_JOBS_FAILED = None
_LLM_ERRORS = None
_LLM_TOKENS = None
_RETRIEVAL_HITS = None
_HTTP_DURATION = None


def sdk_disabled() -> bool:
    return os.environ.get("OTEL_SDK_DISABLED", "").strip().lower() in {"1", "true", "yes"}


def service_name() -> str:
    return os.environ.get("OTEL_SERVICE_NAME", DEFAULT_SERVICE_NAME)


def otlp_endpoint() -> str | None:
    value = os.environ.get("OTEL_EXPORTER_OTLP_ENDPOINT", "").strip()
    if not value:
        return None
    return value


def setup_telemetry() -> None:
    if sdk_disabled():
        return
    resource = Resource.create({"service.name": service_name()})
    current_tracer = trace.get_tracer_provider()
    if not isinstance(current_tracer, TracerProvider):
        tracer_provider = TracerProvider(resource=resource)
        endpoint = otlp_endpoint()
        if endpoint is not None:
            tracer_provider.add_span_processor(BatchSpanProcessor(OTLPSpanExporter()))
        trace.set_tracer_provider(tracer_provider)
    current_meter = metrics.get_meter_provider()
    if not isinstance(current_meter, MeterProvider):
        readers = []
        if otlp_endpoint() is not None:
            readers.append(PeriodicExportingMetricReader(OTLPMetricExporter()))
        metrics.set_meter_provider(MeterProvider(resource=resource, metric_readers=readers))
    instrument_psycopg()
    _ensure_instruments()


def instrument_psycopg() -> None:
    global _PSYCOPG_INSTRUMENTED
    if sdk_disabled() or _PSYCOPG_INSTRUMENTED:
        return
    PsycopgInstrumentor().instrument()
    _PSYCOPG_INSTRUMENTED = True


def instrument_app(app: FastAPI) -> None:
    setup_telemetry()
    app_id = id(app)
    if app_id in _INSTRUMENTED_APP_IDS:
        return
    FastAPIInstrumentor.instrument_app(app, exclude_spans=["receive", "send"])
    _INSTRUMENTED_APP_IDS.add(app_id)


def tracer() -> trace.Tracer:
    return trace.get_tracer("issue_triage")


def _ensure_instruments() -> None:
    global _METER, _JOBS_CLAIMED, _JOBS_FAILED, _LLM_ERRORS, _LLM_TOKENS
    global _RETRIEVAL_HITS, _HTTP_DURATION
    if _METER is not None:
        return
    _METER = metrics.get_meter("issue_triage")
    _JOBS_CLAIMED = _METER.create_counter("jobs.claimed")
    _JOBS_FAILED = _METER.create_counter("jobs.failed")
    _LLM_ERRORS = _METER.create_counter("llm.errors")
    _LLM_TOKENS = _METER.create_counter("llm.tokens")
    _RETRIEVAL_HITS = _METER.create_histogram("retrieval.hit_count")
    _HTTP_DURATION = _METER.create_histogram("http.server.duration")


def record_jobs_claimed(count: int = 1) -> None:
    if sdk_disabled():
        return
    _ensure_instruments()
    assert _JOBS_CLAIMED is not None
    _JOBS_CLAIMED.add(count)


def record_job_failed() -> None:
    if sdk_disabled():
        return
    _ensure_instruments()
    assert _JOBS_FAILED is not None
    _JOBS_FAILED.add(1)


def record_llm_error() -> None:
    if sdk_disabled():
        return
    _ensure_instruments()
    assert _LLM_ERRORS is not None
    _LLM_ERRORS.add(1)


def record_llm_tokens(count: int) -> None:
    if sdk_disabled() or count <= 0:
        return
    _ensure_instruments()
    assert _LLM_TOKENS is not None
    _LLM_TOKENS.add(count)


def record_retrieval_hits(count: int) -> None:
    if sdk_disabled():
        return
    _ensure_instruments()
    assert _RETRIEVAL_HITS is not None
    _RETRIEVAL_HITS.record(count)


def record_http_duration(duration_ms: float) -> None:
    if sdk_disabled():
        return
    _ensure_instruments()
    assert _HTTP_DURATION is not None
    _HTTP_DURATION.record(duration_ms)


def set_span_attributes(span: Span, attributes: Mapping[str, Any]) -> None:
    for key, value in attributes.items():
        if value is None:
            continue
        span.set_attribute(key, value)


def mark_span_error(span: Span, exc: BaseException) -> None:
    span.record_exception(exc)
    span.set_status(Status(StatusCode.ERROR, str(exc)))
    span.set_attribute("exception.type", type(exc).__name__)


@contextmanager
def start_span(
    name: str,
    attributes: Mapping[str, Any] | None = None,
) -> Iterator[Span]:
    setup_telemetry()
    with tracer().start_as_current_span(name) as span:
        if attributes:
            set_span_attributes(span, attributes)
        try:
            yield span
        except Exception as exc:
            mark_span_error(span, exc)
            raise
