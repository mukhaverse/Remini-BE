"""Checks the database setup without needing a running PostgreSQL."""

import pytest
from sqlalchemy.orm import Session

from app.database import Base, engine, get_db


def test_engine_uses_postgresql_with_psycopg() -> None:
    assert engine.url.get_backend_name() == "postgresql"
    assert engine.url.get_driver_name() == "psycopg"


def test_get_db_gives_a_session_and_closes_it() -> None:
    sessions = get_db()
    db = next(sessions)

    assert isinstance(db, Session)

    with pytest.raises(StopIteration):
        next(sessions)


def test_tables_get_fixed_key_names() -> None:
    assert Base.metadata.naming_convention["pk"] == "pk_%(table_name)s"
