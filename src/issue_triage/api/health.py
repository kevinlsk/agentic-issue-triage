from __future__ import annotations

import psycopg
from fastapi import APIRouter
from fastapi.responses import JSONResponse

from issue_triage.api.errors import error_body
from issue_triage.settings import Settings

router = APIRouter()
READY_CONNECT_TIMEOUT_SECONDS = 2


def database_is_ready(database_url: str) -> bool:
    try:
        with psycopg.connect(
            database_url,
            connect_timeout=READY_CONNECT_TIMEOUT_SECONDS,
        ) as connection:
            connection.execute("SELECT 1")
    except Exception:
        return False
    return True


@router.get("/health/live")
def live() -> dict[str, str]:
    return {"status": "live"}


@router.get("/health/ready")
def ready() -> JSONResponse:
    if database_is_ready(Settings().database_url):
        return JSONResponse(status_code=200, content={"status": "ready"})
    return JSONResponse(
        status_code=503,
        content=error_body("not_ready", "database is not ready", None),
    )
