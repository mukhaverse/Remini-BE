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
