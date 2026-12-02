# 000046 — Tasks

- [x] **T1:** Add Alembic migration `0008_project_version.py` and `Project` version fields/schemas in `src/spechatch/incubator/models.py`.
- [x] **T2:** Implement `GET /projects/{slug}/version`, `POST /projects/{slug}/version/bump`, and `version.bumped` webhook formatting.
- [x] **T3:** Wire `IncubatorClient` and `spechatch version show|bump --remote|--local` + `README.md` + unit tests.
