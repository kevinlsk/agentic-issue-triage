from __future__ import annotations

from collections.abc import Iterator
from datetime import datetime
from typing import Annotated, Any
from uuid import UUID

from fastapi import APIRouter, Depends, Header, Query
from fastapi.responses import JSONResponse
from psycopg import Connection
from psycopg.rows import dict_row
from pydantic import BaseModel, ConfigDict

from issue_triage.db import connect
from issue_triage.queue import Job, Ticket, submit_ticket
from issue_triage.settings import Settings

router = APIRouter()


class TicketCreate(BaseModel):
    model_config = ConfigDict(extra="ignore")

    title: str
    body: str = ""
    metadata: dict[str, Any] | None = None


class TicketOut(BaseModel):
    id: UUID
    title: str
    body: str
    idempotency_key: str
    metadata: dict[str, Any]
    created_at: datetime
    updated_at: datetime


class JobOut(BaseModel):
    id: UUID
    ticket_id: UUID
    status: str
    retry_count: int
    max_retries: int
    available_at: datetime
    last_error: str | None
    claimed_at: datetime | None
    claimed_by: str | None


class SubmitOut(BaseModel):
    ticket: TicketOut
    job: JobOut


class TicketDetailOut(BaseModel):
    ticket: TicketOut
    job: JobOut
    triage_result: dict[str, Any] | None = None


class TicketSummary(BaseModel):
    id: UUID
    title: str


class JobSummary(BaseModel):
    status: str


class TicketListItem(BaseModel):
    ticket: TicketSummary
    job: JobSummary


class TicketListOut(BaseModel):
    items: list[TicketListItem]
    total: int
    limit: int
    offset: int


def get_connection() -> Iterator[Connection]:
    connection = connect(Settings().database_url)
    try:
        yield connection
    except Exception:
        connection.rollback()
        raise
    finally:
        connection.close()


def error_body(code: str, message: str, field: str | None) -> dict[str, Any]:
    return {"error": {"code": code, "message": message, "field": field}}


def ticket_out(ticket: Ticket) -> TicketOut:
    return TicketOut(
        id=ticket.id,
        title=ticket.title,
        body=ticket.body,
        idempotency_key=ticket.idempotency_key,
        metadata=ticket.metadata,
        created_at=ticket.created_at,
        updated_at=ticket.updated_at,
    )


def job_out(job: Job) -> JobOut:
    return JobOut(
        id=job.id,
        ticket_id=job.ticket_id,
        status=job.status,
        retry_count=job.retry_count,
        max_retries=job.max_retries,
        available_at=job.available_at,
        last_error=job.last_error,
        claimed_at=job.claimed_at,
        claimed_by=job.claimed_by,
    )


def submit_payload(ticket: Ticket, job: Job) -> dict[str, Any]:
    return SubmitOut(ticket=ticket_out(ticket), job=job_out(job)).model_dump(mode="json")


def load_ticket_detail(connection: Connection, ticket_id: UUID) -> TicketDetailOut | None:
    with connection.cursor(row_factory=dict_row) as cur:
        cur.execute(
            """
            SELECT
                t.id AS ticket_id,
                t.idempotency_key,
                t.title,
                t.body,
                t.metadata,
                t.created_at AS ticket_created_at,
                t.updated_at AS ticket_updated_at,
                j.id AS job_id,
                j.ticket_id,
                j.status,
                j.retry_count,
                j.max_retries,
                j.available_at,
                j.last_error,
                j.claimed_at,
                j.claimed_by,
                r.category,
                r.priority,
                r.confidence,
                r.citations,
                r.drafted_reply,
                r.escalated,
                r.trace,
                r.usage
            FROM tickets t
            JOIN triage_jobs j ON j.ticket_id = t.id
            LEFT JOIN triage_results r ON r.ticket_id = t.id
            WHERE t.id = %s
            """,
            (ticket_id,),
        )
        row = cur.fetchone()
    if row is None:
        return None
    metadata = row["metadata"]
    if not isinstance(metadata, dict):
        metadata = {}
    ticket = TicketOut(
        id=row["ticket_id"],
        title=row["title"],
        body=row["body"],
        idempotency_key=row["idempotency_key"],
        metadata=metadata,
        created_at=row["ticket_created_at"],
        updated_at=row["ticket_updated_at"],
    )
    job = JobOut(
        id=row["job_id"],
        ticket_id=row["ticket_id"],
        status=row["status"],
        retry_count=row["retry_count"],
        max_retries=row["max_retries"],
        available_at=row["available_at"],
        last_error=row["last_error"],
        claimed_at=row["claimed_at"],
        claimed_by=row["claimed_by"],
    )
    return TicketDetailOut(
        ticket=ticket,
        job=job,
        triage_result=_triage_result_from_row(row),
    )


def _triage_result_from_row(row: dict[str, Any]) -> dict[str, Any] | None:
    if row["category"] is None:
        return None
    citations = row["citations"]
    trace = row["trace"]
    usage = row["usage"]
    if not isinstance(citations, list):
        citations = []
    if not isinstance(trace, list):
        trace = []
    if not isinstance(usage, dict):
        usage = {}
    serialized_citations = []
    for citation in citations:
        if not isinstance(citation, dict):
            continue
        serialized_citations.append(
            {
                "id": str(citation.get("id")),
                "source_type": citation.get("source_type"),
                "title": citation.get("title"),
                "snippet": citation.get("snippet"),
            }
        )
    return {
        "category": row["category"],
        "priority": row["priority"],
        "confidence": float(row["confidence"]),
        "citations": serialized_citations,
        "drafted_reply": row["drafted_reply"],
        "escalated": bool(row["escalated"]),
        "trace": trace,
        "usage": usage,
    }


def load_ticket_page(connection: Connection, *, limit: int, offset: int) -> TicketListOut:
    with connection.cursor(row_factory=dict_row) as cur:
        cur.execute("SELECT count(*) AS total FROM tickets")
        total_row = cur.fetchone()
        total = 0 if total_row is None else int(total_row["total"])
        cur.execute(
            """
            SELECT t.id, t.title, j.status
            FROM tickets t
            JOIN triage_jobs j ON j.ticket_id = t.id
            ORDER BY t.created_at DESC, t.id DESC
            LIMIT %s OFFSET %s
            """,
            (limit, offset),
        )
        rows = cur.fetchall()
    items = [
        TicketListItem(
            ticket=TicketSummary(id=row["id"], title=row["title"]),
            job=JobSummary(status=row["status"]),
        )
        for row in rows
    ]
    return TicketListOut(items=items, total=total, limit=limit, offset=offset)


@router.post("/tickets")
def create_ticket(
    payload: TicketCreate,
    idempotency_key: Annotated[str, Header(alias="Idempotency-Key")],
    connection: Annotated[Connection, Depends(get_connection)],
) -> JSONResponse:
    result = submit_ticket(
        connection,
        idempotency_key=idempotency_key,
        title=payload.title,
        body=payload.body,
        metadata=payload.metadata,
    )
    connection.commit()
    if result.outcome == "conflict":
        return JSONResponse(
            status_code=409,
            content=error_body(
                "idempotency_conflict",
                "idempotency key already used with a different payload",
                "Idempotency-Key",
            ),
        )
    status_code = 202 if result.outcome == "created" else 200
    return JSONResponse(
        status_code=status_code,
        content=submit_payload(result.ticket, result.job),
    )


@router.get("/tickets")
def list_tickets(
    connection: Annotated[Connection, Depends(get_connection)],
    limit: Annotated[int, Query(ge=1, le=100)] = 20,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> dict[str, Any]:
    page = load_ticket_page(connection, limit=limit, offset=offset)
    return page.model_dump(mode="json")


@router.get("/tickets/{ticket_id}")
def get_ticket(
    ticket_id: UUID,
    connection: Annotated[Connection, Depends(get_connection)],
) -> JSONResponse:
    detail = load_ticket_detail(connection, ticket_id)
    if detail is None:
        return JSONResponse(
            status_code=404,
            content=error_body("not_found", "ticket not found", "id"),
        )
    return JSONResponse(status_code=200, content=detail.model_dump(mode="json"))
