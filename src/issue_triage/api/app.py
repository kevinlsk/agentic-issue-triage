from collections.abc import Awaitable, Callable

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from starlette.responses import Response

from issue_triage.api.errors import handle_validation_error, reject_blank_ticket_fields
from issue_triage.api.health import router as health_router
from issue_triage.api.tickets import router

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
