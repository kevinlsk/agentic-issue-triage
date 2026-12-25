from __future__ import annotations

import pytest
from fastapi.testclient import TestClient
from psycopg import Connection

from fixtures_m14 import api_client as api_client
from fixtures_m14 import api_db as api_db
from fixtures_m14 import (
    assert_error_envelope,
    closed_port_database_url,
    count_tickets,
    executed_connectivity_check,
    post_ticket,
    recorded_connects,
    recorded_sql,
)
from fixtures_m14 import health_client as health_client


def test_get_health_live_returns_200_without_touching_postgres(
    health_client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("DATABASE_URL", closed_port_database_url())
    connects = recorded_connects(monkeypatch)
    statements = recorded_sql(monkeypatch)
    response = health_client.get("/health/live")
    assert response.status_code == 200
    payload = response.json()
    assert isinstance(payload, dict)
    assert payload["status"] == "live"
    assert connects == []
    assert statements == []


def test_get_health_ready_returns_200_when_postgres_is_reachable(
    health_client: TestClient,
    migrated_database: str,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("DATABASE_URL", migrated_database)
    statements = recorded_sql(monkeypatch)
    response = health_client.get("/health/ready")
    assert response.status_code == 200
    payload = response.json()
    assert isinstance(payload, dict)
    assert payload["status"] == "ready"
    assert executed_connectivity_check(statements)


def test_get_health_ready_returns_503_when_postgres_is_unreachable(
    health_client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("DATABASE_URL", closed_port_database_url())
    ready = health_client.get("/health/ready")
    assert ready.status_code == 503
    assert_error_envelope(ready.json(), code="not_ready")
    live = health_client.get("/health/live")
    assert live.status_code == 200
    assert live.json()["status"] == "live"


def test_missing_title_returns_structured_422(
    api_client: TestClient,
    api_db: Connection,
) -> None:
    response = post_ticket(
        api_client,
        idempotency_key="missing-title",
        payload={"body": "x"},
    )
    assert response.status_code == 422
    assert_error_envelope(response.json(), code="validation_error", field="title")
    assert count_tickets(api_db) == 0


def test_blank_title_returns_structured_422(
    api_client: TestClient,
    api_db: Connection,
) -> None:
    response = post_ticket(
        api_client,
        idempotency_key="blank-title",
        payload={"title": "   ", "body": "x"},
    )
    assert response.status_code == 422
    assert_error_envelope(response.json(), code="validation_error", field="title")
    assert count_tickets(api_db) == 0


def test_missing_idempotency_key_returns_structured_422(
    api_client: TestClient,
    api_db: Connection,
) -> None:
    response = post_ticket(
        api_client,
        payload={"title": "T", "body": "x"},
    )
    assert response.status_code == 422
    assert_error_envelope(
        response.json(),
        code="validation_error",
        field="Idempotency-Key",
    )
    assert count_tickets(api_db) == 0


def test_blank_idempotency_key_returns_structured_422(
    api_client: TestClient,
    api_db: Connection,
) -> None:
    response = post_ticket(
        api_client,
        idempotency_key="  ",
        payload={"title": "T", "body": "x"},
    )
    assert response.status_code == 422
    assert_error_envelope(
        response.json(),
        code="validation_error",
        field="Idempotency-Key",
    )
    assert count_tickets(api_db) == 0


def test_empty_json_body_returns_structured_422(api_client: TestClient) -> None:
    response = post_ticket(
        api_client,
        idempotency_key="empty-body",
        payload={},
    )
    assert response.status_code == 422
    assert_error_envelope(response.json(), code="validation_error", field="title")


def test_malformed_ticket_uuid_and_out_of_range_pagination_use_the_same_422_envelope(
    api_client: TestClient,
) -> None:
    malformed = api_client.get("/tickets/not-a-uuid")
    assert malformed.status_code == 422
    malformed_error = assert_error_envelope(malformed.json(), code="validation_error")
    assert isinstance(malformed_error["field"], str)
    assert malformed_error["field"]
    pagination = api_client.get("/tickets", params={"limit": 1000})
    assert pagination.status_code == 422
    pagination_error = assert_error_envelope(pagination.json(), code="validation_error")
    assert pagination_error["field"] == "limit"
