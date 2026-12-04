"""Endpoints for a patient's sessions (BE-05)."""

import uuid

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import func, select
from sqlalchemy.orm import Session as DbSession

from app.database import get_db
from app.models import Patient, Reaction, Session, SessionMemory
from app.schemas.session import SessionCard

router = APIRouter(tags=["sessions"])


@router.get("/patients/{patient_id}/sessions", response_model=list[SessionCard])
def list_patient_sessions(
    patient_id: uuid.UUID,
    limit: int = Query(default=20, ge=1, le=100),
    db: DbSession = Depends(get_db),
) -> list[SessionCard]:
    """The patient's finished sessions, newest first, for the dashboard cards."""
    patient = db.get(Patient, patient_id)
    if patient is None:
        raise HTTPException(status_code=404, detail="patient_not_found")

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
    return [SessionCard(**row._mapping) for row in rows]
