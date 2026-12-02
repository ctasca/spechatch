---
id: "000005"
kind: spec
title: Incubator Database, Auth, Projects, Memberships, and API Keys
status: done
epic_id: E-0001
version: "0.6.0"
depends_on:
  - "000004"
authors:
  - carlo.tasca
created: "2026-11-27 15:35"
updated: "2026-11-27 15:41"
tests:
  required: true
  pytest:
    - tests/test_incubator_migrations.py
    - tests/test_incubator_auth_and_projects.py
---

# 000005 — Incubator Database, Auth, Projects, Memberships, and API Keys

## 1. Intent & Problem

A single company `spechatch` incubator instance must safely serve many repositories and developers simultaneously. Before adding atomic ID counters and roadmap ledger endpoints (Spec `000006`), the server needs a solid persistence foundation (**SQLModel + Alembic**, PostgreSQL-first with SQLite dev/test parity) and multi-project authentication & authorization:

- **Users & Projects:** Superusers create projects and assign developers with project-level roles (`owner`, `maintainer`, `developer`, `viewer`).
- **Per-Developer & Per-Agent API Keys:** Each developer, AI agent, or CI pipeline authenticates with its own revocable `shk_*` API key carrying an `actor_type` (`human` | `agent` | `ci`), hashed with SHA-256 at rest.
- **Zero-Friction Local Solo Mode:** When `SPECHATCH_AUTH_ENABLED=false`, the same FastAPI server runs in local open mode for single-developer Docker usage.

## 2. Scope & Non-Goals

### In Scope
- `[incubator]` optional dependency group in `pyproject.toml` (`fastapi`, `uvicorn[standard]`, `sqlmodel`, `alembic`, `psycopg[binary]`, `argon2-cffi`) and `httpx` in `dev` for FastAPI `TestClient`.
- SQLModel + Alembic setup (`alembic.ini`, `migrations/env.py`, `migrations/versions/0001_auth_and_projects.py`) honoring `SPECHATCH_TABLE_PREFIX` (default `spechatch_`) and `render_as_batch=True` for PostgreSQL + SQLite parity.
- SQLModel tables: `users`, `api_keys`, `projects`, `project_memberships`, `auth_audit_events`.
- Crypto & RBAC utilities (`crypto.py`, `permissions.py`, `dependencies.py`): Argon2id password hashing, SHA-256 hashed `shk_*` API keys with constant-time comparison, `Principal` resolution (`api_key` or `anonymous` open mode), project membership role enforcement, and `AuthAuditEvent` recording.
- FastAPI app factory (`src/spechatch/incubator/app.py`) + auth/project management routes (`routes_auth.py`):
  - `GET /api/spechatch/v1/health`
  - `GET /api/spechatch/v1/auth/me`
  - `POST/GET /api/spechatch/v1/users`
  - `POST/GET /api/spechatch/v1/users/{user_id}/api-keys` & `DELETE /api/spechatch/v1/api-keys/{key_id}`
  - `POST/GET /api/spechatch/v1/projects`
  - `POST/GET/DELETE /api/spechatch/v1/projects/{slug}/members`
  - `GET /api/spechatch/v1/audit`
- Bootstrap helper (`bootstrap_superuser`) creating an initial superuser + API key from `SpechatchSettings` when configured.

### Out of Scope
- Spec counters, roadmap ledger, tests, and Docker compose (Spec `000006`).
- Checkpoints, soft leases, Epics DAG, `/context`, and SSE (Spec `000007`).
- JWT login, refresh tokens, TOTP MFA, and Web UI (Phase 4).

## 3. Acceptance Criteria (EARS)

- [x] **AC-1 (Alembic Migrations & Prefix):** WHEN `run_migrations("head")` executes against a fresh SQLite or PostgreSQL database, THE SYSTEM SHALL create all 5 prefixed tables (`{prefix}users`, `{prefix}api_keys`, `{prefix}projects`, `{prefix}project_memberships`, `{prefix}auth_audit_events`) and `{prefix}alembic_version` without calling `SQLModel.metadata.create_all()`.
- [x] **AC-2 (API Key Security):** WHEN a new API key is created via `POST /api/spechatch/v1/users/{user_id}/api-keys`, THE SYSTEM SHALL return the plaintext `shk_*` key exactly once in the creation response, store only its SHA-256 `key_hash` and `key_prefix` in the database, and reject revoked or expired keys with `401 Unauthorized`.
- [x] **AC-3 (Auth Enforcement & Open Mode):** WHEN `SPECHATCH_AUTH_ENABLED=true`, THE SYSTEM SHALL require a valid `Authorization: Bearer shk_...` header on all protected endpoints (returning `401` if missing/invalid); AND WHEN `SPECHATCH_AUTH_ENABLED=false`, THE SYSTEM SHALL resolve callers to an `anonymous` principal with local dev access.
- [x] **AC-4 (Multi-Project RBAC Isolation):** WHEN a `developer` is assigned to project `alpha` but not `beta`, THE SYSTEM SHALL include `alpha` and exclude `beta` from `GET /api/spechatch/v1/projects`, allow access to `alpha`, and return `403 Forbidden` when accessing `beta` or attempting superuser/owner-only mutations.
- [x] **AC-5 (Project Membership Management):** WHEN a `superuser` or project `owner`/`maintainer` assigns or removes a user on `POST/DELETE /api/spechatch/v1/projects/{slug}/members`, THE SYSTEM SHALL enforce valid roles (`owner`, `maintainer`, `developer`, `viewer`), prevent duplicate `(project_id, user_id)` rows, and record an `AuthAuditEvent`.
- [x] **AC-6 (`actor_type` Propagation):** WHEN a caller authenticates with an API key created with `actor_type="agent"` or `actor_type="ci"`, THE SYSTEM SHALL expose that `actor_type` on `Principal` and `GET /api/spechatch/v1/auth/me` so downstream endpoints can enforce human-only approvals.
- [x] **AC-7 (Audit Trail):** WHEN sensitive mutations (user creation, API key creation/revocation, project creation, membership changes) succeed, THE SYSTEM SHALL persist an `AuthAuditEvent` queryable by superusers via `GET /api/spechatch/v1/audit`.

## 4. Edge Cases, Empty States & Error Handling

- **Duplicate username or project slug:** Returns `409 Conflict` with clear message.
- **Inactive user (`is_active=False`):** Any valid API key belonging to an inactive user returns `401 Unauthorized`.
- **Revoking an already-revoked or unknown key:** Returns `404 Not Found`.
- **Missing `[incubator]` extra on core CLI:** Core CLI commands (`init`, `new`, `test`, `roadmap`, `secret`) remain importable without `[incubator]` packages installed.

## 5. Clarifications / Open Questions

- None — SQLModel + Alembic, `SPECHATCH_TABLE_PREFIX`, `shk_*` API keys with `actor_type`, and `SPECHATCH_AUTH_ENABLED=false` open mode are all aligned with `E-0001`.
