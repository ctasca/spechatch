---
id: BUG-0015
kind: bugfix
title: Verify Incubator API key auth in doctor and guard against relative SQLite DB
  split
status: done
version: 0.83.3
created: 2026-12-15 10:07
updated: 2026-12-15 10:13
completed: 2026-12-15
tests:
  required: true
  paths:
    - tests/test_doctor_and_cli_auto_sync.py
    - tests/test_setup_wizard.py
---

# BUG-0015 — Verify Incubator API key auth in doctor and guard against relative SQLite DB split

## 1. Bug Summary & Reproduction Steps

1. Initialize Project 1 (`proj1`), run `spechatch admin init` (or `spechatch setup wizard` superuser bootstrap) without `SPECHATCH_DATABASE_URL` set, store its API key globally (`SPECHATCH_PROJ1_API_KEY`), and start `spechatch serve` from `proj1/`.
2. Initialize Project 2 (`routescope`), run `spechatch admin init` (or `spechatch setup wizard` superuser bootstrap) in `routescope/`, and store its generated API key globally (`SPECHATCH_ROUTESCOPE_API_KEY`).
3. Run `spechatch doctor` in `routescope/` — it reports **9/9 PASSED, 0 errors, 0 warnings** (`api_key=configured`, `incubator Reachable`).
4. Run `spechatch approve 000001 --phase clarify` or `spechatch incubator project list` in `routescope/` — it fails with `HTTP 401: {"detail": "Invalid API key"}`.

## 2. Root Cause

1. `_check_incubator()` in `src/spechatch/doctor.py` only calls the unauthenticated `GET /api/spechatch/v1/health` endpoint and never verifies the active API key against `GET /api/spechatch/v1/auth/me` when `auth_enabled` is `true` (or an API key is configured).
2. `SpechatchSettings.effective_database_url` falls back to the CWD-relative `sqlite:///spechatch.db`. Running `spechatch admin init` or `spechatch setup wizard`'s superuser bootstrap in a second repository silently initializes a brand-new, separate SQLite database and mints a key unknown to the already-running Incubator server.

## 3. Proposed Fix

1. Add `IncubatorClient.auth_me()` (`GET /api/spechatch/v1/auth/me`) in `src/spechatch/client.py`.
2. Update `_check_incubator()` in `src/spechatch/doctor.py` so when `health()` succeeds and `auth_enabled` is `true`:
   - If no API key is configured, report `status="error"` with an actionable hint naming the project-prefixed or shared `API_KEY` secret command.
   - Call `client.auth_me()`: on `200`, include the authenticated identity (`auth=<username>`) in the `[OK]` summary; on `401` (`IncubatorClientError` with `status_code == 401`), report `status="error"` with a clear message and hint explaining the likely cause (stale/mismatched project-prefixed key or second local SQLite DB) and exact remediation commands (`spechatch secret put API_KEY ... --global --shared`).
3. In `src/spechatch/wizard.py` and `spechatch admin init` (`src/spechatch/cli.py`), warn clearly when `SPECHATCH_DATABASE_URL` is unset (falling back to CWD-relative `sqlite:///spechatch.db`) and/or when a local Incubator is already reachable at `SPECHATCH_URL`, advising the user to reuse their existing Incubator & API key rather than creating a second local database.

## 4. Regression Test & Acceptance Criteria

- [x] **AC-1:** **GIVEN** an Incubator server with `auth_enabled=true` and a workspace whose configured API key is rejected with HTTP 401 (`Invalid API key`), **WHEN** `spechatch doctor` runs, **THEN** the `incubator` check fails with `status="error"`, reports authentication failure (`401`), and provides an actionable hint referencing `spechatch secret put API_KEY`.
- [x] **AC-2:** **GIVEN** an Incubator server with `auth_enabled=true` and a workspace with no configured API key, **WHEN** `spechatch doctor` runs, **THEN** the `incubator` check fails with `status="error"` indicating that authentication is required and no API key is configured.
- [x] **AC-3:** **GIVEN** an Incubator server with `auth_enabled=true` and a valid API key, **WHEN** `spechatch doctor` runs, **THEN** the `incubator` check passes with `status="ok"` and includes the authenticated username in its summary.
- [x] **AC-4:** **GIVEN** an Incubator server with `auth_enabled=false`, **WHEN** `spechatch doctor` runs, **THEN** the `incubator` check passes with `status="ok"` without failing on missing API keys.
- [x] **AC-5:** **GIVEN** a workspace with `SPECHATCH_DATABASE_URL` unset (relative `sqlite:///spechatch.db` fallback) and an already-reachable Incubator at `SPECHATCH_URL`, **WHEN** `spechatch setup wizard` reaches the superuser bootstrap step, **THEN** it warns the user that an Incubator is already running and advises reusing the existing API key instead of initializing a second local SQLite database.
