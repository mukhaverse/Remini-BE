"""Endpoints for a patient's sessions (BE-05). See docs/API_CONTRACT.md."""

import math
import uuid
from collections import Counter

from fastapi import APIRouter, Depends, Query
from sqlalchemy import func, select
from sqlalchemy.orm import Session as DbSession

from app.config import get_settings
from app.database import get_db
from app.errors import ApiError
from app.models import Memory, Patient, Reaction, Session, SessionMemory
from app.schemas.sessions import (
    ReactionOut,
    SessionCard,
    SessionDetail,
    SessionListOut,
    SessionMemoryOut,
)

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


@router.get("/sessions/{session_id}", response_model=SessionDetail)
def get_session_detail(
    session_id: uuid.UUID,
    db: DbSession = Depends(get_db),
) -> SessionDetail:
    """One session in full, with every photo shown and its reaction (or null)."""
    session = db.get(Session, session_id)
    if session is None:
        raise ApiError(404, "session_not_found", "Session not found")

    # One row per photo shown, in order. At most one reaction per photo.
    stmt = (
        select(
            SessionMemory.memory_id,
            SessionMemory.display_order,
            SessionMemory.shown_at,
            Memory.description,
            Memory.image_url,
            Reaction.emotion_type,
            Reaction.confidence_score,
            Reaction.model_version,
            Reaction.recorded_at,
        )
        .join(Memory, Memory.memory_id == SessionMemory.memory_id)
        .outerjoin(Reaction, Reaction.session_memory_id == SessionMemory.session_memory_id)
        .where(SessionMemory.session_id == session_id)
        .order_by(SessionMemory.display_order)
    )
    rows = db.execute(stmt).all()

    media_base_url = get_settings().media_base_url.rstrip("/")
    memories = []
    for row in rows:
        reaction = None
        if row.emotion_type is not None:
            reaction = ReactionOut(
                emotion_type=row.emotion_type,
                confidence_score=row.confidence_score,
                model_version=row.model_version,
                recorded_at=row.recorded_at,
            )
        memories.append(
            SessionMemoryOut(
                memory_id=row.memory_id,
                description=row.description,
                image_url=f"{media_base_url}/{row.image_url}",
                display_order=row.display_order,
                shown_at=row.shown_at,
                reaction=reaction,
            )
        )

    counts = Counter(row.emotion_type for row in rows if row.emotion_type is not None)
    positive = counts["positive"]
    neutral = counts["neutral"]
    negative = counts["negative"]

    # unknown is left out: no face was found, so it says nothing about the reaction.
    rated = positive + neutral + negative
    percent_positive = math.floor(positive / rated * 100 + 0.5) if rated > 0 else 0

    return SessionDetail(
        session_id=session.session_id,
        patient_id=session.patient_id,
        start_time=session.start_time,
        end_time=session.end_time,
        actual_duration=session.actual_duration,
        status=session.status,
        photos_shown=len(rows),
        positive_count=positive,
        neutral_count=neutral,
        negative_count=negative,
        unknown_count=counts["unknown"],
        percent_positive=percent_positive,
        memories=memories,
    )
