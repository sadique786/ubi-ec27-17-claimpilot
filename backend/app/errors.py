"""One error shape for every failure, plus a request ID on every response.

    {"error": {"code": "UNAUTHENTICATED", "message": "...", "details": [], "request_id": "..."}}

Internal details (exception text, SQL, stack traces, submitted values) are logged
server-side with the request ID and never sent to the client. The same middleware also
writes one log line per request, with its duration (NFR-2, AC-05).
"""

import logging
import re
import time
import traceback
import uuid

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from pydantic import BaseModel
from sqlalchemy import exc as sa_exc
from starlette.exceptions import HTTPException as StarletteHTTPException

from backend.app.logs import request_id_var

log = logging.getLogger("backend.errors")
request_log = logging.getLogger("backend.requests")

REQUEST_ID_HEADER = "X-Request-ID"
_VALID_REQUEST_ID = re.compile(r"^[A-Za-z0-9._-]{1,64}\Z")

STATUS_CODES = {
    400: "BAD_REQUEST",
    401: "UNAUTHENTICATED",
    403: "FORBIDDEN",
    404: "NOT_FOUND",
    405: "METHOD_NOT_ALLOWED",
    409: "CONFLICT",
    422: "VALIDATION_ERROR",
    500: "INTERNAL_ERROR",
    503: "SERVICE_UNAVAILABLE",
}


class ErrorDetail(BaseModel):
    field: str
    problem: str


class ErrorBody(BaseModel):
    code: str
    message: str
    details: list[ErrorDetail]
    request_id: str


class ErrorResponse(BaseModel):
    error: ErrorBody


class RequestProblem(Exception):
    """A request that is refused with details about the fields involved."""

    def __init__(self, status: int, message: str, details: list[ErrorDetail]) -> None:
        super().__init__(message)
        self.status = status
        self.message = message
        self.details = details


def error_responses(*statuses: int) -> dict[int | str, dict]:
    """The `responses=` value that shows our error schema in Swagger (AC-10)."""
    return {
        status: {"model": ErrorResponse, "description": STATUS_CODES[status]} for status in statuses
    }


def request_id_of(request: Request) -> str:
    return getattr(request.state, "request_id", "unknown")


def error_response(
    request: Request, status: int, message: str, details: list | None = None, headers=None
) -> JSONResponse:
    request_id = request_id_of(request)
    body = {
        "error": {
            "code": STATUS_CODES.get(status, "INTERNAL_ERROR"),
            "message": message,
            "details": details or [],
            "request_id": request_id,
        }
    }
    return JSONResponse(
        body, status_code=status, headers={**(headers or {}), REQUEST_ID_HEADER: request_id}
    )


async def _http_error(request: Request, exc: StarletteHTTPException) -> JSONResponse:
    message = exc.detail if isinstance(exc.detail, str) else "Request failed"
    return error_response(request, exc.status_code, message, headers=exc.headers)


async def _request_problem(request: Request, exc: RequestProblem) -> JSONResponse:
    details = [detail.model_dump() for detail in exc.details]
    return error_response(request, exc.status, exc.message, details)


async def _validation_error(request: Request, exc: RequestValidationError) -> JSONResponse:
    # Only the field location and the problem; the submitted value ("input") is left out
    # so a password or other sensitive input is never echoed back.
    details = [
        {"field": ".".join(str(part) for part in err["loc"]), "problem": err["msg"]}
        for err in exc.errors()
    ]
    return error_response(request, 422, "Request validation failed", details)


def _database_status(exc: sa_exc.DBAPIError) -> int:
    """HTTP status for a database error, from its SQLSTATE (PostgreSQL appendix A)."""
    state = getattr(exc.orig, "sqlstate", None) or ""
    if state in {"23503", "23505"}:  # foreign key, unique
        return 409
    if state in {"23502", "23514"} or state.startswith("22"):  # not null, check, bad value
        return 422
    if state.startswith(("08", "53", "57P")):  # connection, out of resources, shutdown
        return 503
    if not state:  # raised by the driver before PostgreSQL answered
        if isinstance(exc, sa_exc.DataError):  # e.g. a null character in text
            return 422
        if isinstance(exc, sa_exc.OperationalError):  # cannot connect
            return 503
    return 500


_DATABASE_MESSAGES = {
    409: "The request conflicts with existing data",
    422: "The database rejected a value in the request",
    503: "The database is not available, try again later",
    500: "Internal server error",
}


async def _database_error(request: Request, exc: sa_exc.DBAPIError) -> JSONResponse:
    # PostgreSQL's own message can quote a whole row ("Failing row contains ..."), so only
    # its code, the names involved, the SQL without values and the code path are logged.
    status = _database_status(exc)
    diag = getattr(exc.orig, "diag", None)
    log.error(
        "database error",
        extra={
            "fields": {
                "status": status,
                "error_type": type(exc.orig).__name__,
                "sqlstate": getattr(exc.orig, "sqlstate", None),
                "table": getattr(diag, "table_name", None),
                "constraint": getattr(diag, "constraint_name", None),
                "sql": exc.statement,
                "stack": "".join(traceback.format_tb(exc.__traceback__)),
            }
        },
    )
    return error_response(request, status, _DATABASE_MESSAGES[status])


async def _pool_timeout(request: Request, exc: sa_exc.TimeoutError) -> JSONResponse:
    log.error("no free database connection")
    return error_response(request, 503, _DATABASE_MESSAGES[503])


def _route_template(request: Request) -> str | None:
    """The matched route with its prefix, e.g. /api/v1/claims/{claim_id}; None if no match.

    Starlette stores the route without the prefixes of the routers that include it, so
    the missing leading segments are taken from the path. Never returns path values.
    """
    route = request.scope.get("route")
    if route is None:
        return None
    path, template = request.url.path.split("/"), route.path.split("/")
    prefix_length = len(path) - len(template)
    return "/".join(["", *path[1 : 1 + prefix_length], *template[1:]])


def _log_request(request: Request, status: int, started: float) -> None:
    request_log.log(
        logging.ERROR if status >= 500 else logging.INFO,
        "request",
        extra={
            "fields": {
                "method": request.method,
                # The template (/claims/{claim_id}), never the raw path or query string.
                "route": _route_template(request),
                "status": status,
                "duration_ms": round((time.perf_counter() - started) * 1000, 1),
                "user_id": getattr(request.state, "user_id", None),
            }
        },
    )


def install(app: FastAPI) -> None:
    """Call after every other add_middleware, so this one is outermost and sees them all."""

    @app.middleware("http")
    async def request_id_and_log(request: Request, call_next):
        started = time.perf_counter()
        incoming = request.headers.get(REQUEST_ID_HEADER, "")
        request.state.request_id = (
            incoming if _VALID_REQUEST_ID.match(incoming) else uuid.uuid4().hex
        )
        request_id_var.set(request.state.request_id)
        try:
            response = await call_next(request)
        except Exception:  # nothing below handled it: a bug, answered with a plain 500
            log.exception("unhandled error")
            response = error_response(request, 500, "Internal server error")
        response.headers[REQUEST_ID_HEADER] = request.state.request_id
        _log_request(request, response.status_code, started)
        return response

    app.add_exception_handler(StarletteHTTPException, _http_error)
    app.add_exception_handler(RequestProblem, _request_problem)
    app.add_exception_handler(RequestValidationError, _validation_error)
    app.add_exception_handler(sa_exc.DBAPIError, _database_error)
    app.add_exception_handler(sa_exc.TimeoutError, _pool_timeout)
