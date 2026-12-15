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

The FastAPI skeleton is in and the server runs, with `GET /health` as its only endpoint.
The Sprint 1 backend is planned on the Trello board, card by card:

1. **SETUP-01:** this repo, branch rules and the starter CI check *(done)*
2. **BE-01:** the FastAPI project skeleton and `GET /health` *(done)*
3. **DB-01 → DB-05:** tables, local PostgreSQL, migrations, test patient and photos
4. **BE-02:** the API contract, agreed with the front-end team before endpoints are built
5. **BE-03 → BE-08, TEST-01, TEST-02:** endpoints, error handling, tests, CI, tablet demo

## Install and run

You need Python 3.12. The server starts without a database; local PostgreSQL comes with the
DB cards.

**Windows (PowerShell)**

```powershell
cd Remini-BE
py -3.12 -m venv .venv
.venv\Scripts\Activate.ps1
pip install -r requirements.txt
copy .env.example .env
uvicorn app.main:app --reload
```

If PowerShell blocks `Activate.ps1`, run this once:
`Set-ExecutionPolicy -Scope CurrentUser RemoteSigned`. If Python 3.12 is your only Python,
`python -m venv .venv` works too.

**macOS / Linux**

```bash
cd Remini-BE
python3.12 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
uvicorn app.main:app --reload
```

Then open:

- <http://127.0.0.1:8000/health>: returns `{"status": "ok"}` when the server is running
- <http://127.0.0.1:8000/docs>: Swagger, to try the API without the app

**Before you push**

```bash
pip install ruff
ruff check .
ruff format --check .
pytest
```
## Database

Everyone runs the same PostgreSQL 16 locally with Docker Compose. You need
[Docker Desktop](https://www.docker.com/products/docker-desktop/) open
(on Windows it also needs WSL: run `wsl --install --no-distribution` in an admin PowerShell, then restart).

**Start it**

```bash
docker compose up -d
docker compose ps        # wait until STATUS shows "healthy"
```

The database name, user, password and port come from your `.env`. Data is kept in the
Docker volume `remini-pgdata`, so it survives `docker compose down` and restarts.

> `DATABASE_URL` (used by the app) and the `POSTGRES_*` values (used by Docker) must match.
> If you change the user, password, port or database name, change it in both places.

**Run the migrations**

```bash
alembic upgrade head
```

Run it after every `git pull`. Tables are only created through migrations in
`alembic/versions/`, never by hand. To make a new migration after changing `app/models/`:

```bash
alembic revision --autogenerate -m "add patients table"
```

**Add the test data**

```bash
python -m scripts.seed           # safe to run again: it updates instead of adding twice
python -m scripts.seed --reset   # also deletes the test patient's old sessions
python -m scripts.seed --no-history   # without the 8 past sessions
```

It adds one test patient and her 12 stock photos from `media/`, all `approved`, in the
order set by `manual_order`, and 8 past sessions over the last two months (the same ones the
app's `MockPatientApi` shows), so the dashboard and its chart have data. Each run dates them back
from today again; sessions saved from the app are kept unless you pass `--reset`. The IDs are
fixed, so they are the same on every laptop:

- Patient: `a1b2c3d4-0000-0000-0000-000000000001`
- Photos: `a1b2c3d4-0000-0000-0000-000000000101` to `...000000000112`
- Past sessions: `00000000-0000-4000-8000-000000000200` (newest) to `...000000000207`

`image_url` holds only the file name (e.g. `01-old-house-jeddah.jpg`); the API adds
`MEDIA_BASE_URL` in front. Run the seed again after a database reset.

**Reset it** (deletes all local data)

```bash
docker compose down -v
docker compose up -d
alembic upgrade head
```

**Check it works**

```bash
pytest tests/test_database_postgres.py -v
```

These tests check UTF8 and that Arabic text saves and reads back unchanged. They are skipped
when the database isn't running.

**Problems**

- *`password authentication failed`*: another PostgreSQL on your laptop already uses port
  5432. In your `.env`, set `POSTGRES_PORT=5433` and use `5433` in `DATABASE_URL` too, then
  run `docker compose up -d` again.
- *Password changed in `.env` but it still fails*: the user and password are set only when the
  volume is first created. Reset the database (above).
  
## What's where (once the code arrives)

```
app/          the FastAPI app: routers, models, schemas, settings
alembic/      database migrations
media/        stock test photos (never real people)
scripts/      seed script
tests/        pytest tests
docs/         API contract and decisions
```

## Data names (Sprint 1)

Code and the API contract (BE-02) use the table and column names from the ER diagram.
Sprint 1 builds only `patients`, `memories`, `sessions`, `session_memories` and
`reactions`. What Sprint 1 leaves out (Jira ARP-51):

- No `users` table yet, so `patients.caregiver_id`, `memories.uploaded_by` and
  `sessions.caregiver_id` are left out until Sprint 2.
- No `patients.session_duration` yet: Sprint 1 has no session timer (ARP-83).
- `tags`, `memory_tags`, `patient_relatives`, `invitations` and `patient_transfers`
  come in Sprint 3.

Team decision: each memory shown in a session has at most one reaction result, so
`reactions.session_memory_id` is unique.

### Value lists

| Field | Allowed values |
| --- | --- |
| `memories.status` | `pending`, `approved`, `rejected` |
| `sessions.status` | `in_progress`, `completed`, `ended_early` |
| `reactions.emotion_type` | `positive`, `neutral`, `negative`, `unknown` |
| `reactions.model_version` | `smile-v1` (Sprint 1) |

### Units and time

- `sessions.planned_duration` and `sessions.actual_duration` are in **seconds**
  (pauses not counted in `actual_duration`).
- All timestamps are stored in UTC (`timestamptz` in PostgreSQL).

## Tablet demo (Sprint 1)

For the review, the tablet reaches this laptop over Wi-Fi, so the server listens on every network
card instead of only `127.0.0.1`:

```bash
python -m scripts.network_info                    # this laptop's IP and the exact lines to use
uvicorn app.main:app --host 0.0.0.0 --port 8000
```

**Demo laptop IP:** `<IP from scripts.network_info>`. It changes with the network, so update it
on the day of the review. `MEDIA_BASE_URL` in `.env` must use the same IP, or photos won't load
on the tablet.

All the steps, the NFR-4 check (`python -m scripts.check_no_images`) and fixes for common
problems: [docs/DEMO.md](docs/DEMO.md).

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
