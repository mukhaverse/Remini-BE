"""Check in the database that no camera images were saved, only reaction rows (NFR-4, BE-08).

Run it from the project folder, with the database running, after a session on the tablet:
    python -m scripts.check_no_images

It looks at every table, not only the ones we expect, and prints PASS or FAIL.
"""

import sys

from sqlalchemy import select, text
from sqlalchemy.orm import Session as DbSession

from app.database import SessionLocal
from app.models import Reaction, Session, SessionMemory

# What an image looks like when hidden in a text column: a data URL, or base64 of a JPEG or
# PNG file. A very long value is suspicious too: descriptions and labels are short.
IMAGE_STARTS = ("data:image%", "/9j/%", "iVBORw0KGgo%")
MAX_TEXT_LENGTH = 10_000


def image_columns(db: DbSession) -> list[str]:
    """Columns that can hold a file's bytes (bytea). There should be none."""
    rows = db.execute(
        text(
            "SELECT table_name, column_name FROM information_schema.columns "
            "WHERE table_schema = current_schema() AND data_type = 'bytea' "
            "ORDER BY table_name, column_name"
        )
    )
    return [f"{table}.{column}" for table, column in rows]


def image_like_values(db: DbSession) -> list[str]:
    """Text or JSON columns holding something that looks like an image, with how many rows."""
    columns = db.execute(
        text(
            "SELECT table_name, column_name FROM information_schema.columns "
            "WHERE table_schema = current_schema() "
            "AND data_type IN ('text', 'character varying', 'json', 'jsonb') "
            "ORDER BY table_name, column_name"
        )
    ).all()
    quote = db.get_bind().dialect.identifier_preparer.quote
    params = {f"start{i}": start for i, start in enumerate(IMAGE_STARTS)}
    found = []
    for table, column in columns:
        value = f"CAST({quote(column)} AS text)"
        looks_like_image = " OR ".join(f"{value} LIKE :{name}" for name in params)
        count = db.scalar(
            text(
                f"SELECT count(*) FROM {quote(table)} "
                f"WHERE {looks_like_image} OR length({value}) > :max_length"
            ),
            {**params, "max_length": MAX_TEXT_LENGTH},
        )
        if count:
            found.append(f"{table}.{column}: {count} value(s)")
    return found


def last_session(db: DbSession) -> Session | None:
    """The session that ended last, e.g. the one just run on the tablet."""
    return db.scalars(
        select(Session).order_by(Session.end_time.desc().nulls_last(), Session.start_time.desc())
    ).first()


def reaction_rows(db: DbSession, session: Session) -> list[tuple]:
    """(display order, emotion, confidence, model version, time) for each photo shown."""
    return db.execute(
        select(
            SessionMemory.display_order,
            Reaction.emotion_type,
            Reaction.confidence_score,
            Reaction.model_version,
            Reaction.recorded_at,
        )
        .select_from(SessionMemory)
        .join(Reaction)
        .where(SessionMemory.session_id == session.session_id)
        .order_by(SessionMemory.display_order)
    ).all()


def report(db: DbSession) -> tuple[bool, str]:
    """(passed, the text to print)."""
    columns = image_columns(db)
    values = image_like_values(db)
    lines = [
        "NFR-4: no camera images in the database",
        "",
        "Columns that can hold a file (bytea): " + (", ".join(columns) or "none"),
        "Text that looks like an image: " + (", ".join(values) or "none"),
    ]

    session = last_session(db)
    if session is None:
        lines += ["", "No session saved yet. Run one on the tablet, then check again."]
    else:
        shown = len(session.session_memories)
        reactions = reaction_rows(db, session)
        lines += [
            "",
            f"Last session: {session.session_id} ({session.status}, ended {session.end_time})",
            f"  Photos shown: {shown}. Reaction rows: {len(reactions)}.",
            "  Each reaction row holds only the result:",
        ]
        for order, emotion, confidence, model_version, recorded_at in reactions:
            score = "-" if confidence is None else f"{confidence:.2f}"
            lines.append(f"    {order:>2}. {emotion:<8} {score:>5}  {model_version}  {recorded_at}")

    passed = not columns and not values
    lines += [
        "",
        "PASS: only results are stored, no images."
        if passed
        else "FAIL: something above can hold or holds an image.",
    ]
    return passed, "\n".join(lines)


def main() -> int:
    db = SessionLocal()
    try:
        passed, text_to_print = report(db)
    finally:
        db.close()
    print(text_to_print)
    return 0 if passed else 1


if __name__ == "__main__":
    sys.exit(main())
