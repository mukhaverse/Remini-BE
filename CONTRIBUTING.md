# Contributing

How we work in this repo. Same rules as the front end, adjusted for Python. If something
here is wrong or annoying, change it in a pull request.

## 1. Branches

`main` is always working. Nobody pushes to it directly.

Make one branch per Trello card, named `type/card-id-short-description`:

| Type | Use for | Example |
| --- | --- | --- |
| `feat/` | new feature or endpoint | `feat/be-04-save-session` |
| `fix/` | bug fix | `fix/be-05-wrong-counts` |
| `chore/` | setup, configs, dependencies | `chore/be-01-skeleton` |
| `db/` | tables and migrations | `db/db-03-patients-memories` |
| `docs/` | documentation only | `docs/be-02-api-contract` |
| `test/` | tests only | `test/test-01-sessions` |

```bash
git switch main
git pull
git switch -c feat/be-04-save-session
```

## 2. Commits

Small commits with a clear message, using [Conventional Commits](https://www.conventionalcommits.org/):

```
feat(sessions): save a finished session with its reactions
fix(sessions): don't save the same session twice
db: add sessions and reactions tables
docs: add POST /sessions to the API contract
chore(deps): update fastapi
```

The scope is the area you changed (`patients`, `sessions`, `media`, ...) or one of:
`db`, `core`, `ci`, `deps`. Leave it out if the change is everywhere.

## 3. Pull requests

1. Push your branch and open a PR into `main`.
2. Fill in the PR template (what changed, which Trello card, how you tested).
3. CI must be green.
4. At least **one** teammate reviews and approves.
5. Use **Squash and merge** (the branch is deleted automatically).

Keep PRs small. One card = one PR is ideal.

## 4. Before you push

```bash
ruff check .
ruff format .
pytest            # once tests exist (TEST-01)
```

CI runs the same checks, so running them locally saves you a round trip.

## 5. Code style

- One router file per area in `app/routers/` (`patients.py`, `sessions.py`).
- Request and response shapes are Pydantic models in `app/schemas/`; database tables are
  SQLAlchemy models in `app/models/`. Don't return database models straight from an
  endpoint.
- Tables are only created or changed through Alembic migrations, never by hand.
- JSON keys and column names are `snake_case` and match the API contract exactly.
- The API sends **codes, not sentences** (`positive`, `ended_early`, `patient_not_found`).
  The app turns codes into Arabic or English text.
- Dates are stored and sent in UTC, ISO 8601.

## 6. Packages

Add a package to `requirements.txt` only when it's needed, and say why in the PR. For a big
one (a new database library, auth library, ...), write a decision record (section 8).

Dependabot opens one PR a month with updates. Treat it like any PR: CI green, then merge.

## 7. Secrets and privacy (important)

- Never commit `.env` files, keys, passwords, or tokens. Use `.env.example` to show which
  variables exist.
- Never commit photos of real people, including teammates. `media/` holds stock photos only.
- No endpoint accepts camera images or frames, and no table stores them (NFR-4).
- Logs contain IDs only, never a patient's name or other personal details.

## 8. Decisions

When the team decides something that affects everyone (a library, a data format, a scope
change), add a short file in [`docs/decisions/`](docs/decisions/) using the template there.
If it affects the app too, link it from the front-end repo.

## 9. Definition of done

A card is done when:

- [ ] The acceptance criteria on the Trello card are all ticked
- [ ] Tests for the new logic exist and pass
- [ ] CI is green and the PR is merged
- [ ] The API contract is updated if an endpoint changed, and the front-end team knows
