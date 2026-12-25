from __future__ import annotations

import json
from collections.abc import Callable, Iterator, Mapping, Sequence
from typing import Any
from uuid import UUID

import psycopg
import pytest
from fastapi.testclient import TestClient
from psycopg import Connection
from psycopg.rows import dict_row
from psycopg.types.json import Jsonb

from issue_triage.embeddings import DeterministicEmbeddingProvider
from issue_triage.llm import FakeTriageLLMProvider
from issue_triage.queue import Job, claim_jobs, submit_ticket
from issue_triage.worker import poll_once

EMBEDDINGS = DeterministicEmbeddingProvider()
WORKER_ID = "worker-m7"
TICKET_TITLE = "json schema extra fields"
TICKET_BODY = "BaseModel extra fields should be rejected"

DOC_TITLE = "BaseModel extra"
DOC_CONTENT = "Configure extra fields on BaseModel with model_config extra forbid"
ISSUE_TITLE = "json schema extra fields"
ISSUE_BODY = "BaseModel extra fields leaked into json schema output"
def truncate_m7_tables(url: str) -> None:
    with psycopg.connect(url, autocommit=True) as admin:
        admin.execute(
            "TRUNCATE historical_issues, documents, triage_jobs, tickets RESTART IDENTITY CASCADE"
        )


@pytest.fixture
def worker_conn(migrated_database: str) -> Iterator[Connection]:
    truncate_m7_tables(migrated_database)
    connection = psycopg.connect(migrated_database, autocommit=False)
    try:
        yield connection
    finally:
        connection.close()


@pytest.fixture
def api_db(migrated_database: str) -> Iterator[Connection]:
    truncate_m7_tables(migrated_database)
    connection = psycopg.connect(migrated_database, autocommit=True)
    try:
        yield connection
    finally:
        connection.close()


@pytest.fixture
def api_client(api_db: Connection) -> Iterator[TestClient]:
    from issue_triage.api.app import app

    with TestClient(app) as client:
        yield client


def connect_worker(url: str) -> Connection:
    return psycopg.connect(url, autocommit=False)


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
    retry_count: int = 0,
    max_retries: int = 3,
) -> tuple[UUID, UUID]:
    submitted = submit_ticket(
        conn,
        idempotency_key=idempotency_key,
        title=title,
        body=body,
    )
    if retry_count != 0 or max_retries != 3:
        conn.execute(
            """
            UPDATE triage_jobs
            SET retry_count = %s, max_retries = %s
            WHERE id = %s
            """,
            (retry_count, max_retries, submitted.job.id),
        )
    conn.commit()
    return submitted.ticket.id, submitted.job.id


def claim_as(conn: Connection, worker_id: str) -> Job:
    claimed = claim_jobs(conn, worker_id=worker_id, batch_size=1)
    conn.commit()
    assert len(claimed) == 1
    return claimed[0]


def expire_lease(conn: Connection, job_id: UUID) -> None:
    conn.execute(
        "UPDATE triage_jobs SET claimed_at = now() - interval '301 seconds' WHERE id = %s",
        (job_id,),
    )
    conn.commit()


def run_worker(
    conn: Connection,
    llm: FakeTriageLLMProvider,
    *,
    worker_id: str = WORKER_ID,
) -> Job | None:
    return poll_once(
        conn,
        worker_id=worker_id,
        llm=llm,
        embeddings=EMBEDDINGS,
    )


def fetch_job(conn: Connection, job_id: UUID) -> dict[str, Any]:
    with conn.cursor(row_factory=dict_row) as cur:
        cur.execute("SELECT * FROM triage_jobs WHERE id = %s", (job_id,))
        row = cur.fetchone()
    assert row is not None
    return row


def fetch_triage_result(conn: Connection, ticket_id: UUID) -> dict[str, Any] | None:
    with conn.cursor(row_factory=dict_row) as cur:
        cur.execute("SELECT * FROM triage_results WHERE ticket_id = %s", (ticket_id,))
        return cur.fetchone()


def count_triage_results(conn: Connection, ticket_id: UUID | None = None) -> int:
    if ticket_id is None:
        row = conn.execute("SELECT count(*) FROM triage_results").fetchone()
    else:
        row = conn.execute(
            "SELECT count(*) FROM triage_results WHERE ticket_id = %s",
            (ticket_id,),
        ).fetchone()
    assert row is not None
    return int(row[0])


def stored_payload(row: dict[str, Any]) -> dict[str, Any]:
    if "payload" in row and isinstance(row["payload"], dict):
        payload = dict(row["payload"])
    else:
        payload = {
            "category": row["category"],
            "priority": row["priority"],
            "confidence": float(row["confidence"]),
            "citations": row["citations"],
            "drafted_reply": row["drafted_reply"],
            "escalated": row["escalated"],
            "trace": row["trace"],
            "usage": row["usage"],
        }
    payload["confidence"] = float(payload["confidence"])
    return payload


def db_now(conn: Connection) -> Any:
    row = conn.execute("SELECT now()").fetchone()
    assert row is not None
    return row[0]


def converse_usage(
    *,
    input_tokens: int = 10,
    output_tokens: int = 5,
) -> dict[str, int]:
    return {"inputTokens": input_tokens, "outputTokens": output_tokens}


def tool_use_block(
    name: str,
    arguments: Mapping[str, Any],
    *,
    tool_use_id: str,
) -> dict[str, Any]:
    return {
        "toolUse": {
            "toolUseId": tool_use_id,
            "name": name,
            "input": dict(arguments),
        }
    }


def tool_use_turn(
    name: str,
    arguments: Mapping[str, Any],
    *,
    tool_use_id: str = "tool-1",
    input_tokens: int = 10,
    output_tokens: int = 5,
) -> dict[str, Any]:
    return parallel_tool_use_turn(
        [(name, arguments, tool_use_id)],
        input_tokens=input_tokens,
        output_tokens=output_tokens,
    )


def parallel_tool_use_turn(
    calls: Sequence[tuple[str, Mapping[str, Any], str]],
    *,
    input_tokens: int = 10,
    output_tokens: int = 5,
) -> dict[str, Any]:
    return {
        "stopReason": "tool_use",
        "output": {
            "message": {
                "role": "assistant",
                "content": [
                    tool_use_block(name, arguments, tool_use_id=tool_use_id)
                    for name, arguments, tool_use_id in calls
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


def triage_json(
    *,
    category: str = "json_schema",
    priority: str = "high",
    confidence: float = 0.9,
    citations: Sequence[Mapping[str, Any] | str] | None = None,
    drafted_reply: str = "Set model_config extra to forbid.",
    escalated: bool = False,
) -> str:
    stored_citations: list[Any] = [] if citations is None else list(citations)
    return json.dumps(
        {
            "category": category,
            "priority": priority,
            "confidence": confidence,
            "citations": stored_citations,
            "drafted_reply": drafted_reply,
            "escalated": escalated,
        }
    )


def hits_from_messages(messages: Sequence[Mapping[str, Any]]) -> list[dict[str, Any]]:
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
                elif isinstance(payload, list):
                    for hit in payload:
                        if isinstance(hit, dict):
                            hits.append(hit)
    return hits


def citations_from_messages(messages: Sequence[Mapping[str, Any]]) -> list[dict[str, str]]:
    citations: list[dict[str, str]] = []
    seen: set[str] = set()
    for hit in hits_from_messages(messages):
        hit_id = str(hit.get("id", ""))
        if not hit_id or hit_id in seen:
            continue
        seen.add(hit_id)
        citations.append({"id": hit_id})
    return citations


def final_json_from_tools(
    *,
    category: str = "json_schema",
    priority: str = "high",
    confidence: float = 0.9,
    drafted_reply: str = "Set model_config extra to forbid.",
    escalated: bool = False,
    input_tokens: int = 10,
    output_tokens: int = 5,
    cite_tools: bool = True,
) -> Callable[[Sequence[Mapping[str, Any]]], dict[str, Any]]:
    def _build(messages: Sequence[Mapping[str, Any]]) -> dict[str, Any]:
        citations: Sequence[Mapping[str, Any] | str] = (
            citations_from_messages(messages) if cite_tools else []
        )
        return text_turn(
            triage_json(
                category=category,
                priority=priority,
                confidence=confidence,
                citations=citations,
                drafted_reply=drafted_reply,
                escalated=escalated,
            ),
            input_tokens=input_tokens,
            output_tokens=output_tokens,
        )

    return _build


def always_tool_turn(
    name: str = "search_docs",
) -> Callable[[Sequence[Mapping[str, Any]]], dict[str, Any]]:
    counter = {"n": 0}

    def _build(_messages: Sequence[Mapping[str, Any]]) -> dict[str, Any]:
        counter["n"] += 1
        return tool_use_turn(
            name,
            {"query_text": TICKET_TITLE},
            tool_use_id=f"tool-{counter['n']}",
        )

    return _build


def tool_results_from_call(call: Mapping[str, Any]) -> list[dict[str, Any]]:
    messages = call.get("messages")
    if not isinstance(messages, list):
        return []
    results: list[dict[str, Any]] = []
    for message in messages:
        if not isinstance(message, dict):
            continue
        content = message.get("content")
        if not isinstance(content, list):
            continue
        for block in content:
            if isinstance(block, dict) and "toolResult" in block:
                tool_result = block["toolResult"]
                if isinstance(tool_result, dict):
                    results.append(tool_result)
    return results


def tool_result_payloads(call: Mapping[str, Any]) -> list[Any]:
    payloads: list[Any] = []
    for tool_result in tool_results_from_call(call):
        content = tool_result.get("content")
        if not isinstance(content, list):
            continue
        for item in content:
            if isinstance(item, dict) and "json" in item:
                payloads.append(item["json"])
    return payloads


def conversation_contains_hit_fields(call: Mapping[str, Any]) -> bool:
    blob = json.dumps(call, default=str)
    return '"id"' in blob and '"title"' in blob and '"snippet"' in blob


def insert_existing_triage_result(
    conn: Connection,
    ticket_id: UUID,
    *,
    category: str = "bug",
    drafted_reply: str = "previous attempt",
) -> None:
    conn.execute(
        """
        INSERT INTO triage_results (
            ticket_id, category, priority, confidence, citations,
            drafted_reply, escalated, trace, usage
        ) VALUES (
            %s, %s, 'low', 0.1, '[]'::jsonb,
            %s, false, '[]'::jsonb,
            '{"model_id":"fake-triage","input_tokens":1,"output_tokens":1,"estimated_cost_usd":0.0}'::jsonb
        )
        """,
        (ticket_id, category, drafted_reply),
    )
    conn.commit()
