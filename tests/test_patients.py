"""GET /patients/{id} and GET /patients/{id}/session-photos (BE-03).

Uses the helpers from test_sessions_list.py. The database tests are skipped when
PostgreSQL isn't running (docker compose up -d).
"""

import uuid
from datetime import UTC, datetime

from fastapi.testclient import TestClient
from sqlalchemy.orm import Session as DbSession

from app.models import Memory, Patient
from app.schemas.patients import PatientOut, SessionPhotosOut
from tests.test_sessions_list import add_patient, client, db  # noqa: F401, F811

# ---------- without a database ----------


def test_patient_id_must_be_a_uuid(client: TestClient) -> None:  # noqa: F811
    for path in ("/patients/not-a-uuid", "/patients/not-a-uuid/session-photos"):
        response = client.get(path)

        assert response.status_code == 422
        assert response.json()["error"]["code"] == "validation_error"
        assert response.json()["error"]["fields"] == ["patient_id"]


def test_photo_files_are_served(client: TestClient) -> None:  # noqa: F811
    response = client.get("/media/01-old-house-jeddah.jpg")

    assert response.status_code == 200
    assert response.headers["content-type"] == "image/jpeg"


# ---------- with the database ----------


def add_memory(
    db: DbSession,  # noqa: F811
    patient: Patient,
    name: str,
    status: str = "approved",
    manual_order: int | None = None,
    deleted: bool = False,
) -> Memory:
    memory = Memory(
        patient_id=patient.patient_id,
        image_url=name,
        description=name,
        status=status,
        manual_order=manual_order,
        deleted_at=datetime.now(UTC) if deleted else None,
    )
    db.add(memory)
    db.flush()
    return memory


def test_unknown_patient_is_404(client: TestClient, db: DbSession) -> None:  # noqa: F811
    for path in (f"/patients/{uuid.uuid4()}", f"/patients/{uuid.uuid4()}/session-photos"):
        response = client.get(path)

        assert response.status_code == 404
        assert response.json() == {
            "error": {"code": "patient_not_found", "message": "Patient not found"}
        }


def test_patient_has_name_and_birth_date(client: TestClient, db: DbSession) -> None:  # noqa: F811
    patient, _ = add_patient(db)

    response = client.get(f"/patients/{patient.patient_id}")

    assert response.status_code == 200
    PatientOut.model_validate(response.json())  # matches the contract
    assert response.json() == {
        "patient_id": str(patient.patient_id),
        "name": "فاطمة أحمد",
        "birth_date": "1948-03-15",
    }


def test_no_photos_gives_an_empty_list(client: TestClient, db: DbSession) -> None:  # noqa: F811
    patient, _ = add_patient(db, photos=0)

    response = client.get(f"/patients/{patient.patient_id}/session-photos")

    assert response.status_code == 200
    assert response.json() == {"patient_id": str(patient.patient_id), "memories": []}


def test_only_approved_and_not_deleted_photos(client: TestClient, db: DbSession) -> None:  # noqa: F811
    patient, _ = add_patient(db, photos=0)
    good = add_memory(db, patient, "good.jpg", manual_order=1)
    add_memory(db, patient, "pending.jpg", status="pending", manual_order=2)
    add_memory(db, patient, "rejected.jpg", status="rejected", manual_order=3)
    add_memory(db, patient, "deleted.jpg", manual_order=4, deleted=True)

    response = client.get(f"/patients/{patient.patient_id}/session-photos")

    memories = response.json()["memories"]
    assert [m["memory_id"] for m in memories] == [str(good.memory_id)]


def test_photos_are_sorted_by_manual_order_and_unordered_come_last(
    client: TestClient,  # noqa: F811
    db: DbSession,  # noqa: F811
) -> None:
    patient, _ = add_patient(db, photos=0)
    add_memory(db, patient, "c.jpg", manual_order=3)
    add_memory(db, patient, "none.jpg", manual_order=None)
    add_memory(db, patient, "a.jpg", manual_order=1)
    add_memory(db, patient, "b.jpg", manual_order=2)

    response = client.get(f"/patients/{patient.patient_id}/session-photos")

    SessionPhotosOut.model_validate(response.json())  # matches the contract
    memories = response.json()["memories"]
    assert [m["description"] for m in memories] == ["a.jpg", "b.jpg", "c.jpg", "none.jpg"]
    assert [m["manual_order"] for m in memories] == [1, 2, 3, None]


def test_image_url_is_a_full_url(client: TestClient, db: DbSession) -> None:  # noqa: F811
    patient, _ = add_patient(db, photos=0)
    add_memory(db, patient, "wedding.jpg", manual_order=1)

    memory = client.get(f"/patients/{patient.patient_id}/session-photos").json()["memories"][0]

    assert memory["image_url"].startswith("http")
    assert memory["image_url"].endswith("/media/wedding.jpg")


def test_image_url_is_url_encoded(client: TestClient, db: DbSession) -> None:  # noqa: F811
    patient, _ = add_patient(db, photos=0)
    add_memory(db, patient, "trip #2 a?b.jpg", manual_order=1)

    memory = client.get(f"/patients/{patient.patient_id}/session-photos").json()["memories"][0]

    assert memory["image_url"].endswith("/media/trip%20%232%20a%3Fb.jpg")


def test_other_patients_photos_are_not_listed(client: TestClient, db: DbSession) -> None:  # noqa: F811
    patient, _ = add_patient(db, photos=0)
    other, _ = add_patient(db, photos=2)

    response = client.get(f"/patients/{patient.patient_id}/session-photos")

    assert response.json()["memories"] == []
    assert other.patient_id != patient.patient_id
