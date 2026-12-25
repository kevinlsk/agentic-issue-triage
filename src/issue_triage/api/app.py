from collections.abc import Awaitable, Callable
from time import perf_counter

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from starlette.responses import Response

from issue_triage.api.errors import handle_validation_error, reject_blank_ticket_fields
from issue_triage.api.health import router as health_router
from issue_triage.api.tickets import router
from issue_triage.telemetry import instrument_app, record_http_duration, setup_telemetry

setup_telemetry()
app = FastAPI()
app.include_router(router)
app.include_router(health_router)
app.add_exception_handler(RequestValidationError, handle_validation_error)


@app.middleware("http")
async def reject_blank_ticket_create_fields(
    request: Request,
    call_next: Callable[[Request], Awaitable[Response]],
) -> Response:
    rejected = await reject_blank_ticket_fields(request)
    if rejected is not None:
        return rejected
    return await call_next(request)


@app.middleware("http")
async def record_request_duration(
    request: Request,
    call_next: Callable[[Request], Awaitable[Response]],
) -> Response:
    started = perf_counter()
    response = await call_next(request)
    record_http_duration((perf_counter() - started) * 1000.0)
    return response


instrument_app(app)
