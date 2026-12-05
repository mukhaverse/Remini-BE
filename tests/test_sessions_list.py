"""GET /patients/{patient_id}/sessions (BE-05).

The first tests need no database. The rest run against the local PostgreSQL (docker compose up -d,
then alembic upgrade head) and are skipped when it isn't running. Each one runs inside a
transaction that is rolled back, so nothing is kept.
"""

import uuid
from collections.abc import Iterator
from datetime import UTC, date, datetime, timedelta

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.exc import OperationalError
from sqlalchemy.orm import Session as DbSession

from app.database import engine, get_db
from app.main import app
from app.models import Memory, Patient, Reaction, Session, SessionMemory
from app.schemas.sessions import SessionListOut

T0 = datetime(2026, 12, 10, 10, 0, tzinfo=UTC)


@pytest.fixture
def client() -> TestClient:
    return TestClient(app)


# ---------- without a database ----------


def test_patient_id_must_be_a_uuid(client: TestClient) -> None:
    response = client.get("/patients/not-a-uuid/sessions")

    assert response.status_code == 422
    assert response.json()["error"]["code"] == "validation_error"
    assert response.json()["error"]["fields"] == ["patient_id"]


@pytest.mark.parametrize("limit", [0, 101, "abc"])
def test_limit_must_be_between_1_and_100(client: TestClient, limit: object) -> None:
    response = client.get(f"/patients/{uuid.uuid4()}/sessions", params={"limit": limit})

    assert response.status_code == 422
    assert response.json()["error"] == {
        "code": "validation_error",
        "message": "Request is not valid",
        "fields": ["limit"],
    }


# ---------- with the database ----------


@pytest.fixture
def db() -> Iterator[DbSession]:
    """A database session whose changes are all rolled back after the test."""
    try:
        connection = engine.connect()
    except OperationalError:
        pytest.skip("PostgreSQL is not running (start it with: docker compose up -d)")
    transaction = connection.begin()
    session = DbSession(bind=connection, join_transaction_mode="create_savepoint")
    app.dependency_overrides[get_db] = lambda: session
    try:
        yield session
    finally:
        app.dependency_overrides.pop(get_db, None)
        session.close()
        transaction.rollback()
        connection.close()


def add_patient(db: DbSession, photos: int = 3) -> tuple[Patient, list[Memory]]:
    patient = Patient(
        name="فاطمة أحمد",
        birth_date=date(1948, 3, 15),
        consent_given_by="أحمد",
        camera_consent=True,
    )
    db.add(patient)
    db.flush()
    memories = [
        Memory(patient_id=patient.patient_id, image_url=f"{i}.jpg", status="approved")
        for i in range(photos)
    ]
    db.add_all(memories)
    db.flush()
    return patient, memories


def add_session(
    db: DbSession,
    patient: Patient,
    memories: list[Memory],
    emotions: list[str | None],
    start: datetime = T0,
    status: str = "completed",
) -> Session:
    """One session showing memories[i] with reaction emotions[i] (None: no face detected)."""
    session = Session(
        session_id=uuid.uuid4(),
        patient_id=patient.patient_id,
        start_time=start,
        end_time=None if status == "in_progress" else start + timedelta(minutes=10),
        actual_duration=None if status == "in_progress" else 600,
        status=status,
    )
    db.add(session)
    db.flush()
    for order, (memory, emotion) in enumerate(zip(memories, emotions, strict=False), start=1):
        shown = SessionMemory(
            session_id=session.session_id,
            memory_id=memory.memory_id,
            display_order=order,
            shown_at=start + timedelta(minutes=order),
        )
        db.add(shown)
        db.flush()
        if emotion is not None:
            db.add(
                Reaction(
                    session_memory_id=shown.session_memory_id,
                    emotion_type=emotion,
                    model_version="smile-v1",
                    recorded_at=shown.shown_at,
                )
            )
    db.flush()
    return session


def test_unknown_patient_is_404(client: TestClient, db: DbSession) -> None:
    response = client.get(f"/patients/{uuid.uuid4()}/sessions")

    assert response.status_code == 404
    assert response.json() == {
        "error": {"code": "patient_not_found", "message": "Patient not found"}
    }


def test_no_sessions_gives_an_empty_list(client: TestClient, db: DbSession) -> None:
    patient, _ = add_patient(db)

    response = client.get(f"/patients/{patient.patient_id}/sessions")

    assert response.status_code == 200
    assert response.json() == {"patient_id": str(patient.patient_id), "sessions": []}


def test_a_card_counts_each_reaction(client: TestClient, db: DbSession) -> None:
    patient, memories = add_patient(db, photos=4)
    session = add_session(db, patient, memories, ["positive", None, "unknown", "positive"])

    response = client.get(f"/patients/{patient.patient_id}/sessions")

    assert response.status_code == 200
    body = SessionListOut.model_validate(response.json())  # matches the contract
    assert response.json()["sessions"] == [
        {
            "session_id": str(session.session_id),
            "start_time": "2026-12-10T10:00:00Z",
            "actual_duration": 600,
            "status": "completed",
            "photos_shown": 4,  # the photo with no reaction still counts here
            "positive_count": 2,
            "neutral_count": 0,
            "negative_count": 0,
            "unknown_count": 1,
        }
    ]
    assert body.patient_id == patient.patient_id


def test_a_session_with_no_photos_has_zero_counts(client: TestClient, db: DbSession) -> None:
    patient, memories = add_patient(db)
    add_session(db, patient, memories, [], status="ended_early")

    card = client.get(f"/patients/{patient.patient_id}/sessions").json()["sessions"][0]

    assert card["status"] == "ended_early"
    assert card["photos_shown"] == card["positive_count"] == card["unknown_count"] == 0


def test_newest_first_and_only_finished_sessions(client: TestClient, db: DbSession) -> None:
    patient, memories = add_patient(db)
    old = add_session(db, patient, memories, ["neutral"], start=T0)
    new = add_session(db, patient, memories, ["negative"], start=T0 + timedelta(days=1))
    add_session(
        db, patient, memories, ["positive"], start=T0 + timedelta(days=2), status="in_progress"
    )

    sessions = client.get(f"/patients/{patient.patient_id}/sessions").json()["sessions"]

    assert [s["session_id"] for s in sessions] == [str(new.session_id), str(old.session_id)]


def test_other_patients_sessions_are_not_listed(client: TestClient, db: DbSession) -> None:
    patient, memories = add_patient(db)
    other, other_memories = add_patient(db)
    add_session(db, other, other_memories, ["positive"])

    assert client.get(f"/patients/{patient.patient_id}/sessions").json()["sessions"] == []


def test_limit_keeps_the_newest(client: TestClient, db: DbSession) -> None:
    patient, memories = add_patient(db)
    for day in range(3):
        add_session(db, patient, memories, ["positive"], start=T0 + timedelta(days=day))

    sessions = client.get(f"/patients/{patient.patient_id}/sessions", params={"limit": 2}).json()

    assert [s["start_time"] for s in sessions["sessions"]] == [
        "2026-12-12T10:00:00Z",
        "2026-12-11T10:00:00Z",
    ]
