"""Shapes for /sessions endpoints. See docs/API_CONTRACT.md.

Names match the database (README, "Data names (Sprint 1)"). Team decision: one reaction per
photo shown, so each shown photo carries its own reaction (or null).
"""

import uuid

from pydantic import BaseModel, Field, ValidationInfo, field_validator

from app.schemas.common import (
    EmotionType,
    FinishedSessionStatus,
    RequestModel,
    SessionStatus,
    UtcDatetime,
)

# ---------- POST /sessions (request) ----------


class ReactionIn(RequestModel):
    emotion_type: EmotionType
    confidence_score: float | None = Field(default=None, ge=0, le=1)  # null in Sprint 1
    model_version: str = Field(min_length=1, max_length=20)  # e.g. "smile-v1"
    recorded_at: UtcDatetime


class SessionMemoryIn(RequestModel):
    memory_id: uuid.UUID
    display_order: int = Field(ge=1)  # 1, 2, 3 ... in the order shown
    shown_at: UtcDatetime
    reaction: ReactionIn | None = None  # null when no face was detected for this photo


class SessionCreate(RequestModel):
    """The finished session the app sends once, at the end."""

    session_id: uuid.UUID  # created by the app, so a resend can't save it twice
    patient_id: uuid.UUID
    start_time: UtcDatetime
    end_time: UtcDatetime
    planned_duration: int | None = Field(default=None, ge=0)  # seconds; null in Sprint 1
    actual_duration: int = Field(ge=0)  # seconds, pauses not counted
    status: FinishedSessionStatus
    session_memories: list[SessionMemoryIn]

    @field_validator("end_time")
    @classmethod
    def end_after_start(cls, end_time, info: ValidationInfo):
        start_time = info.data.get("start_time")
        if start_time is not None and end_time <= start_time:
            raise ValueError("end_time must be after start_time")
        return end_time

    @field_validator("session_memories")
    @classmethod
    def no_repeats(cls, session_memories: list[SessionMemoryIn]):
        memory_ids = [item.memory_id for item in session_memories]
        if len(memory_ids) != len(set(memory_ids)):
            raise ValueError("a photo can be shown only once per session")
        orders = [item.display_order for item in session_memories]
        if len(orders) != len(set(orders)):
            raise ValueError("two photos can't share the same display_order")
        return session_memories


class SessionCreated(BaseModel):
    """201 when saved, 200 when this session_id was already saved."""

    session_id: uuid.UUID


# ---------- responses ----------


class ReactionOut(BaseModel):
    emotion_type: EmotionType
    confidence_score: float | None
    model_version: str
    recorded_at: UtcDatetime


class ReactionCounts(BaseModel):
    photos_shown: int
    positive_count: int
    neutral_count: int
    negative_count: int
    unknown_count: int


class SessionCard(ReactionCounts):
    """One dashboard card in GET /patients/{patient_id}/sessions."""

    session_id: uuid.UUID
    start_time: UtcDatetime
    actual_duration: int | None
    status: SessionStatus


class SessionListOut(BaseModel):
    patient_id: uuid.UUID
    sessions: list[SessionCard]  # newest first


class SessionMemoryOut(BaseModel):
    memory_id: uuid.UUID
    description: str | None
    image_url: str
    display_order: int
    shown_at: UtcDatetime
    reaction: ReactionOut | None


class SessionDetail(ReactionCounts):
    """GET /sessions/{session_id}: the summary page and session details."""

    session_id: uuid.UUID
    patient_id: uuid.UUID
    start_time: UtcDatetime
    end_time: UtcDatetime | None
    actual_duration: int | None
    status: SessionStatus
    # positive / (positive + neutral + negative) x 100, rounded; unknown not counted; 0 if none
    percent_positive: int = Field(ge=0, le=100)
    memories: list[SessionMemoryOut]  # in display_order
