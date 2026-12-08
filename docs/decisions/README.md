# Decision records

Short notes about decisions that affect the whole team. One file per decision, numbered in
order. These double as material for the report (Chapter 4/5 justifications).

Decisions that affect the app as well live in the front-end repo's
[`docs/decisions/`](https://github.com/r-omar71/Remini-FE/tree/main/docs/decisions)
(for example 0002, on-device emotion analysis, 0004, separate repos, and
[0005](https://github.com/r-omar71/Remini-FE/blob/main/docs/decisions/0005-connect-app-to-backend.md),
connecting the app through this repo's API contract).

| # | Decision | Status |
| --- | --- | --- |
| [0001](0001-fastapi-postgresql-backend.md) | FastAPI and PostgreSQL for the back end | Accepted |

## Adding one

1. Copy [`template.md`](template.md) to `NNNN-short-title.md` (next number).
2. Fill it in: half a page is plenty.
3. Add it to the table above in the same PR.

Status is one of: **Proposed** (still discussing), **Accepted**, **Superseded by NNNN**.
Don't delete old decisions; mark them superseded, so the history stays.
