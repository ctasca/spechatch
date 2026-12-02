---
id: "000006"
kind: spec
title: Incubator Core Ledger API, Atomic IDs, Client, Serve, and Neon Dockerfile
status: done
epic_id: E-0001
version: "0.7.0"
depends_on:
  - "000005"
authors:
  - carlo.tasca
created: "2026-11-27 16:12"
updated: "2026-11-27 16:22"
tests:
  required: true
  pytest:
    - tests/test_incubator_ledger.py
    - tests/test_client_and_cli_incubator.py
    - tests/test_incubator_migrations.py
---

# 000006 — Incubator Core Ledger API, Atomic IDs, Client, Serve, and Neon Dockerfile

## 1. Intent & Problem

With multi-project auth, RBAC, and SQLModel + Alembic migrations in place (Spec `000005`), the incubator now needs its core Spec-Driven Development ledger endpoints, atomic race-free ID allocation, a zero-dependency CLI HTTP client, `spechatch serve` / `spechatch bootstrap` commands, and a stateless `Dockerfile` designed for **Neon PostgreSQL** (no local Postgres container).

## 2. Scope & Non-Goals

### In Scope
- **Neon PostgreSQL Engine Support (`database.py`):**
  - Automatic URL normalization (`postgres://` and `postgresql://` → `postgresql+psycopg://` when no driver is specified).
  - `pool_pre_ping=True` and `pool_recycle=300` on PostgreSQL engines for Neon serverless scale-to-zero resilience.
- **Alembic Migration `0002_ledger_and_counters.py` & SQLModel Tables (`models.py`):**
  - `SpecCounter` (`spec_counters`): per-project, per-counter atomic sequence state (`prefix`, `next_value`, `pad`, `step`).
  - `IdempotencyRecord` (`idempotency_records`): per-project `Idempotency-Key` deduplication for `POST /ids`.
  - `SpecLedgerRow` (`spec_ledger`): per-project live spec roadmap rows (`spec_id`, `kind`, `title`, `status`, `epic_id`, `version`, `owner`, `content_hash`, `tasks_done`, `tasks_total`, `test_status`, `test_content_hash`, `abandoned_at`).
  - `SpecTestRun` (`spec_test_runs`): recorded test run history bound to `content_hash` and optional `commit_sha`.
- **Multi-Project Ledger REST API (`routes_ledger.py`, scoped by `project` + RBAC):**
  - `POST /api/spechatch/v1/projects/{slug}/ids` (requires `developer` role + `Idempotency-Key` header; atomic ID allocation, never reuses IDs).
  - `POST /api/spechatch/v1/projects/{slug}/roadmap` (requires `developer` role; upserts `SpecLedgerRow`).
  - `GET /api/spechatch/v1/projects/{slug}/roadmap` (requires `viewer` role; lists project roadmap rows).
  - `POST /api/spechatch/v1/projects/{slug}/specs/{spec_id}/tests` (requires `developer` role; records `SpecTestRun` bound to `content_hash`).
  - `POST /api/spechatch/v1/projects/{slug}/specs/{spec_id}/abandon` (requires `developer` role; marks spec `abandoned` without reusing its ID).
  - `POST /api/spechatch/v1/projects/{slug}/bootstrap` (requires `maintainer` role; idempotently seeds counters and ledger rows from existing repo specs).
- **Stdlib HTTP Client (`src/spechatch/client.py`) & CLI (`cli.py`):**
  - `IncubatorClient` using stdlib `urllib.request`, automatically loading `SPECHATCH_<SECRET_PREFIX>_*` (falling back to `SPECHATCH_*`) via `load_settings()`.
  - `spechatch serve [--host 127.0.0.1] [--port 8787] [--reload]`.
  - `spechatch bootstrap` (discovers local `specs/` and seeds counters + ledger rows on the incubator).
  - `spechatch new ... --remote` (allocates ID atomically from incubator with `Idempotency-Key` and upserts the initial roadmap row).
- **Stateless Non-Root `Dockerfile`:** Connects directly to external Neon PostgreSQL via `SPECHATCH_DATABASE_URL` (no local Postgres Docker service).

### Out of Scope
- Soft advisory leases (`claim`), human checkpoint approvals (`approve`), living revisions (`revise`), Epics DAG (`/epics/{id}/next`), `/context`, SSE `/events`, and offline `DRAFT-` reconciliation (`spechatch sync`) — all in Spec `000007`.

## 3. Acceptance Criteria (EARS)

- [x] **AC-1 (Neon URL & Pool Config):** WHEN `normalize_database_url()` receives a `postgres://...` or `postgresql://...` URL, THE SYSTEM SHALL normalize it to `postgresql+psycopg://...` while preserving query parameters (e.g. `?sslmode=require`), and configure `pool_pre_ping=True` and `pool_recycle=300` for PostgreSQL engines.
- [x] **AC-2 (Alembic Migration `0002`):** WHEN `run_migrations("head")` executes, THE SYSTEM SHALL create all 4 new prefixed ledger tables (`spec_counters`, `idempotency_records`, `spec_ledger`, `spec_test_runs`) and cleanly support `downgrade("base")`.
- [x] **AC-3 (Atomic & Idempotent ID Allocation):** WHEN `POST /api/spechatch/v1/projects/{slug}/ids` is called concurrently or retried with the same `Idempotency-Key`, THE SYSTEM SHALL return the exact same ID for duplicate keys and strictly monotonic, unique IDs for distinct keys across threads.
- [x] **AC-4 (Roadmap Ledger, Test Recording & Abandon):** WHEN a `developer` upserts a roadmap row, records a test run with `content_hash`, or abandons a spec, THE SYSTEM SHALL persist the state, reflect it in `GET /roadmap`, and never reuse an abandoned spec's ID.
- [x] **AC-5 (Project RBAC Enforcement):** WHEN a `viewer` attempts `POST /ids`, `POST /roadmap`, `POST /tests`, or `POST /abandon`, THE SYSTEM SHALL return `403 Forbidden`; AND WHEN a `developer` accesses an unassigned project, THE SYSTEM SHALL return `403 Forbidden`.
- [x] **AC-6 (Bootstrap Seeding):** WHEN `POST /projects/{slug}/bootstrap` (or `spechatch bootstrap`) runs on a repo with existing specs (e.g. `000001`–`000005`, `E-0001`, `BUG-0001`, `HF-0001`), THE SYSTEM SHALL advance each counter past the highest existing ID so the next `POST /ids` allocates `000006`, `E-0002`, `BUG-0002`, `HF-0002` without collisions.
- [x] **AC-7 (Stdlib Client, `serve`, and `Dockerfile`):** WHEN `IncubatorClient` calls the incubator API using `load_settings(secret_prefix=...)`, THE SYSTEM SHALL send `Authorization: Bearer <key>` and `Idempotency-Key`, and the repository SHALL include a stateless non-root `Dockerfile` running `spechatch serve`.

## 4. Edge Cases, Empty States & Error Handling

- **Missing `Idempotency-Key` header on `POST /ids`:** Returns `400 Bad Request` with a clear message.
- **Unreachable incubator on `spechatch new --remote` or `spechatch bootstrap`:** Exits with status `1` and prints an actionable connection error (suggesting `--offline` for `new`).
- **Missing `[incubator]` extra on `spechatch serve`:** Prints a clear message instructing `uv sync --extra incubator` and exits with status `1`.
- **Abandoning an unknown spec ID:** Returns `404 Not Found`.

## 5. Clarifications / Open Questions

- Resolved: Neon PostgreSQL is the primary external database; no local `postgres` Docker Compose service is added.
