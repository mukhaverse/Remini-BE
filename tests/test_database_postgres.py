"""Checks against the real local PostgreSQL (docker compose up -d).

Skipped when the database isn't running, so pytest still passes without Docker
(and in CI, which has no PostgreSQL yet).
"""

from collections.abc import Iterator

import pytest
from sqlalchemy import Connection, text
from sqlalchemy.exc import OperationalError

from app.database import engine


@pytest.fixture
def connection() -> Iterator[Connection]:
    """Open a connection for one test, then undo everything it did."""
    try:
        conn = engine.connect()
    except OperationalError:
        pytest.skip("PostgreSQL is not running (start it with: docker compose up -d)")
    try:
        yield conn
    finally:
        conn.rollback()  # nothing from these tests is kept
        conn.close()


def test_database_uses_utf8(connection: Connection) -> None:
    encoding = connection.execute(text("SHOW server_encoding")).scalar_one()

    assert encoding == "UTF8"


@pytest.mark.parametrize("value", ["فاطمة أحمد", "يوم زواجنا، ١٩٧٢", "Trip to Taif — رحلة الطائف"])
def test_arabic_text_saves_and_reads_back(connection: Connection, value: str) -> None:
    # A temporary table disappears when the connection closes.
    connection.execute(text("CREATE TEMP TABLE utf8_check (value TEXT NOT NULL)"))
    connection.execute(text("INSERT INTO utf8_check (value) VALUES (:value)"), {"value": value})

    saved = connection.execute(text("SELECT value FROM utf8_check")).scalar_one()

    assert saved == value
