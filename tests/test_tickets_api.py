from __future__ import annotations

import time
from datetime import UTC, datetime, timedelta
from uuid import UUID

import httpx
import psycopg
import pytest
from fastapi.testclient import TestClient
from psycopg import Connection

from fixtures_m9 import (
    UNKNOWN_TICKET_ID,
    assert_error_envelope,
    assert_job_payload,
    assert_ticket_payload,
    count_jobs,
    count_jobs_for_ticket,
    count_tickets,
    fetch_job_by_ticket,
    fetch_ticket,
    post_ticket,
    set_job_status,
    set_ticket_created_at,
)
from fixtures_m9 import api_client as api_client
from fixtures_m9 import api_db as api_db
from fixtures_m9 import live_api_url as live_api_url


def test_post_tickets_returns_202_with_the_ticket_and_a_pending_job(
    api_client: TestClient,
    api_db: Connection,
) -> None:
    response = post_ticket(
        api_client,
        idempotency_key="k1",
        payload={"title": "Crash on schema", "body": "repro", "metadata": {"source": "ui"}},
    )
    assert response.status_code == 202
    payload = response.json()
    ticket = payload["ticket"]
    job = payload["job"]
    assert_ticket_payload(ticket)
    assert ticket["title"] == "Crash on schema"
    assert ticket["body"] == "repro"
    assert ticket["idempotency_key"] == "k1"
    assert ticket["metadata"] == {"source": "ui"}
    assert_job_payload(job, ticket["id"])
    assert job["status"] == "pending"
    assert job["ticket_id"] == ticket["id"]
    assert count_tickets(api_db) == 1
    assert count_jobs(api_db) == 1
    stored = fetch_ticket(api_db, ticket["id"])
    assert stored["title"] == "Crash on schema"
    assert stored["idempotency_key"] == "k1"


def test_duplicate_idempotency_key_with_the_same_payload_returns_200_and_does_not_enqueue_a_second_job(  # noqa: E501
    api_client: TestClient,
    api_db: Connection,
) -> None:
    body = {"title": "Crash on schema", "body": "repro", "metadata": {"source": "ui"}}
    first = post_ticket(api_client, idempotency_key="k1", payload=body)
    assert first.status_code == 202
    ticket_id = first.json()["ticket"]["id"]
    job_id = first.json()["job"]["id"]
    second = post_ticket(api_client, idempotency_key="k1", payload=body)
    assert second.status_code == 200
    replayed = second.json()
    assert replayed["ticket"]["id"] == ticket_id
    assert replayed["job"]["id"] == job_id
    assert count_jobs_for_ticket(api_db, ticket_id) == 1
    assert count_tickets(api_db) == 1
    assert count_jobs(api_db) == 1


def test_duplicate_idempotency_key_with_a_different_title_or_body_returns_409(
    api_client: TestClient,
    api_db: Connection,
) -> None:
    created = post_ticket(
        api_client,
        idempotency_key="k1",
        payload={"title": "A", "body": "original"},
    )
    assert created.status_code == 202
    ticket_id = created.json()["ticket"]["id"]
    conflict = post_ticket(
        api_client,
        idempotency_key="k1",
        payload={"title": "B", "body": "original"},
    )
    assert conflict.status_code == 409
    assert_error_envelope(conflict.json(), code="idempotency_conflict")
    assert count_tickets(api_db) == 1
    assert count_jobs(api_db) == 1
    assert count_jobs_for_ticket(api_db, ticket_id) == 1
    stored = fetch_ticket(api_db, ticket_id)
    assert stored["title"] == "A"


def test_get_tickets_id_returns_the_ticket_job_status_and_null_triage_result(
    api_client: TestClient,
) -> None:
    created = post_ticket(
        api_client,
        idempotency_key="lookup-1",
        payload={"title": "Lookup", "body": "details", "metadata": {"source": "ui"}},
    )
    assert created.status_code == 202
    ticket_id = created.json()["ticket"]["id"]
    job_id = created.json()["job"]["id"]
    response = api_client.get(f"/tickets/{ticket_id}")
    assert response.status_code == 200
    payload = response.json()
    assert set(payload) == {"ticket", "job", "triage_result"}
    ticket = payload["ticket"]
    job = payload["job"]
    assert_ticket_payload(ticket)
    assert ticket["id"] == ticket_id
    assert ticket["title"] == "Lookup"
    assert ticket["body"] == "details"
    assert ticket["idempotency_key"] == "lookup-1"
    assert ticket["metadata"] == {"source": "ui"}
    assert_job_payload(job, ticket_id)
    assert job["id"] == job_id
    assert job["status"] == "pending"
    assert job["retry_count"] == 0
    assert job["max_retries"] == 3
    assert job["last_error"] is None
    assert job["claimed_at"] is None
    assert job["claimed_by"] is None
    assert "triage_result" in payload
    assert payload["triage_result"] is None


@pytest.mark.parametrize("status", ["pending", "in_progress", "completed"])
def test_get_tickets_id_keeps_triage_result_null_even_if_the_job_is_in_progress_or_completed(
    api_client: TestClient,
    api_db: Connection,
    status: str,
) -> None:
    created = post_ticket(
        api_client,
        idempotency_key=f"status-{status}",
        payload={"title": "Status ticket", "body": "body"},
    )
    assert created.status_code == 202
    ticket_id = created.json()["ticket"]["id"]
    set_job_status(api_db, ticket_id, status)
    response = api_client.get(f"/tickets/{ticket_id}")
    assert response.status_code == 200
    payload = response.json()
    assert "triage_result" in payload
    assert payload["triage_result"] is None
    assert payload["job"]["status"] == status


def test_get_tickets_id_for_an_unknown_uuid_returns_404(api_client: TestClient) -> None:
    response = api_client.get(f"/tickets/{UNKNOWN_TICKET_ID}")
    assert response.status_code == 404
    assert_error_envelope(response.json(), code="not_found")


def test_get_tickets_id_with_a_malformed_uuid_returns_422(api_client: TestClient) -> None:
    response = api_client.get("/tickets/not-a-uuid")
    assert response.status_code == 422


def test_get_tickets_lists_recent_tickets_with_limit_offset_pagination(
    api_client: TestClient,
    api_db: Connection,
) -> None:
    created_ids: list[str] = []
    base = datetime(2026, 1, 1, tzinfo=UTC)
    for index in range(5):
        created = post_ticket(
            api_client,
            idempotency_key=f"page-{index}",
            payload={"title": f"Ticket {index}", "body": "body"},
        )
        assert created.status_code == 202
        ticket_id = created.json()["ticket"]["id"]
        created_ids.append(ticket_id)
        set_ticket_created_at(api_db, ticket_id, base + timedelta(minutes=index))
    pages = [
        api_client.get("/tickets", params={"limit": 2, "offset": 0}),
        api_client.get("/tickets", params={"limit": 2, "offset": 2}),
        api_client.get("/tickets", params={"limit": 2, "offset": 4}),
    ]
    collected: list[str] = []
    expected_offsets = [0, 2, 4]
    for response, offset in zip(pages, expected_offsets, strict=True):
        assert response.status_code == 200
        payload = response.json()
        assert set(payload) == {"items", "total", "limit", "offset"}
        assert payload["total"] == 5
        assert payload["limit"] == 2
        assert payload["offset"] == offset
        assert isinstance(payload["items"], list)
        assert len(payload["items"]) <= 2
        for item in payload["items"]:
            assert set(item) == {"ticket", "job"}
            assert set(item["ticket"]) >= {"id", "title"}
            UUID(str(item["ticket"]["id"]))
            assert isinstance(item["ticket"]["title"], str)
            assert item["job"]["status"] in {
                "pending",
                "in_progress",
                "completed",
                "failed",
                "dead_letter",
            }
            collected.append(item["ticket"]["id"])
    assert len(collected) == 5
    assert len(set(collected)) == 5
    assert set(collected) == set(created_ids)
    expected_order = list(reversed(created_ids))
    assert collected == expected_order


def test_pagination_defaults_and_bounds(api_client: TestClient) -> None:
    for index in range(25):
        created = post_ticket(
            api_client,
            idempotency_key=f"default-{index}",
            payload={"title": f"Ticket {index}", "body": "body"},
        )
        assert created.status_code == 202
    default_page = api_client.get("/tickets")
    assert default_page.status_code == 200
    payload = default_page.json()
    assert payload["total"] == 25
    assert payload["limit"] == 20
    assert payload["offset"] == 0
    assert isinstance(payload["items"], list)
    assert len(payload["items"]) <= 20
    assert api_client.get("/tickets", params={"limit": 1000}).status_code == 422
    assert api_client.get("/tickets", params={"limit": 0}).status_code == 422
    assert api_client.get("/tickets", params={"limit": -1}).status_code == 422
    assert api_client.get("/tickets", params={"offset": -1}).status_code == 422
    past_end = api_client.get("/tickets", params={"offset": 25})
    assert past_end.status_code == 200
    assert past_end.json() == {"items": [], "total": 25, "limit": 20, "offset": 25}


def test_post_tickets_with_missing_body_defaults_body_to_empty_string(
    api_client: TestClient,
    api_db: Connection,
) -> None:
    response = post_ticket(
        api_client,
        idempotency_key="title-only",
        payload={"title": "Only title"},
    )
    assert response.status_code == 202
    ticket = response.json()["ticket"]
    assert ticket["body"] == ""
    stored = fetch_ticket(api_db, ticket["id"])
    assert stored["body"] == ""
    job = fetch_job_by_ticket(api_db, ticket["id"])
    assert job["status"] == "pending"


def test_extra_json_properties_on_post_tickets_are_ignored(
    api_client: TestClient,
    api_db: Connection,
) -> None:
    response = post_ticket(
        api_client,
        idempotency_key="extra-field",
        payload={"title": "T", "body": "", "unknown_field": 1},
    )
    assert response.status_code == 202
    ticket = response.json()["ticket"]
    assert ticket["title"] == "T"
    assert ticket["body"] == ""
    assert "unknown_field" not in ticket
    stored = fetch_ticket(api_db, ticket["id"])
    assert stored["title"] == "T"
    assert count_tickets(api_db) == 1
    assert count_jobs(api_db) == 1


def test_post_tickets_commits_rows_before_the_http_response_is_sent(
    live_api_url: str,
    migrated_database: str,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    original_commit = Connection.commit

    def delayed_commit(connection: Connection) -> None:
        time.sleep(1.5)
        original_commit(connection)

    monkeypatch.setattr(Connection, "commit", delayed_commit)
    response = httpx.post(
        f"{live_api_url}/tickets",
        headers={"Idempotency-Key": "commit-before-response"},
        json={"title": "Committed", "body": "visible"},
        timeout=10,
    )
    assert response.status_code == 202
    ticket_id = response.json()["ticket"]["id"]
    job_id = response.json()["job"]["id"]
    with psycopg.connect(migrated_database) as observer:
        ticket_row = observer.execute(
            "SELECT id FROM tickets WHERE id = %s",
            (ticket_id,),
        ).fetchone()
        job_row = observer.execute(
            "SELECT id FROM triage_jobs WHERE id = %s AND ticket_id = %s",
            (job_id, ticket_id),
        ).fetchone()
    assert ticket_row is not None
    assert job_row is not None
    lookup = httpx.get(f"{live_api_url}/tickets/{ticket_id}", timeout=10)
    assert lookup.status_code == 200
    assert lookup.json()["ticket"]["id"] == ticket_id
    assert lookup.json()["job"]["id"] == job_id
