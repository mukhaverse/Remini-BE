"""Add the test patient, her 12 photos and 8 past sessions to the database.

Run it from the project folder, with the database running:
    python -m scripts.seed                add the data (safe to run again)
    python -m scripts.seed --reset        delete old sessions first, then add the data
    python -m scripts.seed --no-history   leave out the 8 past sessions
"""

import argparse
import random
import uuid
from datetime import UTC, date, datetime, time, timedelta

from sqlalchemy import delete, func, select

from app.database import SessionLocal
from app.models import Memory, Patient, Reaction, Session, SessionMemory

# Fixed IDs, so the tablet and the tests always find the same patient and photos.
PATIENT_ID = uuid.UUID("a1b2c3d4-0000-0000-0000-000000000001")

PATIENT = {
    "name": "فاطمة",
    "birth_date": date(1948, 3, 15),
    "consent_given_by": "أحمد محمد",  # her son
    "camera_consent": True,
}

# (file name in media/, description). The list order is manual_order 1 to 12.
PHOTOS = [
    ("01-old-house-jeddah.jpg", "بيتنا القديم في جدة البلد"),
    ("02-henna-night.jpg", "ليلة حنّا بنتي سمية"),
    ("03-first-car.jpg", "Our first car, 1970"),
    ("04-makkah.jpg", "آخر عمرة لي"),
    ("05-ahmed-little.jpg", "أحمد وهو صغير"),
    ("06-ahmed-winter-coat.jpg", "Ahmed's first winter coat"),
    ("07-farm-horses.jpg", "رحلة المزرعة مع الخيل"),
    ("08-holiday-house.jpg", "Our summer trip abroad, 1985"),
    ("09-cat-lulu.jpg", "قطتنا لولو"),
    ("10-ahmed-graduation.jpg", "Ahmed's graduation day"),
    ("11-grandpa-and-sara.jpg", "جدّو مع حفيدته سارة"),
    ("12-mohammed-garden.jpg", "Mohammed in our garden"),
]


def seed_patient(db) -> Patient:
    """Add the test patient, or update her if she is already there."""
    patient = db.get(Patient, PATIENT_ID)
    if patient is None:
        patient = Patient(patient_id=PATIENT_ID)
        db.add(patient)
        print("Added patient", PATIENT["name"])
    else:
        print("Patient", PATIENT["name"], "is already there, updating her data")

    for field, value in PATIENT.items():
        setattr(patient, field, value)
    return patient


def memory_id(order: int) -> uuid.UUID:
    """Fixed ID for each photo: order 1 gives ...000000000101, order 12 gives ...000000000112."""
    return uuid.UUID(f"a1b2c3d4-0000-0000-0000-{100 + order:012d}")


def seed_memories(db) -> None:
    """Add the 12 test photos as approved memories, or update them if they are already there."""
    for order, (file_name, description) in enumerate(PHOTOS, start=1):
        memory = db.get(Memory, memory_id(order))
        if memory is None:
            memory = Memory(memory_id=memory_id(order), patient_id=PATIENT_ID)
            db.add(memory)
            print(f"  Added photo {order}: {file_name}")
        else:
            print(f"  Photo {order} is already there, updating it")

        memory.image_url = file_name  # file name only; the API adds MEDIA_BASE_URL
        memory.description = description
        memory.status = "approved"
        memory.manual_order = order


# Her past sessions, the same as the app's mock (MockPatientApi._history in Remini-FE):
# (days ago, hour, minute, seconds on screen, positive, neutral, unknown, no reaction, status).
# Sprint 1 never produces "negative".
HISTORY = [
    (1, 10, 30, 905, 7, 3, 0, 0, "completed"),
    (8, 11, 0, 720, 5, 3, 0, 0, "completed"),
    (15, 9, 40, 610, 4, 4, 0, 1, "completed"),
    (22, 10, 15, 540, 5, 2, 1, 0, "completed"),
    (29, 16, 5, 300, 2, 3, 0, 0, "ended_early"),
    (36, 10, 0, 660, 4, 4, 0, 0, "completed"),
    (50, 11, 20, 600, 3, 4, 1, 1, "completed"),
    (64, 9, 50, 480, 2, 4, 0, 0, "completed"),
]


def session_id(index: int) -> uuid.UUID:
    """Fixed ID for past session [index] (0 is the newest), the same as the app's mock."""
    return uuid.UUID(f"00000000-0000-4000-8000-{0x200 + index:012x}")


def history_sessions(now: datetime) -> list[Session]:
    """The past sessions, dated back from [now] so the dashboard always has recent ones."""
    sessions = []
    for index, row in enumerate(HISTORY):
        days_ago, hour, minute, seconds, positive, neutral, unknown, no_face, status = row
        day = (now - timedelta(days=days_ago)).date()
        start = datetime.combine(day, time(hour, minute), tzinfo=UTC)

        # One result (or none) per photo, mixed in a fixed order so every run gives the same.
        emotions: list[str | None] = (
            ["positive"] * positive + ["neutral"] * neutral + ["unknown"] * unknown
        ) + [None] * no_face
        random.Random(index).shuffle(emotions)

        # Each photo stays 30 to 45 seconds on screen; together they make up the session.
        weights = [30 + (k * 5 + index) % 16 for k in range(len(emotions))]
        shown_at = start
        shown = []
        for k, emotion in enumerate(emotions):
            on_screen = int(seconds * weights[k] / sum(weights) + 0.5)
            item = SessionMemory(
                memory_id=memory_id((k + index * 3) % len(PHOTOS) + 1),
                display_order=k + 1,
                shown_at=shown_at,
            )
            if emotion is not None:
                item.reaction = Reaction(
                    emotion_type=emotion,
                    confidence_score=None,
                    model_version="smile-v1",
                    recorded_at=shown_at + timedelta(seconds=on_screen // 2),
                )
            shown.append(item)
            shown_at += timedelta(seconds=on_screen)

        sessions.append(
            Session(
                session_id=session_id(index),
                patient_id=PATIENT_ID,
                start_time=start,
                end_time=start + timedelta(seconds=seconds),
                planned_duration=None,
                actual_duration=seconds,
                status=status,
                session_memories=shown,
            )
        )
    return sessions


def seed_sessions(db, now: datetime | None = None) -> None:
    """Add her past sessions again, with fresh dates. Sessions saved from the app stay."""
    ids = [session_id(index) for index in range(len(HISTORY))]
    db.execute(delete(Session).where(Session.session_id.in_(ids)))
    db.add_all(history_sessions(now or datetime.now(UTC)))
    print(f"  Added {len(HISTORY)} past sessions")


def count_times_shown(db) -> None:
    """Set each photo's times_shown to the number of sessions that showed it."""
    shown = dict(
        db.execute(
            select(SessionMemory.memory_id, func.count()).group_by(SessionMemory.memory_id)
        ).all()
    )
    for order in range(1, len(PHOTOS) + 1):
        db.get(Memory, memory_id(order)).times_shown = shown.get(memory_id(order), 0)


def reset_sessions(db) -> None:
    """Delete the test patient's sessions."""
    # The database deletes each session's session_memories and reactions too (ON DELETE CASCADE).
    result = db.execute(delete(Session).where(Session.patient_id == PATIENT_ID))
    print(f"Deleted {result.rowcount} old sessions")


def main() -> None:
    parser = argparse.ArgumentParser(description="Add the test patient, her photos and sessions.")
    parser.add_argument("--reset", action="store_true", help="delete old sessions first")
    parser.add_argument("--no-history", action="store_true", help="leave out the past sessions")
    args = parser.parse_args()

    db = SessionLocal()
    try:
        if args.reset:
            reset_sessions(db)
        seed_patient(db)
        db.flush()  # send the patient first, so the photos can point to her
        seed_memories(db)
        if not args.no_history:
            db.flush()  # the photos first, so the sessions can point to them
            seed_sessions(db)
        db.flush()
        count_times_shown(db)
        db.commit()
        print("Done. Patient ID:", PATIENT_ID)
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()


if __name__ == "__main__":
    main()
