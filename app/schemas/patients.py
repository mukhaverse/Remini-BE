"""Shapes for /patients endpoints. See docs/API_CONTRACT.md."""

import uuid
from datetime import date

from pydantic import BaseModel


class PatientOut(BaseModel):
    """GET /patients/{patient_id}: the dashboard header."""

    patient_id: uuid.UUID
    name: str
    birth_date: date  # YYYY-MM-DD; the app works out the age from it


class SessionPhoto(BaseModel):
    memory_id: uuid.UUID
    description: str | None
    image_url: str  # full URL: MEDIA_BASE_URL + the file name
    manual_order: int | None  # set by the caregiver; null comes last


class SessionPhotosOut(BaseModel):
    """GET /patients/{patient_id}/session-photos: the photos to show, in order."""

    patient_id: uuid.UUID
    memories: list[SessionPhoto]
