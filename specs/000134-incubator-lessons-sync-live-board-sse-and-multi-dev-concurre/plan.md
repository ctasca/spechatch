# 000134 — Technical Plan

## 1. Architecture & Modules

- **`src/spechatch/incubator/models.py`:**
  - Add `LessonLedgerRow(SQLModel, table=True)` registered in `_TABLE_MODELS` (`(LessonLedgerRow, "lessons")`).
  - Add Pydantic request/response contracts: `LessonLedgerView`, `SyncLessonItem`, `SyncLessonsRequest`, `SyncLessonsResponse`, `UpsertLessonRequest`.
  - Add `active_lessons: list[LessonLedgerView]` to `ContextResponse`.
- **`src/spechatch/incubator/migrations/versions/0014_lessons_ledger.py`:**
  - Create prefixed `lessons` table (`down_revision = "0013_board_sessions"`) with `project_id` FK (`CASCADE`), unique index on `(project_id, lesson_id)`, and `org_wide` boolean column (`server_default=sa.false()`).
- **`src/spechatch/incubator/routes_ledger.py`:**
  - Add `GET /projects/{slug}/lessons`, `PUT /projects/{slug}/lessons/{lesson_id}`, and `POST /projects/{slug}/lessons/sync` with `IntegrityError` retry + `session.expire_all()` and post-commit `publish_board_event(slug, "lesson.updated"|"lesson.synced", ...)`.
  - Include `active_lessons` in `GET /projects/{slug}/context`.
- **`src/spechatch/incubator/routes_board.py`:**
  - Add `BoardLessonView` and `lessons: list[BoardLessonView]` to `BoardDataResponse`, queried from `LessonLedgerRow`.
- **`src/spechatch/client.py`, `src/spechatch/cli.py`, `src/spechatch/mcp_server.py`:**
  - Add `list_lessons`, `upsert_lesson`, `sync_lessons` to `IncubatorClient`.
  - Sync local lessons during remote `roadmap sync` (graceful 404 fallback for older servers) and merge remote `active_lessons` into `spechatch_context`.

## 2. Data Contracts & Dependencies

- **New dependencies:** None.
- **MCP surface:** Unchanged (11 `full` / 5 `core`).
- **DB portability:** All indexed string columns `<= 64` chars (MySQL `utf8mb4` safe), `DateTime(timezone=True)`, `session.expire_all()` on conflict retry.

## 3. Test Strategy

- `tests/test_incubator_lessons.py`: Migration upgrade/downgrade, RBAC (viewer vs contributor), REST `sync` / `upsert` / `list`, `/board/data` `lessons`, `/context` `active_lessons`, post-commit SSE event emission, and client 404 fallback.
- `tests/test_concurrent_mcp_incubator_simulation.py`: Add concurrent `LL-*` upsert/sync step to the 5-developer simulation worker (SQLite, PostgreSQL 16, MySQL 8.4, MariaDB 11.4) and verify final lesson count, zero duplicates, and Live Board `/board/data` visibility.
