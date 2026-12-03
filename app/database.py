"""SQLAlchemy engine and sessions. Routes get a session through `Depends(get_db)`."""

from collections.abc import Iterator

from sqlalchemy import MetaData, create_engine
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


# The engine connects lazily: nothing touches the database until the first query.
engine = create_engine(get_settings().database_url, pool_pre_ping=True)

SessionLocal = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)


def get_db() -> Iterator[Session]:
    """One session per request, always closed at the end, even after an error."""
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
