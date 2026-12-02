"""The session_memories table: which photos were shown in a session, and in what order."""

import uuid
from datetime import datetime
from typing import TYPE_CHECKING

from sqlalchemy import DateTime, ForeignKey, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base

if TYPE_CHECKING:
    from app.models.memory import Memory
    from app.models.reaction import Reaction
    from app.models.session import Session


class SessionMemory(Base):
    __tablename__ = "session_memories"
    __table_args__ = (
        # Two photos can't share a place in the same session (1, 2, 3 ...).
        UniqueConstraint(
            "session_id", "display_order", name="uq_session_memories_session_id_display_order"
        ),
        # Team decision: one result per photo shown, so a photo is shown once per session.
        UniqueConstraint(
            "session_id", "memory_id", name="uq_session_memories_session_id_memory_id"
        ),
    )

    session_memory_id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    session_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("sessions.session_id", ondelete="CASCADE"), index=True
    )
    memory_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("memories.memory_id"))
    display_order: Mapped[int]  # 1, 2, 3 ...
    shown_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))

    session: Mapped["Session"] = relationship(back_populates="session_memories")
    memory: Mapped["Memory"] = relationship()
    # Team decision: at most one reaction (result) per photo shown.
    reaction: Mapped["Reaction | None"] = relationship(
        back_populates="session_memory", cascade="all, delete-orphan", passive_deletes=True
    )
