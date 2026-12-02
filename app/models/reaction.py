"""The reactions table: the result read from the patient's face for one photo shown."""

import uuid
from datetime import datetime
from typing import TYPE_CHECKING

from sqlalchemy import CheckConstraint, DateTime, ForeignKey, String
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base

if TYPE_CHECKING:
    from app.models.session_memory import SessionMemory


class Reaction(Base):
    __tablename__ = "reactions"
    __table_args__ = (
        CheckConstraint(
            "emotion_type IN ('positive', 'neutral', 'negative', 'unknown')", name="emotion_type"
        ),
        CheckConstraint(
            "confidence_score IS NULL OR confidence_score BETWEEN 0 AND 1",
            name="confidence_score_range",
        ),
    )

    reaction_id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    # Linked to the photo shown, not directly to the session.
    # unique: team decision, one result per photo shown.
    session_memory_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("session_memories.session_memory_id", ondelete="CASCADE"),
        unique=True,
        index=True,
    )
    emotion_type: Mapped[str] = mapped_column(String(20))
    confidence_score: Mapped[
        float | None
    ]  # 0 to 1; NULL in Sprint 1 (smile rule sends a label only)
    model_version: Mapped[str] = mapped_column(String(20))  # e.g. "smile-v1"
    recorded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))

    session_memory: Mapped["SessionMemory"] = relationship(back_populates="reaction")
