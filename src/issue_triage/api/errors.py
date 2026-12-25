from __future__ import annotations

import json
from collections.abc import Sequence
from typing import Any

from fastapi import Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse

LOCATION_PREFIXES = {"body", "query", "path", "header", "cookie"}
HEADER_FIELD_NAMES = {"idempotency-key": "Idempotency-Key"}


def error_body(code: str, message: str, field: str | None) -> dict[str, Any]:
    return {"error": {"code": code, "message": message, "field": field}}


def validation_error_response(message: str, field: str | None) -> JSONResponse:
    return JSONResponse(
        status_code=422,
        content=error_body("validation_error", message, field),
    )


def canonical_field_name(location: str, name: str) -> str:
    if location == "header":
        return HEADER_FIELD_NAMES.get(name.lower(), name)
    return name


def field_from_validation_errors(errors: Sequence[Any]) -> str | None:
    if not errors:
        return None
    first = errors[0]
    if not isinstance(first, dict):
        return None
    location = first.get("loc") or ()
    if not isinstance(location, (list, tuple)) or not location:
        return None
    prefix = str(location[0])
    names = [item for item in location if str(item) not in LOCATION_PREFIXES]
    if not names:
        return None
    return canonical_field_name(prefix, str(names[-1]))


def message_from_validation_errors(errors: Sequence[Any]) -> str:
    if not errors:
        return "request validation failed"
    first = errors[0]
    if isinstance(first, dict):
        message = first.get("msg")
        if isinstance(message, str) and message:
            return message
    return "request validation failed"


async def handle_validation_error(request: Request, exc: Exception) -> JSONResponse:
    del request
    errors = exc.errors() if isinstance(exc, RequestValidationError) else []
    return validation_error_response(
        message_from_validation_errors(errors),
        field_from_validation_errors(errors),
    )


def is_blank(value: str) -> bool:
    return value.strip() == ""


async def reject_blank_ticket_fields(request: Request) -> JSONResponse | None:
    if request.method != "POST" or request.url.path != "/tickets":
        return None
    idempotency_key = request.headers.get("idempotency-key")
    if idempotency_key is not None and is_blank(idempotency_key):
        return validation_error_response(
            "Idempotency-Key must not be blank",
            "Idempotency-Key",
        )
    raw_body = await request.body()
    if not raw_body:
        return None
    try:
        payload = json.loads(raw_body)
    except json.JSONDecodeError:
        return None
    if not isinstance(payload, dict):
        return None
    title = payload.get("title")
    if isinstance(title, str) and is_blank(title):
        return validation_error_response("title must not be blank", "title")
    return None
