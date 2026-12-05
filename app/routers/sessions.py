"""Endpoints for a patient's sessions (BE-05). See docs/API_CONTRACT.md."""

import uuid

from fastapi import APIRouter, Depends, Query
from sqlalchemy import func, select
from sqlalchemy.orm import Session as DbSession

from app.database import get_db
from app.errors import ApiError
from app.models import Patient, Reaction, Session, SessionMemory
from app.schemas.sessions import SessionCard, SessionListOut

router = APIRouter(tags=["sessions"])


@router.get("/patients/{patient_id}/sessions", response_model=SessionListOut)
def list_patient_sessions(
    patient_id: uuid.UUID,
    limit: int = Query(default=20, ge=1, le=100),
    db: DbSession = Depends(get_db),
) -> SessionListOut:
    """The patient's finished sessions, newest first, for the dashboard cards."""
    if db.get(Patient, patient_id) is None:
        raise ApiError(404, "patient_not_found", "Patient not found")

    # One row per session. A photo with no reaction counts in photos_shown only.
    stmt = (
        select(
            Session.session_id,
            Session.start_time,
            Session.actual_duration,
            Session.status,
            func.count(SessionMemory.session_memory_id).label("photos_shown"),
            func.count().filter(Reaction.emotion_type == "positive").label("positive_count"),
            func.count().filter(Reaction.emotion_type == "neutral").label("neutral_count"),
            func.count().filter(Reaction.emotion_type == "negative").label("negative_count"),
            func.count().filter(Reaction.emotion_type == "unknown").label("unknown_count"),
        )
        .outerjoin(SessionMemory, SessionMemory.session_id == Session.session_id)
        .outerjoin(Reaction, Reaction.session_memory_id == SessionMemory.session_memory_id)
        .where(
            Session.patient_id == patient_id,
            Session.status.in_(["completed", "ended_early"]),
        )
        .group_by(Session.session_id)
        .order_by(Session.start_time.desc())
        .limit(limit)
    )
    rows = db.execute(stmt).all()
    return SessionListOut(
        patient_id=patient_id,
        sessions=[SessionCard.model_validate(row._mapping) for row in rows],
    )
