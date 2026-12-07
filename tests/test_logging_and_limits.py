"""BE-07: one error shape everywhere, a log line per request, the 1 MB limit, no personal data.

Only the last test needs PostgreSQL; it's skipped when the database isn't running.
"""

import logging
import re
import socket
import time
import uuid
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

import pytest
from fastapi import FastAPI, Request
from fastapi.testclient import TestClient
from sqlalchemy import Engine, text
from sqlalchemy.exc import DBAPIError, OperationalError
from sqlalchemy.orm import Session as DbSession

from app import database
from app.database import engine, get_db
from app.errors import add_error_handlers
from app.main import app
from app.middleware import MAX_BODY_BYTES, BodySizeLimit

ROOT = Path(__file__).resolve().parents[1]
LOG_LINE = re.compile(r"(GET|POST|PUT|PATCH|DELETE) /\S* \d{3} \d+ms")
NAME = "فاطمة أحمد"


@pytest.fixture
def client() -> TestClient:
    return TestClient(app, raise_server_exceptions=False)


def request_log(caplog: pytest.LogCaptureFixture) -> list[str]:
    return [record.getMessage() for record in caplog.records if record.name == "app.requests"]


def echo_app() -> FastAPI:
    """A tiny app with only the size limit, to check what reaches an endpoint."""
    small = FastAPI()
    add_error_handlers(small)
    small.add_middleware(BodySizeLimit)

    @small.post("/echo")
    async def echo(request: Request) -> dict[str, int]:
        return {"size": len(await request.body())}

    return small


# ---------- every error has the contract's shape ----------


def test_an_unknown_path_is_404_not_found(client: TestClient) -> None:
    response = client.get("/no-such-page")

    assert response.status_code == 404
    assert response.json() == {"error": {"code": "not_found", "message": "Not Found"}}


def test_a_wrong_method_is_405_method_not_allowed(client: TestClient) -> None:
    response = client.delete("/health")

    assert response.status_code == 405
    assert response.json()["error"]["code"] == "method_not_allowed"


def test_every_error_code_the_server_sends_is_in_the_contract() -> None:
    """The app shows its own Arabic or English text per code, so it must know every code."""
    source = "\n".join(path.read_text(encoding="utf-8") for path in (ROOT / "app").rglob("*.py"))
    sent = set(re.findall(r'ApiError\(\s*\d{3},\s*"([a-z_]+)"', source))
    sent |= set(re.findall(r'error_response\(\s*(?:\d{3}|422),\s*"([a-z_]+)"', source))
    errors_py = (ROOT / "app" / "errors.py").read_text(encoding="utf-8")
    codes_dict = re.search(r"codes = \{([^}]*)\}", errors_py).group(1)
    sent |= set(re.findall(r'"([a-z_]+)"', codes_dict))
    sent |= set(re.findall(r'codes\.get\([^,]+,\s*"([a-z_]+)"\)', errors_py))

    contract = (ROOT / "docs" / "API_CONTRACT.md").read_text(encoding="utf-8")
    listed = set(re.findall(r"^\| `([a-z_]+)` \| (?:\d{3}|other) \|", contract, re.MULTILINE))

    assert {"not_found", "validation_error", "internal_error", "payload_too_large"} <= sent
    assert sent <= listed, f"missing from docs/API_CONTRACT.md: {sorted(sent - listed)}"
    assert all(code == code.lower() for code in sent)


# ---------- a database error is a plain 500 ----------


@contextmanager
def app_using(other: Engine) -> Iterator[None]:
    """Run the app's endpoints against another database for one test."""

    def other_db() -> Iterator[DbSession]:
        session = DbSession(bind=other)
        try:
            yield session
        finally:
            session.close()

    app.dependency_overrides[get_db] = other_db
    try:
        yield
    finally:
        app.dependency_overrides.pop(get_db, None)
        other.dispose()


def test_a_database_error_is_500_without_sql_or_stack_trace(
    client: TestClient, caplog: pytest.LogCaptureFixture, monkeypatch: pytest.MonkeyPatch
) -> None:
    # The app's own time limit, shortened: on Windows a closed port isn't refused at once, and
    # without a limit this test waited psycopg's default 130 seconds (found in TEST-01).
    monkeypatch.setattr(database, "CONNECT_TIMEOUT_SECONDS", 2)
    with app_using(database.make_engine("postgresql+psycopg://nobody:wrong@127.0.0.1:1/none")):
        response = client.get(f"/patients/{uuid.uuid4()}")

    assert response.status_code == 500
    assert response.json() == {
        "error": {"code": "internal_error", "message": "Something went wrong"}
    }
    for leak in ("SELECT", "psycopg", "Traceback", "127.0.0.1"):
        assert leak not in response.text
    # The details are in the server's log instead, for us to read during a demo.
    assert any(record.name == "app.errors" and record.exc_info for record in caplog.records)


def test_a_database_that_never_answers_is_a_500_within_seconds(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Like Docker still holding the port of a stopped database: the connection opens, but
    nothing answers. Without a time limit, psycopg waits 130 seconds per address."""
    monkeypatch.setattr(database, "CONNECT_TIMEOUT_SECONDS", 2)  # psycopg's shortest
    silent = socket.socket()
    silent.bind(("127.0.0.1", 0))
    silent.listen()
    url = f"postgresql+psycopg://nobody:wrong@127.0.0.1:{silent.getsockname()[1]}/none"

    start = time.perf_counter()
    try:
        with app_using(database.make_engine(url)):
            response = client.get(f"/patients/{uuid.uuid4()}")
    finally:
        silent.close()

    assert response.status_code == 500
    assert response.json()["error"]["code"] == "internal_error"
    assert time.perf_counter() - start < 10


def test_database_errors_hide_the_values_sent() -> None:
    assert engine.hide_parameters is True


def test_a_logged_database_error_keeps_the_sql_but_not_the_values(
    caplog: pytest.LogCaptureFixture,
) -> None:
    """PostgreSQL's message can repeat a value, e.g. a name in 'Key (name)=(...) already exists'."""
    error = DBAPIError(
        "INSERT INTO patients (name) VALUES (%(name)s)",
        {"name": NAME},
        Exception(f"duplicate key value: Key (name)=({NAME}) already exists"),
    )

    logging.getLogger("app.errors").exception("Unexpected error", exc_info=error)

    assert NAME not in caplog.text
    assert "INSERT INTO patients (name) VALUES (%(name)s)" in caplog.text  # still debuggable
    assert "DatabaseError: Exception (details hidden)" in caplog.text


# ---------- one log line per request, with IDs only ----------


def test_every_request_is_logged_with_method_path_status_and_time(
    client: TestClient, caplog: pytest.LogCaptureFixture
) -> None:
    caplog.set_level(logging.INFO, logger="app.requests")

    client.get("/health")
    client.get("/no-such-page")

    lines = request_log(caplog)
    assert re.fullmatch(r"GET /health 200 \d+ms", lines[-2])
    assert re.fullmatch(r"GET /no-such-page 404 \d+ms", lines[-1])


def test_the_log_never_has_query_strings_or_bodies(
    client: TestClient, caplog: pytest.LogCaptureFixture
) -> None:
    """Paths hold only IDs; names could come in a query string or a body, which aren't logged."""
    caplog.set_level(logging.INFO, logger="app")
    patient_id = uuid.uuid4()

    client.get("/health", params={"name": NAME})
    client.post("/sessions", json={"patient_id": str(patient_id), "name": NAME})

    lines = request_log(caplog)
    assert all(LOG_LINE.fullmatch(line) for line in lines)
    assert "?" not in caplog.text
    assert NAME not in caplog.text


# ---------- the 1 MB limit ----------


def test_a_body_over_1_mb_is_413(client: TestClient) -> None:
    response = client.post(
        "/sessions",
        content=b"x" * (MAX_BODY_BYTES + 1),
        headers={"content-type": "application/json"},
    )

    assert response.status_code == 413
    assert response.json() == {
        "error": {"code": "payload_too_large", "message": "Request body is larger than 1 MB"}
    }


def test_a_chunked_body_over_1_mb_is_413(client: TestClient) -> None:
    """Without a Content-Length header the body is counted as it arrives."""
    half = b"x" * (MAX_BODY_BYTES // 2 + 1)

    response = client.post("/sessions", content=iter([half, half]))

    assert response.status_code == 413
    assert response.json()["error"]["code"] == "payload_too_large"


def test_a_refused_request_is_still_logged(
    client: TestClient, caplog: pytest.LogCaptureFixture
) -> None:
    caplog.set_level(logging.INFO, logger="app.requests")

    client.post("/sessions", content=b"x" * (MAX_BODY_BYTES + 1))

    assert re.fullmatch(r"POST /sessions 413 \d+ms", request_log(caplog)[-1])


def test_a_body_of_exactly_1_mb_still_reaches_the_endpoint() -> None:
    response = TestClient(echo_app()).post("/echo", content=b"x" * MAX_BODY_BYTES)

    assert response.status_code == 200
    assert response.json() == {"size": MAX_BODY_BYTES}


def test_a_small_chunked_body_reaches_the_endpoint_whole() -> None:
    response = TestClient(echo_app()).post("/echo", content=iter([b"abc", b"defg", b"hi"]))

    assert response.status_code == 200
    assert response.json() == {"size": 9}


# ---------- with the database ----------


def test_a_real_database_error_is_logged_without_the_values_sent(
    caplog: pytest.LogCaptureFixture,
) -> None:
    """A real failing query whose PostgreSQL message repeats the name: the log doesn't."""
    try:
        connection = engine.connect()
    except OperationalError:
        pytest.skip("PostgreSQL is not running (start it with: docker compose up -d)")
    try:
        with pytest.raises(DBAPIError) as caught:
            connection.execute(text("SELECT CAST(:name AS integer)"), {"name": NAME})
    finally:
        connection.close()
    assert NAME in str(caught.value.orig)  # PostgreSQL itself repeats it ...

    logging.getLogger("app.errors").exception("Unexpected error", exc_info=caught.value)

    assert NAME not in caplog.text  # ... but the log doesn't
    assert "InvalidTextRepresentation" in caplog.text
    assert "SELECT CAST(%(name)s AS integer)" in caplog.text
