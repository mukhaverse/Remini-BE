"""The memories table: the photos shown to a patient during sessions."""

import uuid
from datetime import datetime
from typing import TYPE_CHECKING

from sqlalchemy import CheckConstraint, DateTime, ForeignKey, String, Text, false, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base

if TYPE_CHECKING:
    from app.models.patient import Patient


class Memory(Base):
    __tablename__ = "memories"
    __table_args__ = (
        # Allowed values, as listed in "Data names (Sprint 1)" in the README.
        CheckConstraint("status IN ('pending', 'approved', 'rejected')", name="status"),
    )

    memory_id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    patient_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("patients.patient_id"), index=True)
    # Sprint 2 adds uploaded_by here, once the users table exists.
    image_url: Mapped[str] = mapped_column(Text)  # Sprint 1: path of the file in media/
    description: Mapped[str | None] = mapped_column(Text)
    status: Mapped[str] = mapped_column(String(20))
    current_score: Mapped[float] = mapped_column(default=0, server_default="0")
    manual_order: Mapped[int | None]
    times_shown: Mapped[int] = mapped_column(default=0, server_default="0")
    is_flagged: Mapped[bool] = mapped_column(default=False, server_default=false())
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    reviewed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    deleted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))  # soft delete

    # Each memory belongs to one patient.
    patient: Mapped["Patient"] = relationship(back_populates="memories")
