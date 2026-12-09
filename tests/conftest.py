"""Shared test setup (TEST-01): the tests use their own database, never the real one.

Before any test loads the app, DATABASE_URL is pointed at a test database on the same
PostgreSQL server: the real name plus "_test" (remini becomes remini_test). Once per run, that
database is created if it's missing, its tables are brought up to date (alembic upgrade head),
it is emptied, and the seed data is loaded: the test patient and her 12 photos.

During the run, every test that changes data does it inside a transaction that is rolled back
afterwards (the `db` fixture), so the tests are cleaned between each other.

Without PostgreSQL, the tests that need it are skipped at once: the server is tried only once
per run, because on Windows each failed try waits for the connection time limit.
"""

import os
import sys
import time
from collections.abc import Iterator
from functools import cache
from pathlib import Path

import pytest
from alembic.command import upgrade
from alembic.config import Config
from fastapi.testclient import TestClient
from sqlalchemy import URL, make_url, text
from sqlalchemy.exc import OperationalError, ProgrammingError
from sqlalchemy.orm import Session as DbSession

from app.config import Settings, get_settings

TEST_SUFFIX = "_test"
# Errors that mean the server is still starting (e.g. right after docker compose up -d): wait.
STARTING = ("starting up", "not yet accepting", "closed the connection unexpectedly")
ROOT = Path(__file__).resolve().parents[1]


def testing_url(database_url: str) -> URL:
    """The same server and user, with "_test" added to the database name."""
    url = make_url(database_url)
    name = url.database or "remini"
    if not name.endswith(TEST_SUFFIX):
        name += TEST_SUFFIX
    return url.set(database=name)


# Switch before the app makes its engine: it reads DATABASE_URL only once, when first imported.
if "app.database" in sys.modules:
    raise RuntimeError("app.database was imported before tests/conftest.py could switch databases")
os.environ["DATABASE_URL"] = testing_url(Settings().database_url).render_as_string(
    hide_password=False
)
get_settings.cache_clear()

from app.database import Base, SessionLocal, engine, get_db, make_engine  # noqa: E402
from app.main import app  # noqa: E402
from scripts.seed import seed_memories, seed_patient  # noqa: E402


def create_if_missing(url: URL) -> None:
    """Create the test database on the server, if it isn't there yet."""
    server = make_engine(url.set(database="postgres").render_as_string(hide_password=False))
    try:
        with server.connect().execution_options(isolation_level="AUTOCOMMIT") as connection:
            exists = connection.scalar(
                text("SELECT 1 FROM pg_database WHERE datname = :name"), {"name": url.database}
            )
            if not exists:
                name = connection.dialect.identifier_preparer.quote(url.database)
                create = f"CREATE DATABASE {name} ENCODING 'UTF8' TEMPLATE template0"
                connection.execute(text(create))
    finally:
        server.dispose()


def migrate() -> None:
    """alembic upgrade head, on the test database (env.py reads DATABASE_URL from settings).

    Built without alembic.ini on purpose: its logging section would switch off the app's loggers,
    which the logging tests read.
    """
    config = Config()
    config.set_main_option("script_location", str(ROOT / "alembic"))
    upgrade(config, "head")


def empty_and_seed() -> None:
    """Delete every row, then add the test patient and her 12 photos."""
    tables = ", ".join(f'"{table.name}"' for table in Base.metadata.sorted_tables)
    with SessionLocal() as db:
        db.execute(text(f"TRUNCATE {tables} CASCADE"))
        seed_patient(db)
        db.flush()  # the patient first, so the photos can point to her
        seed_memories(db)
        db.commit()


@cache
def database_ready() -> bool:
    """Make the test database ready, the first time a test needs it. False without PostgreSQL."""
    if not str(engine.url.database).endswith(TEST_SUFFIX):  # never the real database
        pytest.exit(f"Stopped: the tests would use {engine.url.database}, not a test database")
    for attempt in range(1, 11):
        try:
            create_if_missing(engine.url)
            break
        except OperationalError as error:
            if attempt == 10 or not any(words in str(error.orig) for words in STARTING):
                return False  # not running at all: no point in waiting
            time.sleep(1)
        except ProgrammingError as error:
            pytest.exit(f"Could not create the test database {engine.url.database}: {error.orig}")
    migrate()
    empty_and_seed()
    return True


@pytest.fixture(scope="session", autouse=True)
def test_database() -> None:
    """Make the test database ready before the first test (tried once per run)."""
    database_ready()


DATABASE_FIXTURES = {"db", "connection"}  # ours and the ones in the older test files


def pytest_runtest_setup(item: pytest.Item) -> None:
    """Before a test that uses the database: make it ready, or skip the test without waiting."""
    if DATABASE_FIXTURES & set(getattr(item, "fixturenames", ())) and not database_ready():
        pytest.skip("PostgreSQL is not running (start it with: docker compose up -d)")


@pytest.fixture
def client() -> TestClient:
    return TestClient(app)


@pytest.fixture
def db() -> Iterator[DbSession]:
    """A database session for one test; everything it changes is rolled back afterwards."""
    try:
        connection = engine.connect()
    except OperationalError:
        pytest.skip("PostgreSQL is not running (start it with: docker compose up -d)")
    transaction = connection.begin()
    session = DbSession(bind=connection, join_transaction_mode="create_savepoint")
    app.dependency_overrides[get_db] = lambda: session
    try:
        yield session
    finally:
        app.dependency_overrides.pop(get_db, None)
        session.close()
        transaction.rollback()
        connection.close()
