"""Response shapes for the sessions endpoints (BE-05, BE-06)."""

import uuid
from datetime import datetime
from typing import Literal

from pydantic import BaseModel


class SessionCard(BaseModel):
    """One card on the dashboard: a finished session and its reaction counts."""

    session_id: uuid.UUID
    start_time: datetime
    actual_duration: int | None
    status: Literal["completed", "ended_early"]
    photos_shown: int
    positive_count: int
    neutral_count: int
    negative_count: int
    unknown_count: int


####### session endpoint #####


class MemoryInSession(BaseModel):
    """One photo shown in a session, with the reactions to it."""

    memory_id: uuid.UUID
    display_order: int
    shown_at: datetime
    description: str | None
    image_url: str
    positive_count: int
    neutral_count: int
    negative_count: int
    unknown_count: int


class SessionSummary(BaseModel):
    """One session in full: the summary page and the session details page."""

    session_id: uuid.UUID
    patient_id: uuid.UUID
    start_time: datetime
    end_time: datetime | None
    planned_duration: int | None
    actual_duration: int | None
    status: str
    photos_shown: int
    positive_count: int
    neutral_count: int
    negative_count: int
    unknown_count: int
    percent_positive: int
    memories: list[MemoryInSession]
