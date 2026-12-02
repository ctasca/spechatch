---
id: '000046'
kind: spec
title: Incubator-Backed Atomic Project Versioning and version.bumped Webhooks
status: done
version: 0.45.0
authors:
- ctasca
created: '2026-12-02 12:07'
updated: '2026-12-02 12:44'
files:
  - src/spechatch/incubator/migrations/versions/0008_project_version.py
  - src/spechatch/incubator/models.py
  - src/spechatch/incubator/routes_ledger.py
  - src/spechatch/incubator/notifier.py
  - src/spechatch/client.py
  - src/spechatch/cli.py
  - src/spechatch/mcp_server.py
  - README.md
tests:
  required: true
  files:
    - tests/test_versioning.py
    - tests/test_incubator_migrations.py
    - tests/test_mcp_server.py
---

# 000046 — Incubator-Backed Atomic Project Versioning and `version.bumped` Webhooks

## 1. Intent & Problem

When multiple developers or AI agents branch from `develop` in parallel and each runs `spechatch version bump minor` locally, both branches allocate the same version number and collide at merge time. By adding an atomic, idempotent Incubator version authority (`GET /projects/{slug}/version` and `POST /projects/{slug}/version/bump`), teams can reserve monotonic SemVer or CalVer versions centrally (just like `POST /ids` for spec IDs), detect local-vs-remote version drift, and receive `version.bumped` webhook notifications — while standalone/offline projects continue working 100% locally.

## 2. Scope & Non-Goals

### In Scope
- Alembic migration `0008_project_version` (20 chars, fits PostgreSQL `VARCHAR(32)`):
  - Adds nullable `current_version VARCHAR(64)` and `version_updated_at TIMESTAMP WITH TIME ZONE` columns to `projects`.
- Incubator API endpoints in `src/spechatch/incubator/routes_ledger.py`:
  - `GET /api/spechatch/v1/projects/{slug}/version` (`viewer+` role) → returns `ProjectVersionView`.
  - `POST /api/spechatch/v1/projects/{slug}/version/bump` (`developer+` role, optional `Idempotency-Key` header):
    - Runs under `_ALLOCATION_LOCK` (+ `SELECT ... FOR UPDATE` on PostgreSQL).
    - Reuses allocated version via `IdempotencyRecord` (`counter_name="version"`) when `Idempotency-Key` matches.
    - Floors against the higher of `project.current_version` and `payload.local_version` (when SemVer) so Incubator never lags behind local manifests.
    - Computes next SemVer or CalVer version, updates `Project.current_version`, emits `version.bumped` on EventBus, and dispatches project webhooks.
- Webhook formatting in `src/spechatch/incubator/notifier.py`:
  - Renders `version.bumped` cleanly in Teams Adaptive Cards, Slack, and Discord (`previous → current`, `scheme`, `actor`).
- `IncubatorClient` methods (`get_project_version`, `bump_project_version`) in `src/spechatch/client.py`.
- CLI flags in `src/spechatch/cli.py`:
  - `spechatch version [show] [--remote | --local]` (respects `SPECHATCH_INCUBATOR_AUTO_SYNC`, displays local vs. remote version and flags drift).
  - `spechatch version bump [...] [--remote | --local]` (atomically allocates version on Incubator when remote is active and not `--dry-run`, then applies the allocated version to all local manifests; falls back locally with a warning if auto-sync cannot reach the Incubator).
- Unit tests in `tests/test_versioning.py` and `tests/test_incubator_migrations.py`.

### Out of Scope
- Automatically tagging Git commits or pushing tags to origin.

## 3. Acceptance Criteria

- [x] **AC-1:** **GIVEN** Alembic migration `0008_project_version`, **WHEN** upgrading from `0007_webhook_templates` to `head` and downgrading back to `0007_webhook_templates`, **THEN** `current_version` and `version_updated_at` are added and dropped cleanly with revision length `<= 32`.
- [x] **AC-2:** **GIVEN** two sequential `POST /projects/{slug}/version/bump` (`minor`) calls from two developers starting from `local_version="0.44.0"`, **WHEN** executed with distinct `Idempotency-Key` headers, **THEN** the first allocates `0.45.0` and the second allocates `0.46.0` atomically; replaying the first `Idempotency-Key` returns `0.45.0` with `reused=true`.
- [x] **AC-3:** **GIVEN** a project webhook subscribed to `version.bumped` (or `*`), **WHEN** `POST /projects/{slug}/version/bump` succeeds, **THEN** a `version.bumped` event is emitted and dispatched with `previous`, `current`, and `scheme` (formatted cleanly in Teams/Slack/Discord).
- [x] **AC-4:** **GIVEN** `spechatch version show --remote` and `spechatch version bump minor --remote`, **WHEN** run against an Incubator server, **THEN** `show` displays both local and remote versions (highlighting drift if different) and `bump` allocates remotely and updates all local manifests.
- [x] **AC-5:** **GIVEN** the full test suite and verification checks, **WHEN** `make check` and `spechatch verify` run, **THEN** all lint, typecheck, test, and verification checks pass with 0 issues.
