from __future__ import annotations

import os
import time
from collections.abc import Mapping
from typing import Any
from uuid import UUID

import boto3  # type: ignore[import-untyped]
from psycopg import Connection, OperationalError
from psycopg.rows import dict_row
from psycopg.types.json import Jsonb

from issue_triage.db import connect
from issue_triage.embeddings import BedrockEmbeddingProvider, EmbeddingProvider
from issue_triage.guardrails import (
    apply_output_guardrails,
    detect_injection,
    injection_escalation_result,
    redact_pii,
    redact_pii_in_value,
    strip_unknown_citations,
)
from issue_triage.llm import (
    TOOL_DEFINITIONS,
    BedrockTriageLLMProvider,
    TransientLLMError,
    TriageLLMProvider,
)
from issue_triage.pricing import estimate_cost_usd
from issue_triage.queue import Job, QueueError, claim_jobs, complete_job, fail_job
from issue_triage.search import hybrid_search
from issue_triage.settings import Settings
from issue_triage.telemetry import (
    mark_span_error,
    record_job_failed,
    record_jobs_claimed,
    record_llm_error,
    record_llm_tokens,
    setup_telemetry,
    start_span,
)
from issue_triage.triage import (
    TriageSchemaError,
    assistant_message,
    extract_text,
    extract_tool_uses,
    extract_usage,
    fallback_result,
    hit_payload,
    parse_model_json,
    ticket_prompt,
    tool_result_message,
    usage_payload,
    user_text_message,
    validate_model_payload,
)

MAX_TOOL_ROUNDS = 8
TOOL_TABLES = {
    "search_docs": ("documents", "document"),
    "search_similar_issues": ("historical_issues", "historical_issue"),
}


def transient_backoff_seconds(retry_count: int) -> float:
    return min(1.0 * 2**retry_count, 60.0)


def poll_once(
    conn: Connection,
    *,
    worker_id: str,
    llm: TriageLLMProvider,
    embeddings: EmbeddingProvider,
) -> Job | None:
    setup_telemetry()
    with start_span("triage.worker.process") as process_span:
        with start_span("triage.queue.claim"):
            claimed = claim_jobs(conn, worker_id=worker_id, batch_size=1)
        conn.commit()
        if not claimed:
            return None
        job = claimed[0]
        process_span.set_attribute("job.id", str(job.id))
        process_span.set_attribute("ticket.id", str(job.ticket_id))
        record_jobs_claimed()
        try:
            result = run_triage_loop(conn, job, llm=llm, embeddings=embeddings)
            persist_owned_result(
                conn,
                job_id=job.id,
                worker_id=worker_id,
                ticket_id=job.ticket_id,
                result=result,
            )
            conn.commit()
        except TransientLLMError as exc:
            mark_span_error(process_span, exc)
            record_llm_error()
            record_job_failed()
            conn.rollback()
            _fail_claimed_job(conn, job, worker_id, str(exc))
        except OperationalError as exc:
            mark_span_error(process_span, exc)
            record_job_failed()
            conn.rollback()
            _fail_claimed_job(conn, job, worker_id, str(exc))
        except QueueError:
            conn.rollback()
        return job


def persist_owned_result(
    conn: Connection,
    *,
    job_id: UUID,
    worker_id: str,
    ticket_id: UUID,
    result: Mapping[str, Any],
) -> bool:
    with conn.cursor(row_factory=dict_row) as cur:
        cur.execute(
            """
            SELECT id
            FROM triage_jobs
            WHERE id = %s AND claimed_by = %s AND status = 'in_progress'
            FOR UPDATE
            """,
            (job_id, worker_id),
        )
        owned = cur.fetchone()
        if owned is None:
            conn.rollback()
            return False
        cur.execute(
            """
            INSERT INTO triage_results (
                ticket_id, category, priority, confidence, citations,
                drafted_reply, escalated, trace, usage
            ) VALUES (
                %s, %s, %s, %s, %s, %s, %s, %s, %s
            )
            ON CONFLICT (ticket_id) DO UPDATE SET
                category = EXCLUDED.category,
                priority = EXCLUDED.priority,
                confidence = EXCLUDED.confidence,
                citations = EXCLUDED.citations,
                drafted_reply = EXCLUDED.drafted_reply,
                escalated = EXCLUDED.escalated,
                trace = EXCLUDED.trace,
                usage = EXCLUDED.usage,
                updated_at = now()
            """,
            (
                ticket_id,
                result["category"],
                result["priority"],
                result["confidence"],
                Jsonb(result["citations"]),
                result["drafted_reply"],
                result["escalated"],
                Jsonb(result["trace"]),
                Jsonb(result["usage"]),
            ),
        )
    with start_span("triage.queue.complete"):
        complete_job(conn, job_id, worker_id)
    return True


def run_triage_loop(
    conn: Connection,
    job: Job,
    *,
    llm: TriageLLMProvider,
    embeddings: EmbeddingProvider,
) -> dict[str, Any]:
    ticket = _load_ticket(conn, job.ticket_id)
    title = redact_pii(str(ticket["title"]))
    body = redact_pii(str(ticket["body"]))
    if detect_injection(title, body):
        result = injection_escalation_result()
        result["trace"] = []
        result["usage"] = usage_payload(
            model_id=llm.model_id,
            input_tokens=0,
            output_tokens=0,
        )
        return result
    messages: list[dict[str, Any]] = [
        user_text_message(ticket_prompt(title, body))
    ]
    trace: list[dict[str, Any]] = []
    observed_hits: dict[str, dict[str, Any]] = {}
    input_tokens = 0
    output_tokens = 0
    tool_rounds = 0
    parse_attempts = 0
    while True:
        started = time.perf_counter()
        with start_span("triage.llm.converse", {"llm.model": llm.model_id}) as llm_span:
            try:
                response = llm.converse(messages=messages, tools=TOOL_DEFINITIONS)
            except TransientLLMError:
                record_llm_error()
                raise
            call_input, call_output = extract_usage(response)
            input_tokens += call_input
            output_tokens += call_output
            record_llm_tokens(call_input + call_output)
            llm_span.set_attribute("llm.input_tokens", input_tokens)
            llm_span.set_attribute("llm.output_tokens", output_tokens)
            llm_span.set_attribute(
                "llm.estimated_cost_usd",
                estimate_cost_usd(llm.model_id, input_tokens, output_tokens),
            )
            llm_span.set_attribute("retrieval.hit_count", len(observed_hits))
        duration_ms = int((time.perf_counter() - started) * 1000)
        trace.append(
            {
                "name": "llm",
                "arguments": {},
                "duration_ms": duration_ms,
                "error": None,
            }
        )
        tool_uses = extract_tool_uses(response)
        if tool_uses:
            tool_rounds += 1
            messages.append(assistant_message(response))
            tool_result_blocks: list[dict[str, Any]] = []
            for tool_use in tool_uses:
                tool_message, hits = _execute_tool(
                    conn,
                    tool_use,
                    embeddings=embeddings,
                    trace=trace,
                )
                for hit in hits:
                    observed_hits[str(hit["id"])] = hit
                content = tool_message.get("content")
                if isinstance(content, list):
                    for block in content:
                        if isinstance(block, dict):
                            tool_result_blocks.append(block)
            messages.append({"role": "user", "content": tool_result_blocks})
            if tool_rounds >= MAX_TOOL_ROUNDS:
                return fallback_result(
                    trace=trace,
                    usage=usage_payload(
                        model_id=llm.model_id,
                        input_tokens=input_tokens,
                        output_tokens=output_tokens,
                    ),
                )
            continue
        usage = usage_payload(
            model_id=llm.model_id,
            input_tokens=input_tokens,
            output_tokens=output_tokens,
        )
        try:
            parsed = parse_model_json(extract_text(response))
            stripped, empty_grounding = strip_unknown_citations(parsed, observed_hits)
            validated = validate_model_payload(stripped, observed_hits)
            validated = apply_output_guardrails(
                validated,
                empty_grounding=empty_grounding,
            )
        except (TriageSchemaError, ValueError):
            parse_attempts += 1
            if parse_attempts >= 2:
                return fallback_result(trace=trace, usage=usage)
            messages.append(assistant_message(response))
            messages.append(
                user_text_message(
                    "Return only valid JSON that matches the triage schema."
                )
            )
            continue
        validated["trace"] = trace
        validated["usage"] = usage
        return validated


def run_worker_forever(
    *,
    worker_id: str,
    llm: TriageLLMProvider,
    embeddings: EmbeddingProvider,
    database_url: str,
    idle_sleep_seconds: float = 1.0,
) -> None:
    conn = connect(database_url)
    try:
        while True:
            processed = poll_once(
                conn,
                worker_id=worker_id,
                llm=llm,
                embeddings=embeddings,
            )
            if processed is None:
                time.sleep(idle_sleep_seconds)
    finally:
        conn.close()


def main() -> None:
    setup_telemetry()
    settings = Settings()
    worker_id = os.environ.get("WORKER_ID", "issue-triage-worker")
    region = os.environ.get("AWS_REGION", "us-east-1")
    client = boto3.client("bedrock-runtime", region_name=region)
    llm = BedrockTriageLLMProvider(client)
    embeddings = BedrockEmbeddingProvider(client)
    run_worker_forever(
        worker_id=worker_id,
        llm=llm,
        embeddings=embeddings,
        database_url=settings.database_url,
    )


def _fail_claimed_job(conn: Connection, job: Job, worker_id: str, error: str) -> None:
    backoff = int(transient_backoff_seconds(job.retry_count))
    try:
        fail_job(conn, job.id, worker_id, error, backoff_seconds=backoff)
        conn.commit()
    except QueueError:
        conn.rollback()


def _load_ticket(conn: Connection, ticket_id: UUID) -> dict[str, Any]:
    with conn.cursor(row_factory=dict_row) as cur:
        cur.execute(
            "SELECT title, body FROM tickets WHERE id = %s",
            (ticket_id,),
        )
        row = cur.fetchone()
    if row is None:
        raise QueueError("ticket not found")
    return row


def _execute_tool(
    conn: Connection,
    tool_use: Mapping[str, Any],
    *,
    embeddings: EmbeddingProvider,
    trace: list[dict[str, Any]],
) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    name = str(tool_use.get("name", ""))
    tool_use_id = str(tool_use.get("toolUseId", "tool"))
    raw_arguments = tool_use.get("input")
    arguments = dict(raw_arguments) if isinstance(raw_arguments, dict) else {}
    redacted_arguments = redact_pii_in_value(arguments)
    arguments = dict(redacted_arguments) if isinstance(redacted_arguments, dict) else {}
    started = time.perf_counter()
    if name not in TOOL_TABLES:
        error = {
            "error": {
                "code": "unknown_tool",
                "message": f"unknown tool {name}",
            }
        }
        duration_ms = int((time.perf_counter() - started) * 1000)
        trace.append(
            {
                "name": name or "unknown",
                "arguments": redact_pii_in_value(arguments),
                "duration_ms": duration_ms,
                "error": error["error"],
            }
        )
        return tool_result_message(tool_use_id, error), []
    query_text = arguments.get("query_text")
    if not isinstance(query_text, str):
        error = {
            "error": {
                "code": "invalid_tool_arguments",
                "message": "query_text must be a non-empty string",
                "field": "query_text",
            }
        }
        duration_ms = int((time.perf_counter() - started) * 1000)
        trace.append(
            {
                "name": name,
                "arguments": redact_pii_in_value(arguments),
                "duration_ms": duration_ms,
                "error": error["error"],
            }
        )
        return tool_result_message(tool_use_id, error), []
    query_text = redact_pii(query_text)
    arguments = {**arguments, "query_text": query_text}
    table, source_type = TOOL_TABLES[name]
    query_embedding = embeddings.embed([query_text])[0]
    with start_span(f"triage.tool.{name}"):
        hits = hybrid_search(
            conn,
            table=table,
            query_text=query_text,
            query_embedding=query_embedding,
        )
    payloads = [hit_payload(hit, source_type) for hit in hits]
    duration_ms = int((time.perf_counter() - started) * 1000)
    trace.append(
        {
            "name": name,
            "arguments": redact_pii_in_value(arguments),
            "duration_ms": duration_ms,
            "error": None,
        }
    )
    return tool_result_message(tool_use_id, {"hits": payloads}), payloads
