---
id: E-0001
kind: epic
title: Multi-Project Incubator Server, Auth, and Local Secrets
status: done
version: 0.8.0
authors:
  - carlo.tasca
created: "2026-11-27 15:18"
updated: "2026-11-27 16:51"
tests:
  required: true
  pytest:
    - tests/test_incubator_auth_and_projects.py
    - tests/test_incubator_ledger.py
    - tests/test_incubator_coordination.py
    - tests/test_cli_coordination_and_sync.py
---

# E-0001 — Multi-Project Incubator Server, Auth, and Local Secrets

## 1. Goal

Deliver `spechatch`'s Phase 2 **Multi-Project Incubator Server** so a single company deployment (or local Docker container) can serve many repositories with developer identity, project-level RBAC, revocable per-developer/per-agent API keys, SQLModel + Alembic PostgreSQL persistence, atomic ID allocation, soft leases, human checkpoints, living spec revisions, Epics DAG, and real-time SSE notifications.

## 2. Scope & Child Spec Breakdown

1. **Spec `000004` — Local Secret Management CLI & Multi-Env Settings:** `spechatch secret put|edit|get|list|delete` managing `~/.config/spechatch/.env` (global default, `chmod 0600`) and `.spechatch/.env` (`--local`, `chmod 0600`, `.gitignore` guard), loaded natively by `SpechatchSettings`.
2. **Spec `000005` — Incubator Database (SQLModel + Alembic), Users, Projects, Memberships & API Keys:** PostgreSQL-first + SQLite dev/test migrations (`SPECHATCH_TABLE_PREFIX`, `render_as_batch=True`), `users`, `projects`, `project_memberships` (`owner | maintainer | developer | viewer`), `api_keys` (`shk_*`, SHA-256 hash, `actor_type: human | agent | ci`), `auth_audit_events`, and `SPECHATCH_AUTH_ENABLED=false` local open mode.
3. **Spec `000006` — Incubator Core Ledger API, Atomic IDs, Client & Docker:** `POST /ids` (atomic + `Idempotency-Key`), `GET/POST /roadmap`, `POST /specs/{id}/tests` (bound to `content_hash`), `POST /specs/{id}/abandon`, `spechatch serve`, `spechatch bootstrap`, stdlib `client.py`, stateless `Dockerfile`, and `docker-compose.yml` (`postgres:17`).
4. **Spec `000007` — Human Checkpoints, Living Revisions, Soft Leases, Epics DAG, Context & SSE:** `POST /specs/{id}/approvals` (`human`-only enforcement), `POST /specs/{id}/revise` (Change Deltas), `POST /specs/{id}/claim` (TTL leases), `GET /epics/{id}` & `/epics/{id}/next`, `GET /context` (injecting `constitution.md`), `GET /events` (typed SSE), and `spechatch sync` offline draft reconciliation.

### Out of Scope
- JWT + refresh tokens + TOTP MFA and React Web Board (Phase 4).
- Git pre-commit hooks (`spechatch install-hooks`, `spechatch verify --staged`) and JUnit CI ingestion (Phase 3).

## 3. Shared Architecture & Contracts

- **Persistence:** SQLModel + Alembic migrations only (zero `create_all()` in production); all table names prefixed via `SPECHATCH_TABLE_PREFIX` (default `spechatch_`).
- **API Key Format:** `shk_<random>` passed via `Authorization: Bearer shk_...`; stored only as SHA-256 `key_hash` + `key_prefix`; carries `actor_type` (`human` | `agent` | `ci`).
- **RBAC Roles:** Global `superuser` | `member`; project-scoped `owner` | `maintainer` | `developer` | `viewer`.
- **Secret Precedence (CLI):** Process env vars > repo-local `.spechatch/.env` > repo `.env` > global `~/.config/spechatch/.env`.

## 4. Integration Acceptance Criteria

- [x] **IAC-1:** WHEN a superuser creates a project, assigns a developer, and issues a `human` API key, THE SYSTEM SHALL allow the developer to store that key via `spechatch secret put`, allocate atomic IDs, record test results, and approve checkpoints for that project while denying access to unassigned projects (`403`).
- [x] **IAC-2:** WHEN an `agent` or `ci` API key attempts to sign off a human-gated checkpoint (`POST /specs/{id}/approvals`), THE SYSTEM SHALL reject the request with `403 Forbidden`.
- [x] **IAC-3:** WHEN `SPECHATCH_AUTH_ENABLED=false` is set for solo local Docker usage, THE SYSTEM SHALL run all incubator endpoints cleanly with zero auth friction.
