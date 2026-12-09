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


def test_the_tests_use_a_test_database_never_the_real_one() -> None:
    """TEST-01: tests/conftest.py points the app at the test database before it starts."""
    assert str(engine.url.database).endswith("_test")


def test_the_test_database_is_named_after_the_real_one() -> None:
    from tests.conftest import testing_url

    assert testing_url("postgresql+psycopg://u:p@localhost:5433/remini").database == "remini_test"
    assert testing_url("postgresql+psycopg://u:p@db:5432/remini_test").database == "remini_test"
    assert testing_url("postgresql+psycopg://u:p@db:5432/remini").port == 5432
