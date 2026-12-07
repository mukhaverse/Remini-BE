"""Request logging and the request size limit (BE-07).

Both are plain ASGI middleware, so they see every request first, before it reaches an endpoint.
"""

import logging
import time

from sqlalchemy.exc import DBAPIError
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from app.errors import error_response

# Every log line from the app goes through the "app" logger (app.requests, app.errors ...).
logger = logging.getLogger("app.requests")
errors_logger = logging.getLogger("app.errors")

MAX_BODY_BYTES = 1024 * 1024  # 1 MB: a finished session is a few KB of JSON, never images


def setup_logging() -> None:
    """Print the app's log lines in the terminal next to uvicorn's own lines."""
    app_logger = logging.getLogger("app")
    if not app_logger.handlers:
        handler = logging.StreamHandler()
        handler.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(name)s: %(message)s"))
        app_logger.addHandler(handler)
    app_logger.setLevel(logging.INFO)
    if not any(isinstance(f, HideDatabaseValues) for f in errors_logger.filters):
        errors_logger.addFilter(HideDatabaseValues())


class DatabaseError(Exception):
    """Stands in for a database error in the log, without the values it carried."""


class HideDatabaseValues(logging.Filter):
    """Keeps personal details out of logged database errors.

    PostgreSQL's own messages can repeat the values sent, e.g.
    'Key (name)=(...) already exists'. For a database error the log keeps the error type, the
    SQL (with placeholders, not values) and the traceback, and drops the database's message.
    """

    def filter(self, record: logging.LogRecord) -> bool:
        if record.exc_info and isinstance(record.exc_info[1], DBAPIError):
            error = record.exc_info[1]
            kind = type(error.orig).__name__ if error.orig is not None else type(error).__name__
            sql = f" [SQL: {error.statement}]" if error.statement else ""
            hidden = DatabaseError(f"{kind} (details hidden){sql}")
            record.exc_info = (DatabaseError, hidden, record.exc_info[2])
            record.exc_text = None
        return True


class RequestLog:
    """One line per request: method, path, status and time taken, e.g.

    GET /patients/a1b2c3d4-0000-0000-0000-000000000001 200 12ms

    Only the path is logged: never the query string, headers or body, so no names or other
    personal details reach the logs, only IDs.

    An unexpected error is logged here too (through HideDatabaseValues) and answered with the
    contract's 500. Otherwise the server would print the raw error again, values included.
    """

    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        start = time.perf_counter()
        status = 500
        answered = False

        async def send_and_note_status(message: Message) -> None:
            nonlocal status, answered
            if message["type"] == "http.response.start":
                status = message["status"]
                answered = True
            await send(message)

        try:
            await self.app(scope, receive, send_and_note_status)
        except Exception:
            status = 500
            errors_logger.exception("Unexpected error")
            if answered:
                raise  # too late to send the contract's 500
            response = error_response(500, "internal_error", "Something went wrong")
            await response(scope, receive, send)
        finally:
            took = (time.perf_counter() - start) * 1000
            logger.info("%s %s %s %.0fms", scope["method"], scope["path"], status, took)


class BodySizeLimit:
    """Refuses request bodies over MAX_BODY_BYTES with 413 payload_too_large.

    With a Content-Length header the size is known at once. Without one (a chunked upload), the
    body is read up to the limit first and then handed on, so an endpoint never sees more.
    """

    def __init__(self, app: ASGIApp, max_bytes: int = MAX_BODY_BYTES) -> None:
        self.app = app
        self.max_bytes = max_bytes

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        headers = dict(scope["headers"])
        length = headers.get(b"content-length")
        if length is not None:
            if length.isdigit() and int(length) > self.max_bytes:
                await self._too_large(scope, receive, send)
                return
            await self.app(scope, receive, send)
            return
        if b"chunked" not in headers.get(b"transfer-encoding", b"").lower():
            await self.app(scope, receive, send)  # no body
            return

        chunks: list[bytes] = []
        size = 0
        while True:
            message = await receive()
            if message["type"] != "http.request":
                return  # the client went away
            chunk = message.get("body", b"")
            size += len(chunk)
            if size > self.max_bytes:
                await self._too_large(scope, receive, send)
                return
            chunks.append(chunk)
            if not message.get("more_body", False):
                break

        body: Message | None = {"type": "http.request", "body": b"".join(chunks)}

        async def replay_body() -> Message:
            nonlocal body
            if body is not None:
                message, body = body, None
                return message
            return await receive()

        await self.app(scope, replay_body, send)

    async def _too_large(self, scope: Scope, receive: Receive, send: Send) -> None:
        megabytes = self.max_bytes // (1024 * 1024)
        response = error_response(
            413, "payload_too_large", f"Request body is larger than {megabytes} MB"
        )
        await response(scope, receive, send)
