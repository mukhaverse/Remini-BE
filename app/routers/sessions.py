"""Endpoints for a patient's sessions (BE-05)."""

import math
import uuid

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import func, select
from sqlalchemy.orm import Session as DbSession

from app.config import get_settings
from app.database import get_db
from app.models import Memory, Patient, Reaction, Session, SessionMemory
from app.schemas.session import MemoryInSession, SessionCard, SessionSummary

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

    ########


@router.get("/sessions/{session_id}", response_model=SessionSummary)
def get_session_summary(
    session_id: uuid.UUID,
    db: DbSession = Depends(get_db),
) -> SessionSummary:
    """One session in full, with every photo shown and the reactions to it."""
    session = db.get(Session, session_id)
    if session is None:
        raise HTTPException(status_code=404, detail="session_not_found")

    # One row per photo shown, in the order it was shown, with its reaction counts.
    stmt = (
        select(
            SessionMemory.memory_id,
            SessionMemory.display_order,
            SessionMemory.shown_at,
            Memory.description,
            Memory.image_url,
            func.count().filter(Reaction.emotion_type == "positive").label("positive_count"),
            func.count().filter(Reaction.emotion_type == "neutral").label("neutral_count"),
            func.count().filter(Reaction.emotion_type == "negative").label("negative_count"),
            func.count().filter(Reaction.emotion_type == "unknown").label("unknown_count"),
        )
        .join(Memory, Memory.memory_id == SessionMemory.memory_id)
        .outerjoin(Reaction, Reaction.session_memory_id == SessionMemory.session_memory_id)
        .where(SessionMemory.session_id == session_id)
        .group_by(SessionMemory.session_memory_id, Memory.memory_id)
        .order_by(SessionMemory.display_order)
    )
    rows = db.execute(stmt).all()

    media_base_url = get_settings().media_base_url.rstrip("/")
    memories = [
        MemoryInSession(**{**row._mapping, "image_url": f"{media_base_url}/{row.image_url}"})
        for row in rows
    ]

    # Session totals: add up the counts of every photo.
    positive = sum(m.positive_count for m in memories)
    neutral = sum(m.neutral_count for m in memories)
    negative = sum(m.negative_count for m in memories)
    unknown = sum(m.unknown_count for m in memories)

    # unknown is left out: no face was found, so it says nothing about the reaction.
    rated = positive + neutral + negative
    percent_positive = math.floor(positive / rated * 100 + 0.5) if rated > 0 else 0

    return SessionSummary(
        session_id=session.session_id,
        patient_id=session.patient_id,
        start_time=session.start_time,
        end_time=session.end_time,
        planned_duration=session.planned_duration,
        actual_duration=session.actual_duration,
        status=session.status,
        photos_shown=len(memories),
        positive_count=positive,
        neutral_count=neutral,
        negative_count=negative,
        unknown_count=unknown,
        percent_positive=percent_positive,
        memories=memories,
    )
