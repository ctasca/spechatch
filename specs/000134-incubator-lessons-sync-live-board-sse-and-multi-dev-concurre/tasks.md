# 000134 — Atomic Tasks

- [x] **T1 — Add `LessonLedgerRow` model, Pydantic contracts & Alembic migration `0014_lessons_ledger.py`:** Provision prefixed `lessons` table with `org_wide` column and MySQL-safe unique constraint.
- [x] **T2 — Add Incubator REST endpoints, `/context` & `/board/data` lessons, and post-commit SSE events:** Implement `GET /lessons`, `PUT /lessons/{id}`, `POST /lessons/sync` with `IntegrityError` retry and post-commit `lesson.*` SSE publishing.
- [x] **T3 — Wire `IncubatorClient`, `roadmap sync`, and `spechatch_context` remote lessons merge:** Add client methods with graceful 404 fallback and preserve 11/5 MCP tool budgets.
- [x] **T4 — Add `tests/test_incubator_lessons.py` and extend `tests/test_concurrent_mcp_incubator_simulation.py`:** Cover migrations, RBAC, REST, Live Board, SSE, and 5-dev concurrent lesson sync across SQLite/Postgres/MySQL/MariaDB.
- [x] **T5 — Run quality gates & verify `000134`:** Run `make format`, `make lint`, `make typecheck`, `spechatch_security(mode="audit")`, `spechatch_verify(mode="all", strict=True)`, and `spechatch_test_run(remote=True)`.
