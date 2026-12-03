"""SQLAlchemy tables, one file per table (added in the DB cards).

Import every table class here, so Alembic sees it when generating migrations:

    from app.models.patient import Patient
"""

from app.database import Base

__all__ = ["Base"]
