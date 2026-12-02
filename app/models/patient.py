"""The patients table: one row per person whose memories are shown in sessions."""

import uuid
from datetime import date
from typing import TYPE_CHECKING

from sqlalchemy import String, false
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base

if TYPE_CHECKING:
    from app.models.memory import Memory


class Patient(Base):
    __tablename__ = "patients"

    patient_id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    name: Mapped[str] = mapped_column(String(100))
    birth_date: Mapped[date]
    consent_given_by: Mapped[str] = mapped_column(String(100))
    camera_consent: Mapped[bool]
    hide_trend_from_relatives: Mapped[bool] = mapped_column(default=False, server_default=false())

    # Sprint 2 adds caregiver_id here, once the users table exists.

    # One patient has many memories (photos).
    memories: Mapped[list["Memory"]] = relationship(back_populates="patient")
