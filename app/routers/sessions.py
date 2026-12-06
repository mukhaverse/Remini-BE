"""Endpoints for a patient's sessions (BE-05). See docs/API_CONTRACT.md."""

import math
import uuid
from collections import Counter

from fastapi import APIRouter, Depends, Query
from fastapi.responses import JSONResponse
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session as DbSession

from app.config import get_settings
from app.database import get_db
from app.errors import ApiError
from app.models import Memory, Patient, Reaction, Session, SessionMemory
from app.schemas.common import ErrorResponse
from app.schemas.sessions import (
    ReactionOut,
    SessionCard,
    SessionCreate,
    SessionCreated,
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


# ---------- POST /sessions (BE-04) ----------


@router.post(
    "/sessions",
    response_model=SessionCreated,
    status_code=201,
    responses={
        200: {"model": SessionCreated, "description": "Already saved: nothing changed"},
        404: {"model": ErrorResponse, "description": "patient_not_found"},
        409: {"model": ErrorResponse, "description": "session_conflict"},
        422: {
            "model": ErrorResponse,
            "description": "validation_error, memory_not_found or memory_not_approved",
        },
    },
)
def save_session(
    body: SessionCreate, db: DbSession = Depends(get_db)
) -> SessionCreated | JSONResponse:
    """Save one finished session: the photos shown, in order, and the reaction to each.

    Everything is saved in one transaction, so either all of it is saved or nothing is.
    The app creates session_id, so sending the same session again saves nothing new (UC-13 A6).
    """
    saved = _find_saved_session(db, body.session_id)
    if saved is not None:
        return _already_saved(saved, body)

    if db.get(Patient, body.patient_id) is None:
        raise ApiError(404, "patient_not_found", "Patient not found")
    memories = _check_memories(db, body)

    session = Session(
        session_id=body.session_id,
        patient_id=body.patient_id,
        start_time=body.start_time,
        end_time=body.end_time,
        planned_duration=body.planned_duration,
        actual_duration=body.actual_duration,
        status=body.status,
    )
    for item in body.session_memories:
        shown = SessionMemory(
            memory_id=item.memory_id,
            display_order=item.display_order,
            shown_at=item.shown_at,
        )
        if item.reaction is not None:
            shown.reaction = Reaction(**item.reaction.model_dump())
        session.session_memories.append(shown)
    db.add(session)

    # One more showing for each photo, counted in the database itself (times_shown + 1), so two
    # sessions saved at the same moment can't lose a count. No scoring in Sprint 1.
    for memory in memories:
        memory.times_shown = Memory.times_shown + 1

    try:
        db.flush()  # sends the inserts now, so a duplicate session_id fails here
        db.commit()
    except IntegrityError:
        # The same session arrived twice at the same moment and the other request saved it.
        db.rollback()
        saved = _find_saved_session(db, body.session_id)
        if saved is None:
            raise
        return _already_saved(saved, body)
    except Exception:
        db.rollback()  # nothing is kept
        raise

    return SessionCreated(session_id=body.session_id)


def _find_saved_session(db: DbSession, session_id: uuid.UUID) -> Session | None:
    return db.get(Session, session_id)


def _already_saved(saved: Session, body: SessionCreate) -> JSONResponse:
    """A resend: the first save wins, so nothing is changed or counted again."""
    if saved.patient_id != body.patient_id:
        raise ApiError(409, "session_conflict", "This session_id is saved for another patient")
    content = SessionCreated(session_id=saved.session_id).model_dump(mode="json")
    return JSONResponse(status_code=200, content=content)


def _check_memories(db: DbSession, body: SessionCreate) -> list[Memory]:
    """Every photo shown must belong to this patient, not be deleted, and be approved."""
    memory_ids = [item.memory_id for item in body.session_memories]
    if not memory_ids:
        return []
    found = {
        memory.memory_id: memory
        for memory in db.scalars(
            select(Memory).where(
                Memory.memory_id.in_(memory_ids),
                Memory.patient_id == body.patient_id,
                Memory.deleted_at.is_(None),
            )
        )
    }
    for memory_id in memory_ids:
        if memory_id not in found:
            message = f"Memory {memory_id} not found for this patient"
            raise ApiError(422, "memory_not_found", message)
    for memory_id in memory_ids:
        if found[memory_id].status != "approved":
            raise ApiError(422, "memory_not_approved", f"Memory {memory_id} is not approved")
    return [found[memory_id] for memory_id in memory_ids]
