# API contract (Sprint 1)

How the Remini app and this server talk to each other. This file is the **only copy** of the
contract: the front-end repo links here. The Pydantic models in `app/schemas/` follow it exactly,
and `tests/test_api_contract.py` checks every example below against them.

- **Status:** agreed with the front-end team on 2026-12-10: the app on Remini-FE `main` reads and
  sends exactly these shapes ([Remini-FE#4](https://github.com/r-omar71/Remini-FE/pull/4)), tested
  end to end on an iPad (BE-02)
- **Version:** 0.1.1
- **Keeping both repos in step:** [CONTRACT_TODO.md](CONTRACT_TODO.md)
- **Try it live:** <http://127.0.0.1:8000/docs> (Swagger), as each endpoint is built

## Basics

| Rule | Detail |
| --- | --- |
| Base URL | `http://<laptop-ip>:8000` on the team Wi-Fi; `http://127.0.0.1:8000` on your own laptop |
| Format | JSON, UTF-8 (Arabic and English both work) |
| Names | `snake_case`, the same as the database columns ([README, "Data names (Sprint 1)"](../README.md#data-names-sprint-1)) |
| IDs | UUID strings. The app creates `session_id`; the server creates the rest |
| Times | ISO 8601 **with a time zone**. The server stores and sends UTC, ending in `Z`. A time without a zone is refused |
| Durations | Whole seconds |
| Words for people | None. The API sends **codes** (`positive`, `ended_early`, `patient_not_found`); the app shows its own Arabic or English text for each code, and formats times in the user's language |
| Images | Never sent to the server (NFR-4). Request bodies refuse any field not listed here |
| Login | None in Sprint 1 (known limitation; accounts come in Sprint 2) |

## Value lists

| Field | Codes |
| --- | --- |
| `reaction.emotion_type` | `positive`, `neutral`, `negative`, `unknown` |
| session `status` | `in_progress`, `completed`, `ended_early` (the app sends only `completed` or `ended_early`) |
| `reaction.model_version` | `smile-v1` in Sprint 1 |

`completed` covers both ways a session finishes on its own: the time ran out, or every photo was
shown. `ended_early` means the caregiver ended it.

## Errors

Every error has the same shape:

<!-- model: ErrorResponse -->
```json
{
  "error": {
    "code": "patient_not_found",
    "message": "Patient not found"
  }
}
```

`message` is English for developers; the app shows its own text for `code`. A
`validation_error` also lists the wrong fields, as dotted paths with list positions counted from 0:

<!-- model: ErrorResponse -->
```json
{
  "error": {
    "code": "validation_error",
    "message": "Request is not valid",
    "fields": ["session_memories.0.reaction.emotion_type", "end_time"]
  }
}
```

| Code | HTTP | When |
| --- | --- | --- |
| `validation_error` | 422 | The request has the wrong shape: a missing or unknown field, a value not in the lists, a time without a zone, `end_time` not after `start_time`, a photo or `display_order` repeated |
| `patient_not_found` | 404 | No patient with that `patient_id` |
| `session_not_found` | 404 | No session with that `session_id` |
| `memory_not_found` | 422 | A `memory_id` in `POST /sessions` doesn't exist, is deleted, or belongs to another patient |
| `memory_not_approved` | 422 | A `memory_id` in `POST /sessions` isn't approved yet |
| `session_conflict` | 409 | The `session_id` is already saved for a **different** patient |
| `payload_too_large` | 413 | The request body is over 1 MB |
| `not_found` | 404 | No endpoint at that path (a typo in the URL) |
| `method_not_allowed` | 405 | The path exists but not with that method, e.g. `DELETE /health` |
| `http_error` | other | Any other HTTP error the server raises itself; `message` says which |
| `internal_error` | 500 | Anything unexpected. No SQL or stack trace is ever sent |

## Endpoints

| # | Method and path | Used by | Card |
| --- | --- | --- | --- |
| 1 | `GET /health` | Checking the server is reachable | BE-01 |
| 2 | `GET /patients/{patient_id}` | Dashboard header | BE-03 |
| 3 | `GET /patients/{patient_id}/session-photos` | Start of a session | BE-03 |
| 4 | `POST /sessions` | End of a session | BE-04 |
| 5 | `GET /patients/{patient_id}/sessions` | Dashboard session cards | BE-05 |
| 6 | `GET /sessions/{session_id}` | Summary page and session details | BE-06 |

There are no endpoints for the emotion model, pause or resume: those happen only on the tablet.

### 1. `GET /health`

Answers when the server is running. It doesn't touch the database, and the app screens don't use it.

**200**

<!-- model: HealthResponse -->
```json
{ "status": "ok" }
```

### 2. `GET /patients/{patient_id}`

The patient's name and birth date for the dashboard header. `birth_date` is `YYYY-MM-DD`; the app works out the age from it.

**200**

<!-- model: PatientOut -->
```json
{
  "patient_id": "a1b2c3d4-0000-0000-0000-000000000001",
  "name": "فاطمة أحمد",
  "birth_date": "1948-03-15"
}
```

| Error | When |
| --- | --- |
| 404 `patient_not_found` | Unknown `patient_id` |
| 422 `validation_error` | `patient_id` isn't a UUID |

### 3. `GET /patients/{patient_id}/session-photos`

The photos to show in a new session, in order.

- Only **approved** photos that aren't deleted (FR-32).
- Order: `manual_order` first (1, 2, 3 ...), then photos without one, oldest first.
- `image_url` is a full URL the tablet can open: `MEDIA_BASE_URL` + the file name, URL-encoded (a space becomes `%20`).
- No photos: `memories` is an empty list, and the app shows "no memories" (UC-13 A1).

**200**

<!-- model: SessionPhotosOut -->
```json
{
  "patient_id": "a1b2c3d4-0000-0000-0000-000000000001",
  "memories": [
    {
      "memory_id": "a1b2c3d4-0000-0000-0000-000000000101",
      "description": "يوم زواجنا، ١٩٧٢",
      "image_url": "http://192.168.1.20:8000/media/wedding.jpg",
      "manual_order": 1
    },
    {
      "memory_id": "a1b2c3d4-0000-0000-0000-000000000102",
      "description": "Trip to Taif",
      "image_url": "http://192.168.1.20:8000/media/taif.jpg",
      "manual_order": null
    }
  ]
}
```

| Error | When |
| --- | --- |
| 404 `patient_not_found` | Unknown `patient_id` |
| 422 `validation_error` | `patient_id` isn't a UUID |

### 4. `POST /sessions`

Saves one finished session: the photos shown, in order, and the reaction to each. The app sends
it **once, at the end**. Everything is saved in one database transaction, so either all of it is
saved or nothing is.

- `session_id` is created by the app. Sending the same session again (for example after the
  connection dropped) returns **200** and saves nothing new (UC-13 A6).
- One reaction per photo shown (team decision). `reaction` is `null` when no face was detected
  for that photo; a session with no reactions at all is accepted.
- `confidence_score` and `planned_duration` may be `null` in Sprint 1.
- `actual_duration` is in seconds, pauses not counted.
- The body never contains images or files (NFR-4).

**Request**

<!-- model: SessionCreate -->
```json
{
  "session_id": "3f0c6c2e-8a51-4a57-9d43-2b6f1c0e9a11",
  "patient_id": "a1b2c3d4-0000-0000-0000-000000000001",
  "start_time": "2026-12-10T10:00:00Z",
  "end_time": "2026-12-10T10:12:30Z",
  "planned_duration": null,
  "actual_duration": 690,
  "status": "ended_early",
  "session_memories": [
    {
      "memory_id": "a1b2c3d4-0000-0000-0000-000000000101",
      "display_order": 1,
      "shown_at": "2026-12-10T10:00:05Z",
      "reaction": {
        "emotion_type": "positive",
        "confidence_score": null,
        "model_version": "smile-v1",
        "recorded_at": "2026-12-10T10:00:20Z"
      }
    },
    {
      "memory_id": "a1b2c3d4-0000-0000-0000-000000000102",
      "display_order": 2,
      "shown_at": "2026-12-10T10:04:10Z",
      "reaction": null
    }
  ]
}
```

**201** (saved) or **200** (this `session_id` was already saved)

<!-- model: SessionCreated -->
```json
{ "session_id": "3f0c6c2e-8a51-4a57-9d43-2b6f1c0e9a11" }
```

| Error | When |
| --- | --- |
| 404 `patient_not_found` | Unknown `patient_id` |
| 409 `session_conflict` | `session_id` already saved for another patient |
| 413 `payload_too_large` | Body over 1 MB |
| 422 `memory_not_found` | A `memory_id` doesn't exist, is deleted, or belongs to another patient |
| 422 `memory_not_approved` | A `memory_id` isn't approved |
| 422 `validation_error` | Wrong shape or values (see Errors) |

### 5. `GET /patients/{patient_id}/sessions`

The patient's finished sessions (`completed` or `ended_early`) for the dashboard cards, newest
first. Optional query: `limit`, from 1 to 100, default 20.

**200**

<!-- model: SessionListOut -->
```json
{
  "patient_id": "a1b2c3d4-0000-0000-0000-000000000001",
  "sessions": [
    {
      "session_id": "3f0c6c2e-8a51-4a57-9d43-2b6f1c0e9a11",
      "start_time": "2026-12-10T10:00:00Z",
      "actual_duration": 690,
      "status": "ended_early",
      "photos_shown": 2,
      "positive_count": 1,
      "neutral_count": 0,
      "negative_count": 0,
      "unknown_count": 0
    }
  ]
}
```

No sessions: `sessions` is an empty list.

| Error | When |
| --- | --- |
| 404 `patient_not_found` | Unknown `patient_id` |
| 422 `validation_error` | `patient_id` isn't a UUID, or `limit` is outside 1 to 100 |

### 6. `GET /sessions/{session_id}`

Everything the summary page and the session details page need.

- The counts cover photos shown; a photo with `reaction: null` counts in `photos_shown` only.
- `percent_positive` = positive ÷ (positive + neutral + negative) × 100, rounded to a whole
  number. `unknown` isn't counted, and it's 0 when there are no reactions.
- `memories` lists one entry per photo shown, in `display_order`.

**200**

<!-- model: SessionDetail -->
```json
{
  "session_id": "3f0c6c2e-8a51-4a57-9d43-2b6f1c0e9a11",
  "patient_id": "a1b2c3d4-0000-0000-0000-000000000001",
  "start_time": "2026-12-10T10:00:00Z",
  "end_time": "2026-12-10T10:12:30Z",
  "actual_duration": 690,
  "status": "ended_early",
  "photos_shown": 2,
  "positive_count": 1,
  "neutral_count": 0,
  "negative_count": 0,
  "unknown_count": 0,
  "percent_positive": 100,
  "memories": [
    {
      "memory_id": "a1b2c3d4-0000-0000-0000-000000000101",
      "description": "يوم زواجنا، ١٩٧٢",
      "image_url": "http://192.168.1.20:8000/media/wedding.jpg",
      "display_order": 1,
      "shown_at": "2026-12-10T10:00:05Z",
      "reaction": {
        "emotion_type": "positive",
        "confidence_score": null,
        "model_version": "smile-v1",
        "recorded_at": "2026-12-10T10:00:20Z"
      }
    },
    {
      "memory_id": "a1b2c3d4-0000-0000-0000-000000000102",
      "description": "Trip to Taif",
      "image_url": "http://192.168.1.20:8000/media/taif.jpg",
      "display_order": 2,
      "shown_at": "2026-12-10T10:04:10Z",
      "reaction": null
    }
  ]
}
```

| Error | When |
| --- | --- |
| 404 `session_not_found` | Unknown `session_id` |
| 422 `validation_error` | `session_id` isn't a UUID |

## Changes

| Version | Date | Change |
| --- | --- | --- |
| 0.1.1 | 2026-12-10 | No change to the shapes: agreed with the front-end team, and the app matches it (Remini-FE#4) |
| 0.1.1 | 2026-12-06 | Error codes `not_found`, `method_not_allowed` and `http_error` added: the server already sent them (BE-07) |
| 0.1.0 | 2026-12-04 | First draft for Sprint 1 (BE-02): 6 endpoints, names from the database |
