# Contract to-do: keeping the app and the server in step

The [API contract](API_CONTRACT.md) is the only copy (front-end
[decision 0005](https://github.com/r-omar71/Remini-FE/blob/main/docs/decisions/0005-connect-app-to-backend.md)).
This list tracks what still has to change, in either repo, for both sides' code and docs to
match it. Tick an item in the PR that does it; add new ones as they come up.

## Every contract change (checklist for the PR)

- [ ] `docs/API_CONTRACT.md`: the change, the version number and a row in **Changes**.
- [ ] `app/schemas/`: the Pydantic models, and `tests/test_api_contract.py` passes.
- [ ] Remini-FE, in a PR opened at the same time: `test/fixtures/contract/` (the JSON
      examples, copied from the contract), the models and `MockPatientApi`.
- [ ] Both PRs link each other, and both merge before the next demo.

## Sprint 1: connecting the app (2026-12-08)

The app items were merged into Remini-FE `main` with
[Remini-FE#4](https://github.com/r-omar71/Remini-FE/pull/4) on 2026-12-10.

- [x] App reads the wrapped lists: `{patient_id, memories}` and `{patient_id, sessions}`.
- [x] App reads one `reaction` object (or `null`) per photo in `GET /sessions/{id}`.
- [x] App sends `session_memories` with one `reaction` (or `null`) per photo, no unknown fields.
- [x] App keeps the server's photo order (`manual_order` first, photos without one last).
- [x] App stops calling `GET /me` (not in the contract until Sprint 2).
- [x] App's test patient ID is the seeded one (`a1b2c3d4-0000-0000-0000-000000000001`).
- [x] Remini-FE `docs/API_CONTRACT.md` is a link here, not a second copy.
- [x] Remini-FE decision 0002 notes the agreed field names.
- [x] Contract **Status** changed from "draft, waiting for the front-end team's review" to
      **agreed** (2026-12-10).
- [x] Full flow on the iPad simulator against the real back end (2026-12-08): dashboard,
      camera check, two photos, end early, summary, dashboard card and session details all
      show what the server saved (`POST /sessions` 201, one reaction per photo).
- [ ] Reactions from the real camera with `model_version: "smile-v1"` (smile rule, ARP-84, in
      progress). Until then the real camera saves `reaction: null` for every photo; the
      stand-in camera sends `fake-v1`, which the server accepts but the contract doesn't list.
- [x] Full flow on a real iPad against the laptop over Wi-Fi (2026-12-10): local-network
      prompt, photos from the laptop, two sessions saved (201) and shown on the dashboard.
- [ ] The same on an Android tablet ([DEMO.md](DEMO.md)), including plain `http://` in a debug
      build.

## Later

- [ ] `GET /me` and login (Sprint 2): add to the contract before either side builds it; the
      app's dashboard greeting comes back with it.
- [ ] Patient settings (FR-18): the session length is fixed at 15 minutes in the app until
      the contract has it; `planned_duration` is then the patient's setting.
- [ ] `confidence_score` once the emotion model replaces the smile rule (`model_version`
      changes from `smile-v1`).
- [ ] Consider generating the app's models from `/openapi.json` once the API grows, so drift
      is caught by the build instead of by tests.
- [ ] HTTPS when the server is hosted (release builds of the app refuse plain `http://`).
