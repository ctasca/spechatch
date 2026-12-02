# 000046 — Technical Plan

1. Add Alembic migration `0008_project_version.py` (`current_version`, `version_updated_at` on `projects`) and update `Project` + Pydantic schemas in `src/spechatch/incubator/models.py`.
2. Add `GET /projects/{slug}/version` and `POST /projects/{slug}/version/bump` in `src/spechatch/incubator/routes_ledger.py` with `_ALLOCATION_LOCK`, `IdempotencyRecord`, and `version.bumped` webhook dispatch.
3. Add `version.bumped` formatting support in `src/spechatch/incubator/notifier.py`.
4. Add `get_project_version` / `bump_project_version` to `IncubatorClient` (`src/spechatch/client.py`) and wire `--remote` / `--local` (plus `SPECHATCH_INCUBATOR_AUTO_SYNC`) into `spechatch version show|bump` in `src/spechatch/cli.py`.
5. Update `README.md`, `tests/test_incubator_migrations.py`, and `tests/test_versioning.py`.
