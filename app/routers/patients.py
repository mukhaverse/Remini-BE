"""Endpoints for a patient: the dashboard header and the photos to show (BE-03)."""

import uuid
from urllib.parse import quote

from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.orm import Session as DbSession

from app.config import get_settings
from app.database import get_db
from app.errors import ApiError
from app.models import Memory, Patient
from app.schemas.patients import PatientOut, SessionPhoto, SessionPhotosOut

router = APIRouter(tags=["patients"])


def get_patient_or_404(db: DbSession, patient_id: uuid.UUID) -> Patient:
    patient = db.get(Patient, patient_id)
    if patient is None:
        raise ApiError(404, "patient_not_found", "Patient not found")
    return patient


@router.get("/patients/{patient_id}", response_model=PatientOut)
def get_patient(patient_id: uuid.UUID, db: DbSession = Depends(get_db)) -> PatientOut:
    """The patient's name and birth date, for the dashboard header."""
    patient = get_patient_or_404(db, patient_id)
    return PatientOut(
        patient_id=patient.patient_id,
        name=patient.name,
        birth_date=patient.birth_date,
    )


@router.get("/patients/{patient_id}/session-photos", response_model=SessionPhotosOut)
def get_session_photos(patient_id: uuid.UUID, db: DbSession = Depends(get_db)) -> SessionPhotosOut:
    """The approved photos to show in a session, in the caregiver's order."""
    get_patient_or_404(db, patient_id)

    stmt = (
        select(Memory)
        .where(
            Memory.patient_id == patient_id,
            Memory.status == "approved",
            Memory.deleted_at.is_(None),
        )
        .order_by(Memory.manual_order.asc().nulls_last(), Memory.created_at, Memory.memory_id)
    )
    memories = db.scalars(stmt).all()

    media_base_url = get_settings().media_base_url.rstrip("/")
    return SessionPhotosOut(
        patient_id=patient_id,
        memories=[
            SessionPhoto(
                memory_id=m.memory_id,
                description=m.description,
                image_url=f"{media_base_url}/{quote(m.image_url)}",
                manual_order=m.manual_order,
            )
            for m in memories
        ],
    )
