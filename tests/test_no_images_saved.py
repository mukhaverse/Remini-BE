"""BE-08: NFR-4 in the database, and the two scripts for the tablet demo.

POST /sessions already refuses image fields (test_schemas.py, test_save_session.py). These check
the other side: no table can hold an image, and the check we run at the Sprint 1 review
(scripts/check_no_images.py) does find one if it is ever there. The database tests use the
helpers from test_sessions_list.py, are skipped when PostgreSQL isn't running, and are rolled back.
"""

import uuid
from datetime import UTC, datetime

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import LargeBinary, text
from sqlalchemy.orm import Session as DbSession

from app.main import app
from app.models import Base, Session
from scripts import check_no_images, network_info
from tests.test_save_session import session_body
from tests.test_sessions_list import add_patient, add_session, client, db  # noqa: F401

SEEDED_PATIENT = "a1b2c3d4-0000-0000-0000-000000000001"


def all_columns() -> list[tuple[str, object]]:
    return [
        (f"{table.name}.{column.name}", column.type)
        for table in Base.metadata.tables.values()
        for column in table.columns
    ]


# ---------- no table can hold an image ----------


def test_no_table_has_a_column_for_file_bytes() -> None:
    assert [name for name, kind in all_columns() if isinstance(kind, LargeBinary)] == []


def test_the_only_photo_column_is_a_file_name() -> None:
    """Photos are files in media/; the database keeps only their names."""
    words = ("image", "photo", "picture", "frame", "snapshot")
    photo_columns = [name for name, _ in all_columns() if any(w in name for w in words)]

    assert photo_columns == ["memories.image_url"]


# ---------- scripts/check_no_images.py ----------


def test_the_database_has_no_column_for_file_bytes(db: DbSession) -> None:  # noqa: F811
    """The real tables, made by the migrations, not only the models."""
    assert check_no_images.image_columns(db) == []


def test_the_check_finds_a_column_for_file_bytes(db: DbSession) -> None:  # noqa: F811
    """If a migration ever adds one, the review check fails. (Rolled back with the test.)"""
    db.execute(text("CREATE TABLE camera_frames (frame bytea)"))

    passed, report = check_no_images.report(db)

    assert check_no_images.image_columns(db) == ["camera_frames.frame"]
    assert not passed
    assert "FAIL" in report


def test_a_saved_session_leaves_only_reaction_results(
    client: TestClient,  # noqa: F811
    db: DbSession,  # noqa: F811
) -> None:
    patient, memories = add_patient(db, photos=3)
    body = session_body(patient.patient_id, memories, ["positive", "neutral", None])

    assert client.post("/sessions", json=body).status_code == 201
    passed, report = check_no_images.report(db)

    assert passed, report
    assert "PASS: only results are stored, no images." in report
    session = db.get(Session, uuid.UUID(body["session_id"]))
    rows = check_no_images.reaction_rows(db, session)
    assert [(order, emotion, version) for order, emotion, _, version, _ in rows] == [
        (1, "positive", "smile-v1"),
        (2, "neutral", "smile-v1"),
    ]


@pytest.mark.parametrize(
    "hidden",
    [
        "data:image/jpeg;base64,/9j/4AAQSkZJRg",
        "/9j/4AAQSkZJRgABAQ",  # base64 of a JPEG
        "iVBORw0KGgoAAAANSUhEUg",  # base64 of a PNG
        "A" * 10_001,  # too long to be a description
    ],
)
def test_the_check_finds_an_image_hidden_in_text(db: DbSession, hidden: str) -> None:  # noqa: F811
    _, memories = add_patient(db, photos=1)
    memories[0].description = hidden
    db.flush()

    passed, report = check_no_images.report(db)

    assert not passed
    assert "memories.description" in report
    assert "FAIL" in report


def test_the_report_shows_the_session_that_ended_last(db: DbSession) -> None:  # noqa: F811
    patient, memories = add_patient(db, photos=2)
    later = datetime(2099, 1, 1, 10, 0, tzinfo=UTC)  # after any real session on this laptop
    add_session(db, patient, memories, ["positive", "negative"])
    newest = add_session(db, patient, memories, ["positive", None], start=later)

    assert check_no_images.last_session(db).session_id == newest.session_id
    _, report = check_no_images.report(db)
    assert f"Last session: {newest.session_id}" in report
    assert "Photos shown: 2. Reaction rows: 1." in report


# ---------- scripts/network_info.py ----------


def test_the_tablet_lines_all_use_the_laptop_ip() -> None:
    lines = network_info.instructions("192.168.1.20", "http://127.0.0.1:8000/media")

    assert "MEDIA_BASE_URL=http://192.168.1.20:8000/media\n" in lines
    assert "photos would not load on the tablet" in lines
    assert "uvicorn app.main:app --host 0.0.0.0 --port 8000" in lines
    assert "http://192.168.1.20:8000/health" in lines
    assert "http://192.168.1.20:8000/media/01-old-house-jeddah.jpg" in lines
    assert (
        "flutter run --dart-define=API_URL=http://192.168.1.20:8000 "
        f"--dart-define=TEST_PATIENT_ID={SEEDED_PATIENT}"
    ) in lines


def test_it_says_when_photo_links_are_already_right() -> None:
    lines = network_info.instructions("192.168.1.20", "http://192.168.1.20:8000/media/")

    assert "Already set. Photo links will work on the tablet." in lines
    assert "would not load" not in lines


def test_the_photo_address_given_for_the_tablet_exists() -> None:
    response = TestClient(app).get(f"/media/{network_info.PHOTOS[0][0]}")

    assert response.status_code == 200
    assert response.headers["content-type"] == "image/jpeg"


def test_no_network_gives_a_clear_hint(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setattr(network_info, "laptop_ip", lambda: None)

    assert network_info.main() == 1
    assert "on no network" in capsys.readouterr().out


def test_the_laptop_ip_is_never_the_laptop_itself() -> None:
    ip = network_info.laptop_ip()

    assert ip is None or not ip.startswith("127.")
