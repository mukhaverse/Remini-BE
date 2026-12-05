"""GET /sessions/{session_id} (BE-06).

Uses the helpers from test_sessions_list.py. The database tests are skipped when
PostgreSQL isn't running (docker compose up -d).
"""

import uuid

from fastapi.testclient import TestClient
from sqlalchemy.orm import Session as DbSession

from app.schemas.sessions import SessionDetail
from tests.test_sessions_list import add_patient, add_session, client, db  # noqa: F401


def test_session_id_must_be_a_uuid(client: TestClient) -> None:  # noqa: F811
    response = client.get("/sessions/not-a-uuid")

    assert response.status_code == 422
    assert response.json()["error"]["code"] == "validation_error"
    assert response.json()["error"]["fields"] == ["session_id"]


def test_unknown_session_is_404(client: TestClient, db: DbSession) -> None:  # noqa: F811
    response = client.get(f"/sessions/{uuid.uuid4()}")

    assert response.status_code == 404
    assert response.json() == {
        "error": {"code": "session_not_found", "message": "Session not found"}
    }


def test_detail_has_counts_and_one_reaction_per_photo(
    client: TestClient,  # noqa: F811
    db: DbSession,  # noqa: F811
) -> None:
    patient, memories = add_patient(db, photos=4)
    session = add_session(db, patient, memories, ["positive", None, "unknown", "neutral"])

    response = client.get(f"/sessions/{session.session_id}")

    assert response.status_code == 200
    body = SessionDetail.model_validate(response.json())  # matches the contract
    assert body.patient_id == patient.patient_id
    assert body.photos_shown == 4  # the photo with no reaction still counts
    assert body.positive_count == 1
    assert body.neutral_count == 1
    assert body.negative_count == 0
    assert body.unknown_count == 1
    assert body.percent_positive == 50  # 1 positive out of 2 rated; unknown is not counted

    reactions = [m["reaction"] for m in response.json()["memories"]]
    assert reactions[0]["emotion_type"] == "positive"
    assert reactions[0]["model_version"] == "smile-v1"
    assert reactions[1] is None  # no face detected for this photo
    assert reactions[2]["emotion_type"] == "unknown"
    assert reactions[3]["emotion_type"] == "neutral"


def test_photos_come_in_the_order_shown(client: TestClient, db: DbSession) -> None:  # noqa: F811
    patient, memories = add_patient(db, photos=3)
    session = add_session(db, patient, memories, ["positive", "neutral", "positive"])

    photos = client.get(f"/sessions/{session.session_id}").json()["memories"]

    assert [p["display_order"] for p in photos] == [1, 2, 3]
    assert photos[0]["image_url"].endswith("/0.jpg")  # a full URL, not just the file name
    assert photos[0]["shown_at"] == "2026-12-10T10:01:00Z"


def test_percent_positive_is_rounded(client: TestClient, db: DbSession) -> None:  # noqa: F811
    patient, memories = add_patient(db, photos=3)
    session = add_session(db, patient, memories, ["positive", "positive", "neutral"])

    body = client.get(f"/sessions/{session.session_id}").json()

    assert body["percent_positive"] == 67  # 2 of 3


def test_percent_is_zero_when_nothing_was_rated(client: TestClient, db: DbSession) -> None:  # noqa: F811
    patient, memories = add_patient(db, photos=2)
    session = add_session(db, patient, memories, ["unknown", None])

    body = client.get(f"/sessions/{session.session_id}").json()

    assert body["percent_positive"] == 0
    assert body["unknown_count"] == 1


def test_an_ended_early_session_shows_its_status(client: TestClient, db: DbSession) -> None:  # noqa: F811
    patient, memories = add_patient(db, photos=2)
    session = add_session(db, patient, memories, ["positive"], status="ended_early")

    body = client.get(f"/sessions/{session.session_id}").json()

    assert body["status"] == "ended_early"
    assert body["photos_shown"] == 1
