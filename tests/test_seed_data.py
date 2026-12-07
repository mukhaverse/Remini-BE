"""TEST-01: the seed data through the API, Arabic and English text, and error codes.

Uses the test database from conftest.py, which loads the seed data (the test patient and her 12
photos) at the start of each run. Every change a test makes is rolled back. Skipped when
PostgreSQL isn't running.
"""

import uuid
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session as DbSession

from app.models import Memory
from scripts.seed import PATIENT, PATIENT_ID, PHOTOS, memory_id
from tests.test_save_session import session_body

# ---------- the seed data, exactly as saved ----------


def test_the_seeded_patient_comes_back_exactly(client: TestClient, db: DbSession) -> None:
    response = client.get(f"/patients/{PATIENT_ID}")

    assert response.status_code == 200
    assert response.json() == {
        "patient_id": str(PATIENT_ID),
        "name": PATIENT["name"],
        "birth_date": PATIENT["birth_date"].isoformat(),
    }


def test_the_seeded_photos_come_back_in_order_with_their_text_exactly(
    client: TestClient, db: DbSession
) -> None:
    """Arabic with shadda (حنّا, جدّو), English with an apostrophe, numbers: all unchanged."""
    response = client.get(f"/patients/{PATIENT_ID}/session-photos")

    assert response.status_code == 200
    memories = response.json()["memories"]
    assert [m["description"] for m in memories] == [text for _, text in PHOTOS]
    assert [m["manual_order"] for m in memories] == list(range(1, 13))
    assert [m["image_url"].rsplit("/", 1)[1] for m in memories] == [name for name, _ in PHOTOS]


@pytest.mark.parametrize("file_name", [name for name, _ in PHOTOS])
def test_every_seeded_photo_file_exists(client: TestClient, file_name: str) -> None:
    response = client.get(f"/media/{file_name}")

    assert response.status_code == 200
    assert response.headers["content-type"] == "image/jpeg"


# ---------- Arabic and English text comes back exactly as saved ----------

MIXED_TEXT = [
    "يوم زواجنا، ١٩٧٢ — Our wedding day",  # Arabic comma, Arabic-Indic digits, a dash
    "جدّتي فاطِمة 👵 in Taif",  # shadda, kasra, an emoji
    "Ahmed's first day at school / أول يوم دراسي لأحمد",
]


@pytest.mark.parametrize("text", MIXED_TEXT)
def test_a_description_comes_back_exactly_as_saved(
    client: TestClient, db: DbSession, text: str
) -> None:
    db.get(Memory, memory_id(1)).description = text
    db.flush()

    photos = client.get(f"/patients/{PATIENT_ID}/session-photos").json()["memories"]

    assert photos[0]["description"] == text


@pytest.mark.parametrize("text", MIXED_TEXT)
def test_the_session_summary_shows_the_description_exactly(
    client: TestClient, db: DbSession, text: str
) -> None:
    memory = db.get(Memory, memory_id(1))
    memory.description = text
    db.flush()
    body = session_body(PATIENT_ID, [memory], ["positive"])
    assert client.post("/sessions", json=body).status_code == 201

    summary = client.get(f"/sessions/{body['session_id']}").json()

    assert summary["memories"][0]["description"] == text


# ---------- every error response carries its code ----------

UNKNOWN = uuid.uuid4()
FAKE_PHOTO = [Memory(memory_id=uuid.uuid4())]

ERRORS: list[tuple[str, str, Any, int, str]] = [
    ("GET", f"/patients/{UNKNOWN}", None, 404, "patient_not_found"),
    ("GET", f"/patients/{UNKNOWN}/session-photos", None, 404, "patient_not_found"),
    ("GET", f"/patients/{UNKNOWN}/sessions", None, 404, "patient_not_found"),
    ("GET", f"/sessions/{UNKNOWN}", None, 404, "session_not_found"),
    ("GET", "/patients/not-a-uuid", None, 422, "validation_error"),
    ("POST", "/sessions", {}, 422, "validation_error"),
    ("POST", "/sessions", session_body(UNKNOWN, FAKE_PHOTO, [None]), 404, "patient_not_found"),
    ("POST", "/sessions", session_body(PATIENT_ID, FAKE_PHOTO, [None]), 422, "memory_not_found"),
    ("GET", "/nope", None, 404, "not_found"),
    ("DELETE", "/health", None, 405, "method_not_allowed"),
]


@pytest.mark.parametrize(("method", "path", "body", "status", "code"), ERRORS)
def test_every_error_has_the_contract_shape_and_its_code(
    client: TestClient,
    db: DbSession,
    method: str,
    path: str,
    body: Any,
    status: int,
    code: str,
) -> None:
    response = client.request(method, path, json=body)

    assert response.status_code == status
    error = response.json()["error"]
    assert error["code"] == code
    assert isinstance(error["message"], str) and error["message"]
    assert set(response.json()) == {"error"}
    assert set(error) <= {"code", "message", "fields"}


def test_a_too_large_body_has_its_code(client: TestClient) -> None:
    response = client.post(
        "/sessions",
        content=b"x" * (1024 * 1024 + 1),
        headers={"content-type": "application/json"},
    )

    assert response.status_code == 413
    assert response.json()["error"]["code"] == "payload_too_large"
