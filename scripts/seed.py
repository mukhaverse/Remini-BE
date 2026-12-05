"""Add the test patient and her 12 photos to the database.

Run it from the project folder, with the database running:
    python -m scripts.seed           add the data (safe to run again)
    python -m scripts.seed --reset   delete old sessions first, then add the data
"""

import argparse
import uuid
from datetime import date

from sqlalchemy import delete

from app.database import SessionLocal
from app.models import Memory, Patient, Session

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


def reset_sessions(db) -> None:
    """Delete the test patient's sessions."""
    # The database deletes each session's session_memories and reactions too (ON DELETE CASCADE).
    result = db.execute(delete(Session).where(Session.patient_id == PATIENT_ID))
    print(f"Deleted {result.rowcount} old sessions")


def main() -> None:
    parser = argparse.ArgumentParser(description="Add the test patient and her photos.")
    parser.add_argument("--reset", action="store_true", help="delete old sessions first")
    args = parser.parse_args()

    db = SessionLocal()
    try:
        if args.reset:
            reset_sessions(db)
        seed_patient(db)
        db.flush()  # send the patient first, so the photos can point to her
        seed_memories(db)
        db.commit()
        print("Done. Patient ID:", PATIENT_ID)
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()


if __name__ == "__main__":
    main()
