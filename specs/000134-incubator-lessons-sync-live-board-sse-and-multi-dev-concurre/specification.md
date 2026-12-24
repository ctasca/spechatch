---
id: '000134'
kind: spec
title: Incubator Lessons Sync, Live Board SSE and Multi-Dev Concurrency
status: done
epic_id: E-0010
depends_on:
  - '000133'
version: 0.123.0
created: 2026-12-24 08:44
updated: '2026-12-24 09:47'
tests:
  required: true
  files:
    - tests/test_incubator_lessons.py
    - tests/test_concurrent_mcp_incubator_simulation.py
---

# 000134 — Incubator Lessons Sync, Live Board SSE and Multi-Dev Concurrency

## 1. Intent & Problem

Child Specs `000132` and `000133` delivered local Git-first `LL-*` lessons memory, 5-locale skills/templates, `ROADMAP.md` summaries, local Live Spec Board rendering, and automatic `error_signature` JUnit matching.

In multi-developer teams using the shared **SpecHatch Incubator** server, teams also need centralized `LL-*` synchronization across branches, RBAC-protected REST endpoints, real-time Live Spec Board updates (`Lessons` tab + post-commit SSE events), and concurrency-safe multi-database testing across SQLite, PostgreSQL, MySQL, and MariaDB.

Child Spec `000134` (Phase 3 — final child of Epic `E-0010`) delivers full Incubator persistence, REST sync, Live Board SSE integration, and 5-developer multi-DB concurrency validation.

## 2. Scope & Non-Goals

### In Scope
- **SQLModel Table & Alembic Migration (`models.py`, `migrations/versions/0014_lessons_ledger.py`):**
  - Add `LessonLedgerRow` (`prefixed_table_name("lessons")`, `UniqueConstraint("project_id", "lesson_id")`) with columns: `id`, `project_id`, `lesson_id` (`<= 64` chars, MySQL `utf8mb4`-safe), `title`, `status`, `severity`, `source_spec`, `scope_json`, `tags_json`, `error_signature`, `promoted_to`, `version`, `authors_json`, `file_path`, `org_wide: bool` (default `False`, forward-compatible schema flag for future org-wide sharing), `created_at`, `updated_at`.
  - Add `0014_lessons_ledger.py` (`down_revision = "0013_board_sessions"`) with clean `upgrade()` and `downgrade()`.
- **Incubator REST Endpoints & Post-Commit SSE (`routes_ledger.py`, `routes_board.py`, `events.py`):**
  - `GET /api/spechatch/v1/projects/{slug}/lessons` (viewer+ RBAC; filters: `status`, `severity`, `tag`).
  - `POST /api/spechatch/v1/projects/{slug}/lessons/sync` (contributor+ RBAC; atomic upsert with optional `prune`, handling concurrent `IntegrityError` races cleanly with rollback/re-query and publishing `lesson.synced` SSE **strictly after** DB commit per `HF-0027`).
  - `PUT /api/spechatch/v1/projects/{slug}/lessons/{lesson_id}` (contributor+ RBAC; single-lesson upsert publishing `lesson.updated` SSE strictly after DB commit).
  - Include `lessons: list[BoardLessonView]` in Incubator's `GET /api/spechatch/v1/projects/{slug}/board/data` so the remote Live Spec Board **Lessons** tab populates live.
  - Include `active_lessons` in Incubator's `GET /api/spechatch/v1/projects/{slug}/context` response.
- **Client & Sync Wiring (`client.py`, `cli.py`, `mcp_server.py`):**
  - Add `IncubatorClient.list_lessons()`, `upsert_lesson()`, and `sync_lessons()`.
  - Wire optional remote sync into `spechatch roadmap sync --remote` / `spechatch_roadmap_sync` (auto-syncing local `specs/lessons/LL-*.md` alongside specs & decisions) and merge remote `active_lessons` in `spechatch_context` (still **11 `full` / 5 `core`** MCP tools).
- **Multi-Developer Concurrency (`tests/test_incubator_lessons.py`, `tests/test_concurrent_mcp_incubator_simulation.py`):**
  - Unit & integration tests for migration, RBAC, REST CRUD/sync, Live Board `/board/data` `lessons`, and post-commit SSE emission.
  - Extend `tests/test_concurrent_mcp_incubator_simulation.py` so the 5-dev concurrent simulation (SQLite, PostgreSQL 16, MySQL 8.4, MariaDB 11.4) also exercises concurrent `LL-*` lesson upserts/syncs, `board/data` lesson visibility, and SSE `lesson.*` events with zero duplicate IDs or lost updates.

### Out of Scope
- Cross-project org-wide lesson sharing UI/endpoints (schema column `org_wide` is provisioned for forward compatibility only).
- Adding any new MCP tool beyond the 11 `full` / 5 `core` budget.

## 3. Acceptance Criteria

- [x] **AC-1:** **GIVEN** the Incubator database with `0014_lessons_ledger` applied, **WHEN** `alembic upgrade head` and `downgrade` execute (or `init_db()` runs), **THEN** the prefixed `lessons` table is created with `UniqueConstraint(project_id, lesson_id)`, MySQL `utf8mb4`-safe index lengths, and `org_wide` column.
- [x] **AC-2:** **GIVEN** an authenticated Incubator project, **WHEN** contributors call `POST .../lessons/sync`, `PUT .../lessons/{lesson_id}`, and viewers call `GET .../lessons`, `GET .../context`, and `GET .../board/data`, **THEN** RBAC is enforced, lessons are persisted and returned accurately, and `lesson.synced` / `lesson.updated` SSE events are published strictly *after* DB commit.
- [x] **AC-3:** **GIVEN** local `LL-*` files and `auto_sync=on`, **WHEN** `spechatch_roadmap_sync` or `spechatch_context(remote=True)` executes, **THEN** local lessons sync to Incubator and remote `active_lessons` merge cleanly into `spechatch_context` without exceeding the 11/5 MCP tool & schema budgets.
- [x] **AC-4:** **GIVEN** 5 concurrent developers syncing and updating `LL-*` lessons alongside specs and test runs against SQLite, PostgreSQL, MySQL, and MariaDB, **WHEN** `tests/test_incubator_lessons.py` and `tests/test_concurrent_mcp_incubator_simulation.py` execute, **THEN** all operations succeed with zero duplicate IDs, zero lost updates, and consistent Live Board & SSE state.
- [x] **AC-5:** **GIVEN** all changes implemented for `000134`, **WHEN** `make lint`, `make typecheck`, `spechatch_security(mode="audit")`, and `spechatch_test_run(remote=True)` execute, **THEN** all checks pass with zero errors and `000134` tests are attributed cleanly.

## 4. Edge Cases, Empty States & Error Handling

- **Concurrent upsert race on `(project_id, lesson_id)`:** Catch `IntegrityError` inside the upsert loop, rollback, `session.expire_all()`, and update the existing row cleanly (preventing MySQL `REPEATABLE READ` stale reads and duplicate-key 500s).
- **Backward compatibility with older Incubator servers:** If `IncubatorClient.sync_lessons()` hits `404` on an older Incubator instance, `auto_sync` logs a non-fatal warning and continues without failing `roadmap sync`.
- **SSE ordering (`HF-0027`):** Always call `publish_board_event(...)` *after* `session.commit()` returns so SSE listeners immediately see committed lessons on `/board/data`.

## 5. Clarifications / Open Questions

- None. Resolved in `BS-0006` / `E-0010`.
