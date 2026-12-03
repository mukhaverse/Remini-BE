"""The sessions table: one row per reminiscence session with a patient."""

import uuid
from datetime import datetime
from typing import TYPE_CHECKING

from sqlalchemy import CheckConstraint, DateTime, ForeignKey, String
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base

if TYPE_CHECKING:
    from app.models.session_memory import SessionMemory


class Session(Base):
    __tablename__ = "sessions"
    __table_args__ = (
        CheckConstraint("status IN ('in_progress', 'completed', 'ended_early')", name="status"),
        CheckConstraint("end_time > start_time", name="end_after_start"),
        CheckConstraint("planned_duration >= 0", name="planned_duration_not_negative"),
        CheckConstraint("actual_duration >= 0", name="actual_duration_not_negative"),
    )

    # Created by the app (no default), so sending the same session twice can't make two rows.
    session_id: Mapped[uuid.UUID] = mapped_column(primary_key=True)
    patient_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("patients.patient_id"), index=True)
    # Sprint 2 adds caregiver_id here, once the users table exists.
    start_time: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    end_time: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    planned_duration: Mapped[int | None]  # seconds; NULL in Sprint 1 (no timer limit)
    actual_duration: Mapped[int | None]  # seconds, pauses not counted
    status: Mapped[str] = mapped_column(String(20))

    # Photos shown in this session. Deleting a session deletes them too.
    session_memories: Mapped[list["SessionMemory"]] = relationship(
        back_populates="session",
        cascade="all, delete-orphan",
        passive_deletes=True,
        order_by="SessionMemory.display_order",
    )
