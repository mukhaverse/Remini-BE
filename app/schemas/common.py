"""Shapes and value lists shared by every area. See docs/API_CONTRACT.md."""

from datetime import UTC, datetime
from typing import Annotated, Literal

from pydantic import AfterValidator, AwareDatetime, BaseModel, ConfigDict

# Value lists, the same as the database CHECK rules (README, "Data names (Sprint 1)").
EmotionType = Literal["positive", "neutral", "negative", "unknown"]
SessionStatus = Literal["in_progress", "completed", "ended_early"]
# The app sends a session only when it has ended.
FinishedSessionStatus = Literal["completed", "ended_early"]


def _to_utc(value: datetime) -> datetime:
    return value.astimezone(UTC)


# A date and time that must include a time zone (e.g. "Z" or "+03:00"); stored and sent in UTC.
UtcDatetime = Annotated[AwareDatetime, AfterValidator(_to_utc)]


class RequestModel(BaseModel):
    """Base for request bodies: unknown fields are refused, so no image or file can slip in."""

    model_config = ConfigDict(extra="forbid")


class ErrorBody(BaseModel):
    code: str  # a fixed lowercase code, e.g. "patient_not_found"; the app shows its own text
    message: str  # English, for developers only
    fields: list[str] | None = None  # for validation_error: which fields are wrong


class ErrorResponse(BaseModel):
    error: ErrorBody
