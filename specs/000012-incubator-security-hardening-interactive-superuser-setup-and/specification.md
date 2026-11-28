---
id: '000012'
kind: spec
title: Incubator Security Hardening, Interactive Superuser Setup, and DB-Backed Project
  Settings
status: done
version: 0.12.0
authors:
- carlo.tasca
created: 2026-11-28 11:46
updated: 2026-11-28 12:37
tests:
  required: true
  pytest:
  - tests/test_incubator_security_and_settings.py
  - tests/test_incubator_migrations.py
  - tests/test_readme_docs.py
---

# 000012 — Incubator Security Hardening, Interactive Superuser Setup, and DB-Backed Project Settings

## 1. Intent & Problem

Before moving to Phase 4 (MCP server and Web Board), the incubator needs three security and governance improvements:
1. **No interactive superuser setup:** Today creating an initial superuser requires putting plaintext `SPECHATCH_ADMIN_PASSWORD` in `.env`, which tends to linger on disk.
2. **Fail-open / prefix-overridable auth risk:** `SPECHATCH_AUTH_ENABLED` can currently be overridden by project-prefixed `SPECHATCH_<PREFIX>_AUTH_ENABLED`, and `spechatch serve --host 0.0.0.0` silently runs in unauthenticated superuser open mode if `SPECHATCH_AUTH_ENABLED` is forgotten.
3. **No DB-authoritative per-project governance settings:** Enforcement mode, human-approval requirements, lease TTL caps, and active constitution hash should live in the database per project (created automatically on project creation and editable only by `owner` / `superuser`) rather than trusting local developer `.env` or YAML edits.

## 2. Scope & Non-Goals

### In Scope
- **Alembic Migration `0005_project_settings.py`:**
  - Create `<prefix>project_settings` (`project_id` PK, `enforcement_mode`, `require_human_approval`, `required_approval_phases_json`, `require_tests_for_complete`, `default_lease_ttl_seconds`, `max_lease_ttl_seconds`, `active_constitution_hash`, `updated_at`), reversible `upgrade`/`downgrade`.
- **DB-Backed Project Settings API & Enforcement:**
  - Automatically initialize default `ProjectSettings` when `POST /api/spechatch/v1/projects` creates a project (and lazily initialize defaults for pre-existing projects).
  - `GET /api/spechatch/v1/projects/{slug}/settings` (`viewer+`).
  - `PATCH /api/spechatch/v1/projects/{slug}/settings` (`owner` or `superuser` only; `developer`/`maintainer`/`viewer` receive `403`).
  - Enforce `max_lease_ttl_seconds` in `POST .../specs/{spec_id}/claim` (`400 Bad Request` when `ttl_seconds > max_lease_ttl_seconds`).
  - Surface `active_constitution_hash` from `ProjectSettings` in `GET .../context`.
- **Security Hardening (`src/spechatch/settings.py` & `spechatch serve`):**
  - Prevent project-prefixed `SPECHATCH_<PREFIX>_AUTH_ENABLED` from overriding server-level `SPECHATCH_AUTH_ENABLED`.
  - Refuse to start `spechatch serve` on a non-loopback host (anything other than `127.0.0.1`, `localhost`, `::1`) when `SPECHATCH_AUTH_ENABLED=false` unless `--allow-insecure-open-mode` is explicitly passed.
- **Interactive Superuser & Recovery CLI (`spechatch admin`):**
  - `spechatch admin init [--username USER] [--full-name NAME] [--key-name NAME]` runs migrations (`upgrade head`), enforces a one-time lock (exits `1` if a `superuser` already exists in the database), prompts securely via `getpass` for password when needed, creates the `superuser` in `<prefix>users`, and prints a one-time `shk_*` `human` API key.
  - `spechatch admin reset-password <username> [--rotate-key] [--key-name NAME]` updates the user's Argon2id `password_hash`, optionally revokes all existing API keys and mints a fresh one-time `shk_*` key, and writes an `auth_audit_events` record.
  - `spechatch admin transfer-superuser --from <old_user> --to <new_user> [--full-name NAME] [--key-name NAME]` demotes and deactivates `<old_user>`, immediately revokes all their API keys, promotes (or creates) `<new_user>` as `superuser` with a fresh one-time `shk_*` key, and writes an `auth_audit_events` record.
- **Client & README Sync:**
  - Add `get_project_settings()` & `update_project_settings()` to `IncubatorClient` and document `spechatch admin` and `/settings` in `README.md`.

### Out of Scope
- JWT + refresh tokens + TOTP MFA and React Web Board UI (Phase 4).
- Removing `SPECHATCH_ADMIN_USERNAME` / `SPECHATCH_ADMIN_PASSWORD` env bootstrap (kept for automated headless CI/Docker provisioning, while `spechatch admin init` becomes the recommended interactive path).

## 3. Acceptance Criteria (EARS)

- [x] **AC-1:** WHEN a project is created via `POST /api/spechatch/v1/projects`, THE SYSTEM SHALL automatically create a `<prefix>project_settings` row with secure defaults (`enforcement_mode="strict"`, `require_human_approval=true`, `max_lease_ttl_seconds=7200`).
- [x] **AC-2:** WHEN a project `owner` or `superuser` calls `PATCH /api/spechatch/v1/projects/{slug}/settings`, THE SYSTEM SHALL persist the updated settings; WHEN a `developer`, `maintainer`, or `viewer` calls `PATCH .../settings`, THE SYSTEM SHALL reject the request with `403 Forbidden`.
- [x] **AC-3:** WHEN a caller requests `POST .../specs/{spec_id}/claim` with `ttl_seconds` exceeding the project's DB `max_lease_ttl_seconds`, THE SYSTEM SHALL reject the request with `400 Bad Request`.
- [x] **AC-4:** WHEN `SPECHATCH_<PREFIX>_AUTH_ENABLED=false` is set in a `.env` file while server-level `SPECHATCH_AUTH_ENABLED=true`, THE SYSTEM SHALL ignore the prefixed override and keep `auth_enabled=True`.
- [x] **AC-5:** WHEN `spechatch serve --host 0.0.0.0` is invoked with `SPECHATCH_AUTH_ENABLED=false` without `--allow-insecure-open-mode`, THE SYSTEM SHALL exit `1` with a security error before starting uvicorn.
- [x] **AC-6:** WHEN an operator runs `spechatch admin init`, THE SYSTEM SHALL apply migrations, create a `superuser` directly in the database, and print a one-time `shk_*` `human` API key without storing plaintext passwords in `.env`.
- [x] **AC-7:** WHEN Alembic upgrades to `0005_project_settings` and downgrades back to `0004_health_and_webhooks`, THE SYSTEM SHALL succeed cleanly on SQLite and remain PostgreSQL-compatible with custom `SPECHATCH_TABLE_PREFIX`.
- [x] **AC-8:** WHEN an operator runs `spechatch admin reset-password <user> --rotate-key` or `spechatch admin transfer-superuser --from <old> --to <new>`, THE SYSTEM SHALL revoke old API keys (`401`), issue a working new `shk_*` key (`200`), deactivate `<old>` on transfer, and log an `auth_audit_events` entry.

## 4. Edge Cases, Empty States & Error Handling

- **Pre-existing projects without a `project_settings` row:** `GET /settings` and `PATCH /settings` lazily insert default `ProjectSettings` for the project so existing Neon databases upgrade seamlessly.
- **Duplicate username in `spechatch admin init`:** Exit `1` with a clear error (`User '<username>' already exists.`).
- **Password shorter than 8 characters in `spechatch admin init`:** Exit `1` with a clear validation error.
- **`default_lease_ttl_seconds > max_lease_ttl_seconds` in `PATCH /settings`:** Return `400 Bad Request`.

## 5. Clarifications / Open Questions

- None. Directly addresses the pre-Phase-4 security and DB-governance review.
