# Remini (back end)

The server for Remini, the adaptive reminiscence platform. It's a small Python API that the
Flutter app talks to: it stores patients, memory photos, sessions and reaction results.

**It does not run any AI.** Face tracking and reaction detection happen on the tablet, and
the app only sends results here (label, confidence, time), never camera images. See
[decision 0002 in the front-end repo](https://github.com/r-omar71/Remini-FE/blob/main/docs/decisions/0002-on-device-emotion-analysis.md).

## The stack

| Part | Tool |
| --- | --- |
| Language | Python 3.12 |
| API | FastAPI (docs served live at `/docs`) |
| Database | PostgreSQL 16, run locally with Docker |
| Talking to the database | SQLAlchemy |
| Creating and changing tables | Alembic migrations |
| Tests | pytest + FastAPI's `TestClient` |
| Lint and format | ruff |

Why these: [docs/decisions/0001-fastapi-postgresql-backend.md](docs/decisions/0001-fastapi-postgresql-backend.md).

## Where we're at

The repo is set up and **empty on purpose**: rules, checks and docs are in, the code isn't.
The Sprint 1 backend is planned on the Trello board, card by card:

1. **SETUP-01:** this repo, branch rules and the starter CI check *(done)*
2. **BE-01:** the FastAPI project skeleton and `GET /health`
3. **DB-01 → DB-05:** tables, local PostgreSQL, migrations, test patient and photos
4. **BE-02:** the API contract, agreed with the front-end team before endpoints are built
5. **BE-03 → BE-08, TEST-01, TEST-02:** endpoints, error handling, tests, CI, tablet demo

How to install and run the server gets added here with BE-01.

## What's where (once the code arrives)

```
app/          the FastAPI app: routers, models, schemas, settings
alembic/      database migrations
media/        stock test photos (never real people)
scripts/      seed script
tests/        pytest tests
docs/         API contract and decisions
```

## Rules

- Don't push to `main`. Make a branch, open a PR, get one of us to approve.
- Never commit passwords, `.env` files, or photos of real people (us included).
- No camera images ever reach the server, and no endpoint accepts them.
- More in [CONTRIBUTING.md](CONTRIBUTING.md).

## Links

- Front end: <https://github.com/r-omar71/Remini-FE>
- Trello (backend cards): <https://trello.com/b/yRzXUArk/remi>
- Jira: <https://mmaarrwwaa1425.atlassian.net/jira/software/c/projects/ARP/boards/3/backlog>

Marwa · Shumokh · Remas · Reman · Ghaida. Supervised by Dr. Muna Altherwi.
