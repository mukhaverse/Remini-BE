"""SQLAlchemy engine and sessions. Routes get a session through `Depends(get_db)`."""

from collections.abc import Iterator

from sqlalchemy import Engine, MetaData, create_engine
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

from app.config import get_settings

# Fixed names for keys and indexes, so migrations get the same names on every laptop
# and can change or drop them later.
NAMING_CONVENTION = {
    "ix": "ix_%(column_0_label)s",
    "uq": "uq_%(table_name)s_%(column_0_name)s",
    "ck": "ck_%(table_name)s_%(constraint_name)s",
    "fk": "fk_%(table_name)s_%(column_0_name)s_%(referred_table_name)s",
    "pk": "pk_%(table_name)s",
}


class Base(DeclarativeBase):
    """Parent class for every table in app/models/."""

    metadata = MetaData(naming_convention=NAMING_CONVENTION)


# If the database doesn't answer (stopped, or Docker still holding its port), give up after
# this many seconds per address and send the app a 500. psycopg's default is 130 seconds per
# address, and "localhost" is often two (IPv6 and IPv4): over 4 minutes (BE-07).
CONNECT_TIMEOUT_SECONDS = 5


def make_engine(database_url: str) -> Engine:
    """The engine connects lazily: nothing touches the database until the first query.

    hide_parameters: a database error never shows the values sent with the query (a name, a
    description ...), so they can't reach the logs (BE-07).
    """
    return create_engine(
        database_url,
        pool_pre_ping=True,
        hide_parameters=True,
        connect_args={"connect_timeout": CONNECT_TIMEOUT_SECONDS},
    )


engine = make_engine(get_settings().database_url)

SessionLocal = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)


def get_db() -> Iterator[Session]:
    """One session per request, always closed at the end, even after an error."""
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
