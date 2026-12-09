"""POST /sessions (BE-04).

Uses the helpers from test_sessions_list.py. The first tests need no database; the rest run
against the local PostgreSQL and are skipped when it isn't running. Every test is rolled back.
"""

import uuid
from datetime import UTC, datetime
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select
from sqlalchemy.orm import Session as DbSession

from app.main import app
from app.models import Memory, Patient, Reaction, Session, SessionMemory
from app.routers import sessions as sessions_router
from app.schemas.sessions import SessionCreated, SessionDetail
from tests.test_sessions_list import add_patient, client, db  # noqa: F401


def session_body(
    patient_id: uuid.UUID | str,
    memories: list[Memory],
    emotions: list[str | None],
    **changes: Any,
) -> dict[str, Any]:
    """A valid request body: memories[i] shown in order, with reaction emotions[i] (or none)."""
    body: dict[str, Any] = {
        "session_id": str(uuid.uuid4()),
        "patient_id": str(patient_id),
        "start_time": "2026-12-10T10:00:00Z",
        "end_time": "2026-12-10T10:12:30Z",
        "planned_duration": None,
        "actual_duration": 690,
        "status": "completed",
        "session_memories": [
            {
                "memory_id": str(memory.memory_id),
                "display_order": order,
                "shown_at": f"2026-12-10T10:0{order}:00Z",
                "reaction": None
                if emotion is None
                else {
                    "emotion_type": emotion,
                    "confidence_score": None,
                    "model_version": "smile-v1",
                    "recorded_at": f"2026-12-10T10:0{order}:20Z",
                },
            }
            for order, (memory, emotion) in enumerate(zip(memories, emotions, strict=True), 1)
        ],
    }
    body.update(changes)
    return body


def count(database: DbSession, model: type, session_id: str) -> int:
    """Rows of `model` saved for one session."""
    if model is Session:
        stmt = select(func.count()).select_from(Session).where(Session.session_id == session_id)
    elif model is SessionMemory:
        stmt = select(func.count()).where(SessionMemory.session_id == session_id)
    else:
        stmt = (
            select(func.count())
            .select_from(Reaction)
            .join(SessionMemory)
            .where(SessionMemory.session_id == session_id)
        )
    return database.scalar(stmt)


def times_shown(database: DbSession, memories: list[Memory]) -> list[int]:
    for memory in memories:
        database.refresh(memory)
    return [memory.times_shown for memory in memories]


def other_patient(database: DbSession) -> tuple[Patient, list[Memory]]:
    return add_patient(database, photos=1)


# ---------- without a database: the body is checked before anything is saved ----------

FAKE = [Memory(memory_id=uuid.uuid4())]


def test_unknown_emotion_is_422_naming_the_field(client: TestClient) -> None:  # noqa: F811
    body = session_body(uuid.uuid4(), FAKE, ["happy"])

    response = client.post("/sessions", json=body)

    assert response.status_code == 422
    assert response.json()["error"]["code"] == "validation_error"
    assert response.json()["error"]["fields"] == ["session_memories.0.reaction.emotion_type"]


def test_end_before_start_is_422(client: TestClient) -> None:  # noqa: F811
    body = session_body(uuid.uuid4(), FAKE, [None], end_time="2026-12-10T09:00:00Z")

    response = client.post("/sessions", json=body)

    assert response.status_code == 422
    assert response.json()["error"]["fields"] == ["end_time"]


def test_an_image_field_is_refused(client: TestClient) -> None:  # noqa: F811
    """NFR-4: only results reach the server, never camera images."""
    body = session_body(uuid.uuid4(), FAKE, ["positive"], image="data:image/jpeg;base64,AAAA")

    response = client.post("/sessions", json=body)

    assert response.status_code == 422
    assert response.json()["error"]["fields"] == ["image"]


def test_in_progress_is_not_accepted(client: TestClient) -> None:  # noqa: F811
    body = session_body(uuid.uuid4(), FAKE, [None], status="in_progress")

    response = client.post("/sessions", json=body)

    assert response.status_code == 422
    assert response.json()["error"]["fields"] == ["status"]


def test_missing_model_version_is_422(client: TestClient) -> None:  # noqa: F811
    """TEST-01: each reaction must say which model read it."""
    body = session_body(uuid.uuid4(), FAKE, ["positive"])
    del body["session_memories"][0]["reaction"]["model_version"]

    response = client.post("/sessions", json=body)

    assert response.status_code == 422
    assert response.json()["error"]["code"] == "validation_error"
    assert response.json()["error"]["fields"] == ["session_memories.0.reaction.model_version"]


@pytest.mark.parametrize("confidence", [1.01, 2, -0.5])
def test_confidence_outside_0_to_1_is_422(client: TestClient, confidence: float) -> None:  # noqa: F811
    """TEST-01: confidence_score over 1 (or under 0) is refused."""
    body = session_body(uuid.uuid4(), FAKE, ["positive"])
    body["session_memories"][0]["reaction"]["confidence_score"] = confidence

    response = client.post("/sessions", json=body)

    assert response.status_code == 422
    assert response.json()["error"]["code"] == "validation_error"
    assert response.json()["error"]["fields"] == ["session_memories.0.reaction.confidence_score"]


# ---------- with the database ----------


def test_valid_session_returns_201_and_saves_everything(
    client: TestClient,  # noqa: F811
    db: DbSession,  # noqa: F811
) -> None:
    patient, memories = add_patient(db, photos=3)
    body = session_body(patient.patient_id, memories, ["positive", None, "negative"])

    response = client.post("/sessions", json=body)

    assert response.status_code == 201
    created = SessionCreated.model_validate(response.json())
    assert created.session_id == uuid.UUID(body["session_id"])
    assert count(db, Session, body["session_id"]) == 1
    assert count(db, SessionMemory, body["session_id"]) == 3
    assert count(db, Reaction, body["session_id"]) == 2  # the photo with no face has none

    saved = db.get(Session, uuid.UUID(body["session_id"]))
    assert saved.status == "completed"
    assert saved.actual_duration == 690
    assert saved.start_time == datetime(2026, 12, 10, 10, 0, tzinfo=UTC)
    assert [m.display_order for m in saved.session_memories] == [1, 2, 3]
    assert saved.session_memories[0].reaction.model_version == "smile-v1"


def test_times_shown_goes_up_and_score_does_not_change(
    client: TestClient,  # noqa: F811
    db: DbSession,  # noqa: F811
) -> None:
    patient, memories = add_patient(db, photos=3)
    body = session_body(patient.patient_id, memories[:2], ["positive", "neutral"])

    client.post("/sessions", json=body)

    assert times_shown(db, memories) == [1, 1, 0]  # the photo not shown stays at 0
    assert [memory.current_score for memory in memories] == [0, 0, 0]  # no scoring in Sprint 1


def test_sending_the_same_session_again_returns_200_and_adds_nothing(
    client: TestClient,  # noqa: F811
    db: DbSession,  # noqa: F811
) -> None:
    patient, memories = add_patient(db, photos=2)
    body = session_body(patient.patient_id, memories, ["positive", "unknown"])

    first = client.post("/sessions", json=body)
    second = client.post("/sessions", json=body)

    assert (first.status_code, second.status_code) == (201, 200)
    assert second.json() == {"session_id": body["session_id"]}
    assert count(db, Session, body["session_id"]) == 1
    assert count(db, SessionMemory, body["session_id"]) == 2
    assert count(db, Reaction, body["session_id"]) == 2
    assert times_shown(db, memories) == [1, 1]  # counted once, not twice


def test_a_resend_with_different_content_changes_nothing(
    client: TestClient,  # noqa: F811
    db: DbSession,  # noqa: F811
) -> None:
    """The first save wins."""
    patient, memories = add_patient(db, photos=2)
    body = session_body(patient.patient_id, memories, ["positive", "positive"])
    client.post("/sessions", json=body)

    changed = session_body(patient.patient_id, memories[:1], ["negative"], status="ended_early")
    changed["session_id"] = body["session_id"]
    response = client.post("/sessions", json=changed)

    assert response.status_code == 200
    saved = db.get(Session, uuid.UUID(body["session_id"]))
    db.refresh(saved)
    assert saved.status == "completed"
    assert count(db, SessionMemory, body["session_id"]) == 2


def test_two_requests_at_the_same_moment_save_once(
    client: TestClient,  # noqa: F811
    db: DbSession,  # noqa: F811
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """If the other request saves first, this one gets 200 instead of an error."""
    patient, memories = add_patient(db, photos=1)
    body = session_body(patient.patient_id, memories, ["positive"])
    client.post("/sessions", json=body)
    db.expunge_all()  # this request starts fresh, like a separate request would

    real_find = sessions_router._find_saved_session
    calls = []

    def not_saved_yet(db_: DbSession, session_id: uuid.UUID) -> Session | None:
        calls.append(session_id)
        return None if len(calls) == 1 else real_find(db_, session_id)

    monkeypatch.setattr(sessions_router, "_find_saved_session", not_saved_yet)
    response = client.post("/sessions", json=body)

    assert response.status_code == 200
    assert len(calls) == 2  # missed it once, then found it after the insert failed
    assert count(db, Session, body["session_id"]) == 1


def test_same_session_id_for_another_patient_is_409(
    client: TestClient,  # noqa: F811
    db: DbSession,  # noqa: F811
) -> None:
    patient, memories = add_patient(db, photos=1)
    other, other_memories = other_patient(db)
    body = session_body(patient.patient_id, memories, ["positive"])
    client.post("/sessions", json=body)

    clash = session_body(other.patient_id, other_memories, ["negative"])
    clash["session_id"] = body["session_id"]
    response = client.post("/sessions", json=clash)

    assert response.status_code == 409
    assert response.json()["error"]["code"] == "session_conflict"


def test_unknown_patient_is_404(client: TestClient, db: DbSession) -> None:  # noqa: F811
    patient, memories = add_patient(db, photos=1)
    body = session_body(uuid.uuid4(), memories, ["positive"])

    response = client.post("/sessions", json=body)

    assert response.status_code == 404
    assert response.json() == {
        "error": {"code": "patient_not_found", "message": "Patient not found"}
    }
    assert count(db, Session, body["session_id"]) == 0


def test_photo_of_another_patient_is_422_and_saves_nothing(
    client: TestClient,  # noqa: F811
    db: DbSession,  # noqa: F811
) -> None:
    patient, memories = add_patient(db, photos=2)
    _, other_memories = other_patient(db)
    body = session_body(patient.patient_id, [memories[0], other_memories[0]], ["positive", None])

    response = client.post("/sessions", json=body)

    assert response.status_code == 422
    assert response.json()["error"]["code"] == "memory_not_found"
    assert count(db, Session, body["session_id"]) == 0
    assert times_shown(db, memories) == [0, 0]


def test_unknown_photo_is_422(client: TestClient, db: DbSession) -> None:  # noqa: F811
    patient, _ = add_patient(db, photos=1)
    body = session_body(patient.patient_id, [Memory(memory_id=uuid.uuid4())], ["positive"])

    response = client.post("/sessions", json=body)

    assert response.status_code == 422
    assert response.json()["error"]["code"] == "memory_not_found"


def test_deleted_photo_is_422(client: TestClient, db: DbSession) -> None:  # noqa: F811
    patient, memories = add_patient(db, photos=1)
    memories[0].deleted_at = datetime(2026, 12, 1, tzinfo=UTC)
    db.flush()
    body = session_body(patient.patient_id, memories, ["positive"])

    response = client.post("/sessions", json=body)

    assert response.status_code == 422
    assert response.json()["error"]["code"] == "memory_not_found"


@pytest.mark.parametrize("status", ["pending", "rejected"])
def test_photo_not_approved_is_422(
    client: TestClient,  # noqa: F811
    db: DbSession,  # noqa: F811
    status: str,
) -> None:
    patient, memories = add_patient(db, photos=1)
    memories[0].status = status
    db.flush()
    body = session_body(patient.patient_id, memories, ["positive"])

    response = client.post("/sessions", json=body)

    assert response.status_code == 422
    assert response.json()["error"]["code"] == "memory_not_approved"


def test_a_session_with_zero_reactions_is_accepted(
    client: TestClient,  # noqa: F811
    db: DbSession,  # noqa: F811
) -> None:
    """No face was detected the whole time."""
    patient, memories = add_patient(db, photos=2)
    body = session_body(patient.patient_id, memories, [None, None], status="ended_early")

    response = client.post("/sessions", json=body)

    assert response.status_code == 201
    assert count(db, SessionMemory, body["session_id"]) == 2
    assert count(db, Reaction, body["session_id"]) == 0


def test_a_reaction_without_confidence_score_is_saved(
    client: TestClient,  # noqa: F811
    db: DbSession,  # noqa: F811
) -> None:
    """TEST-01: the Sprint 1 smile rule sends no score. Left out, not only null, is accepted."""
    patient, memories = add_patient(db, photos=1)
    body = session_body(patient.patient_id, memories, ["positive"])
    del body["session_memories"][0]["reaction"]["confidence_score"]

    response = client.post("/sessions", json=body)

    assert response.status_code == 201
    reaction = db.scalars(
        select(Reaction).join(SessionMemory).where(SessionMemory.session_id == body["session_id"])
    ).one()
    assert reaction.emotion_type == "positive"
    assert reaction.confidence_score is None


def test_an_error_while_saving_saves_nothing(
    db: DbSession,  # noqa: F811
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Everything is saved in one transaction: a failure at the last step keeps nothing."""
    patient, memories = add_patient(db, photos=2)
    db.commit()  # keep the test patient when the request rolls back
    body = session_body(patient.patient_id, memories, ["positive", "negative"])

    def fail() -> None:
        raise RuntimeError("database went away")

    monkeypatch.setattr(db, "commit", fail)
    response = TestClient(app, raise_server_exceptions=False).post("/sessions", json=body)

    assert response.status_code == 500
    assert response.json()["error"]["code"] == "internal_error"
    assert count(db, Session, body["session_id"]) == 0
    assert count(db, SessionMemory, body["session_id"]) == 0
    assert times_shown(db, memories) == [0, 0]


def test_the_saved_session_shows_up_in_the_list_and_the_summary(
    client: TestClient,  # noqa: F811
    db: DbSession,  # noqa: F811
) -> None:
    """End to end with BE-05 and BE-06: save, then read it back as the app would."""
    patient, memories = add_patient(db, photos=3)
    body = session_body(patient.patient_id, memories, ["positive", "neutral", "unknown"])
    client.post("/sessions", json=body)

    cards = client.get(f"/patients/{patient.patient_id}/sessions").json()["sessions"]
    detail = SessionDetail.model_validate(client.get(f"/sessions/{body['session_id']}").json())

    assert [card["session_id"] for card in cards] == [body["session_id"]]
    assert (detail.photos_shown, detail.positive_count, detail.unknown_count) == (3, 1, 1)
    assert detail.percent_positive == 50  # unknown left out: 1 of 2
