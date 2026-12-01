# 0001. FastAPI and PostgreSQL for the back end

- **Status:** Accepted
- **Date:** 2026-12-02
- **Decided by:** the team, at Sprint 1 planning

## Context

The app needs a server that stores patients, memory photos, sessions and reaction results,
and later accounts, relatives, invitations and memory scores. All face and emotion analysis
runs on the tablet ([front-end decision 0002](https://github.com/r-omar71/Remini-FE/blob/main/docs/decisions/0002-on-device-emotion-analysis.md)),
so the server never runs a model during a session: it only receives results.

The team knows Python (the emotion model is trained in Python too), and has five people
of mixed experience, so the stack should be simple to learn and well documented.

## Decision

- **FastAPI** (Python 3.12) for the API.
- **PostgreSQL 16** for the database, run locally with Docker Compose.
- **SQLAlchemy** to work with the database, **Alembic** for migrations.
- **pytest** with FastAPI's `TestClient` for tests, **ruff** for lint and format.

## Options considered

- **FastAPI (chosen):** Python, so the same language as the ML work; request and response
  checking for free with Pydantic; live API docs at `/docs` that the front-end team can try
  without the app. Smaller than Django, so less to learn.
- **Django + Django REST Framework:** more built in (admin pages, accounts), but heavier
  and slower to learn for what we need.
- **Node.js / Express:** familiar to some of us, but a second language next to the Python
  ML work, and no automatic request checking or docs.
- **PostgreSQL (chosen) vs MongoDB:** our data is relational (patient → memories →
  sessions → reactions), and the rules we need (a reaction must point to a real photo,
  no duplicate sessions) are easy to enforce with foreign keys and constraints.
- **Firebase:** fast to start, but the scoring logic and per-patient access rules are
  harder to control, and data location matters under the Saudi PDPL.

## Consequences

- The front end and back end are connected only by the API contract, which this repo owns
  once BE-02 is done.
- Everyone working on the back end needs Python 3.12 and Docker installed.
- Tables only change through Alembic migrations, so every teammate's database stays the same.
- The server must never accept camera images (NFR-4). This is checked in code review and
  tests.
