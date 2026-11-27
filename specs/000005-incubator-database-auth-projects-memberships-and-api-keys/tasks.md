# 000005 — Atomic Tasks

- [x] **T1 — Add `[incubator]` & test dependencies via `uv add`:** Install `fastapi`, `uvicorn[standard]`, `sqlmodel`, `alembic`, `psycopg[binary]`, `argon2-cffi` (optional `incubator` extra) and `httpx` (`dev`).
- [x] **T2 — Implement SQLModel models & Alembic migrations:** `alembic.ini`, `migrations/env.py`, `migrations/versions/0001_auth_and_projects.py`, `src/spechatch/incubator/models.py`, and `src/spechatch/incubator/database.py`.
- [x] **T3 — Implement crypto, RBAC permissions, and FastAPI auth dependencies:** `crypto.py`, `permissions.py`, and `dependencies.py` (supporting `shk_*` API keys + `SPECHATCH_AUTH_ENABLED=false` open mode + `AuthAuditEvent`).
- [x] **T4 — Implement FastAPI app factory & auth/project routes:** `routes_auth.py` and `app.py` (`/health`, `/auth/me`, `/users`, `/api-keys`, `/projects`, `/projects/{slug}/members`, `/audit`).
- [x] **T5 — Write migration & API RBAC tests:** `tests/test_incubator_migrations.py` and `tests/test_incubator_auth_and_projects.py`, then verify `make check` and `spechatch test`.
