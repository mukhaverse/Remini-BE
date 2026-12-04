"""The validation rules in app/schemas/ (BE-02), checked without a database."""

import copy
import uuid
from typing import Any

import pytest
from pydantic import ValidationError

from app.schemas.sessions import SessionCreate, SessionDetail

MEMORY_1 = "a1b2c3d4-0000-0000-0000-000000000101"
MEMORY_2 = "a1b2c3d4-0000-0000-0000-000000000102"


def session_body() -> dict[str, Any]:
    return {
        "session_id": str(uuid.uuid4()),
        "patient_id": "a1b2c3d4-0000-0000-0000-000000000001",
        "start_time": "2026-12-10T10:00:00Z",
        "end_time": "2026-12-10T10:12:30Z",
        "actual_duration": 690,
        "status": "completed",
        "session_memories": [
            {
                "memory_id": MEMORY_1,
                "display_order": 1,
                "shown_at": "2026-12-10T10:00:05Z",
                "reaction": {
                    "emotion_type": "positive",
                    "confidence_score": 0.82,
                    "model_version": "smile-v1",
                    "recorded_at": "2026-12-10T10:00:20Z",
                },
            },
            {
                "memory_id": MEMORY_2,
                "display_order": 2,
                "shown_at": "2026-12-10T10:04:10Z",
                "reaction": None,
            },
        ],
    }


def wrong_fields(body: dict[str, Any]) -> list[str]:
    with pytest.raises(ValidationError) as caught:
        SessionCreate.model_validate(body)
    return [".".join(str(part) for part in error["loc"]) for error in caught.value.errors()]


def test_a_valid_session_is_accepted() -> None:
    session = SessionCreate.model_validate(session_body())

    assert len(session.session_memories) == 2
    assert session.session_memories[1].reaction is None


def test_a_session_with_no_reactions_is_accepted() -> None:
    body = session_body()
    body["session_memories"][0]["reaction"] = None

    assert SessionCreate.model_validate(body).session_memories[0].reaction is None


def test_times_are_turned_into_utc() -> None:
    body = session_body()
    body["start_time"] = "2026-12-10T13:00:00+03:00"  # Saudi time

    session = SessionCreate.model_validate(body)

    assert session.model_dump(mode="json")["start_time"] == "2026-12-10T10:00:00Z"


def test_a_time_without_a_zone_is_refused() -> None:
    body = session_body()
    body["start_time"] = "2026-12-10T10:00:00"

    assert wrong_fields(body) == ["start_time"]


def test_end_time_must_be_after_start_time() -> None:
    body = session_body()
    body["end_time"] = body["start_time"]

    assert wrong_fields(body) == ["end_time"]


@pytest.mark.parametrize("emotion", ["happy", "POSITIVE", ""])
def test_unknown_emotion_codes_are_refused(emotion: str) -> None:
    body = session_body()
    body["session_memories"][0]["reaction"]["emotion_type"] = emotion

    assert wrong_fields(body) == ["session_memories.0.reaction.emotion_type"]


@pytest.mark.parametrize("confidence", [-0.1, 1.5])
def test_confidence_must_be_between_0_and_1(confidence: float) -> None:
    body = session_body()
    body["session_memories"][0]["reaction"]["confidence_score"] = confidence

    assert wrong_fields(body) == ["session_memories.0.reaction.confidence_score"]


def test_model_version_is_required() -> None:
    body = session_body()
    del body["session_memories"][0]["reaction"]["model_version"]

    assert wrong_fields(body) == ["session_memories.0.reaction.model_version"]


def test_in_progress_is_not_a_finished_session() -> None:
    body = session_body()
    body["status"] = "in_progress"

    assert wrong_fields(body) == ["status"]


def test_a_photo_can_be_shown_only_once() -> None:
    body = session_body()
    body["session_memories"][1]["memory_id"] = MEMORY_1

    assert wrong_fields(body) == ["session_memories"]


def test_two_photos_cant_share_a_display_order() -> None:
    body = session_body()
    body["session_memories"][1]["display_order"] = 1

    assert wrong_fields(body) == ["session_memories"]


@pytest.mark.parametrize("field", ["image", "image_base64", "frame"])
def test_no_image_fields_are_accepted(field: str) -> None:
    """NFR-4: unknown fields are refused, so a camera image can't be sent."""
    body = session_body()
    body[field] = "data:image/jpeg;base64,AAAA"

    assert wrong_fields(body) == [field]


def test_no_image_fields_inside_a_reaction() -> None:
    body = session_body()
    body["session_memories"][0]["reaction"]["image"] = "AAAA"

    assert wrong_fields(body) == ["session_memories.0.reaction.image"]


def test_arabic_text_is_kept_exactly() -> None:
    detail = {
        "session_id": str(uuid.uuid4()),
        "patient_id": str(uuid.uuid4()),
        "start_time": "2026-12-10T10:00:00Z",
        "end_time": "2026-12-10T10:12:30Z",
        "actual_duration": 690,
        "status": "completed",
        "photos_shown": 1,
        "positive_count": 0,
        "neutral_count": 0,
        "negative_count": 0,
        "unknown_count": 0,
        "percent_positive": 0,
        "memories": [
            {
                "memory_id": MEMORY_1,
                "description": "يوم زواجنا، ١٩٧٢",
                "image_url": "http://127.0.0.1:8000/media/wedding.jpg",
                "display_order": 1,
                "shown_at": "2026-12-10T10:00:05Z",
                "reaction": None,
            }
        ],
    }

    out = SessionDetail.model_validate(copy.deepcopy(detail)).model_dump(mode="json")

    assert out["memories"][0]["description"] == "يوم زواجنا، ١٩٧٢"
