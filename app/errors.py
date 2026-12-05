"""Turns every error into the shape in docs/API_CONTRACT.md: {"error": {"code", "message"}}.

Raise ApiError from a route for the codes in the contract, e.g.
    raise ApiError(404, "patient_not_found", "Patient not found")
"""

import logging

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

from app.schemas.common import ErrorBody, ErrorResponse

logger = logging.getLogger(__name__)


class ApiError(Exception):
    """An error the app is meant to see: a fixed code and an English message for developers."""

    def __init__(self, status_code: int, code: str, message: str) -> None:
        super().__init__(message)
        self.status_code = status_code
        self.code = code
        self.message = message


def error_response(
    status_code: int, code: str, message: str, fields: list[str] | None = None
) -> JSONResponse:
    body = ErrorResponse(error=ErrorBody(code=code, message=message, fields=fields))
    return JSONResponse(status_code=status_code, content=body.model_dump(exclude_none=True))


def _field_path(loc: tuple) -> str:
    # loc starts with where the value came from ("body", "query", "path"); the contract leaves
    # that out: ("body", "session_memories", 0, "end_time") -> "session_memories.0.end_time".
    parts = loc[1:] or loc
    return ".".join(str(part) for part in parts)


async def _api_error(_: Request, exc: ApiError) -> JSONResponse:
    return error_response(exc.status_code, exc.code, exc.message)


async def _validation_error(_: Request, exc: RequestValidationError) -> JSONResponse:
    fields = list(dict.fromkeys(_field_path(error["loc"]) for error in exc.errors()))
    return error_response(422, "validation_error", "Request is not valid", fields)


async def _http_error(_: Request, exc: StarletteHTTPException) -> JSONResponse:
    # Errors FastAPI raises itself, e.g. a path with no endpoint (404) or the wrong method (405).
    codes = {404: "not_found", 405: "method_not_allowed"}
    code = codes.get(exc.status_code, "http_error")
    return error_response(exc.status_code, code, str(exc.detail))


async def _unexpected_error(_: Request, exc: Exception) -> JSONResponse:
    # Logged here with the stack trace; the app only ever sees the code (no SQL, no trace).
    logger.exception("Unexpected error", exc_info=exc)
    return error_response(500, "internal_error", "Something went wrong")


def add_error_handlers(app: FastAPI) -> None:
    app.add_exception_handler(ApiError, _api_error)
    app.add_exception_handler(RequestValidationError, _validation_error)
    app.add_exception_handler(StarletteHTTPException, _http_error)
    app.add_exception_handler(Exception, _unexpected_error)
