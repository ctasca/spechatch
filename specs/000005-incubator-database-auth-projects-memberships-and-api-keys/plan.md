# 000005 — Technical Plan

## 1. Architecture & Modules

```text
alembic.ini
migrations/
├── env.py                               # SQLModel + SPECHATCH_TABLE_PREFIX + render_as_batch=True
├── script.py.mako
└── versions/
    └── 0001_auth_and_projects.py        # users, api_keys, projects, project_memberships, auth_audit_events
src/spechatch/
├── settings.py                          # Add default sqlite fallback URL & admin bootstrap settings
└── incubator/
    ├── __init__.py
    ├── database.py                      # Cached engine, SQLite WAL, get_session(), run_migrations()
    ├── models.py                        # SQLModel tables + apply_model_table_prefix() + Pydantic I/O schemas
    ├── crypto.py                        # Argon2id hashing, SHA-256 API key hashing, `shk_*` generator, new_id()
    ├── permissions.py                   # Global scopes + project role hierarchy (viewer < developer < maintainer < owner)
    ├── dependencies.py                  # Principal, API key & open-mode resolution, require_scopes, require_project_role, audit logger
    ├── routes_auth.py                   # /health, /auth/me, /users, /api-keys, /projects, /projects/{slug}/members, /audit
    └── app.py                           # FastAPI app factory (`create_app()`)
```

## 2. Dependencies (`pyproject.toml`)
- `[project.optional-dependencies] incubator`: `fastapi`, `uvicorn[standard]`, `sqlmodel`, `alembic`, `psycopg[binary]`, `argon2-cffi`.
- `[dependency-groups] dev`: add `httpx` (for FastAPI `TestClient`).

## 3. Data & Security Contracts
- **API Key Format:** `shk_<32 urlsafe chars>`; `key_prefix = raw_key[:12]`; `key_hash = sha256(raw_key)`.
- **Role Hierarchy:**
  - Global: `superuser` (all global + all project permissions) | `member` (scoped to assigned projects).
  - Project: `viewer` (1) < `developer` (2) < `maintainer` (3) < `owner` (4).
- **Table Prefix:** `prefixed_table_name(base)` reads `get_settings().table_prefix` (default `spechatch_`), applied consistently in both SQLModel models and Alembic migrations.

## 4. Test Strategy
- `tests/test_incubator_migrations.py`: Alembic `upgrade("head")` + `downgrade("base")` round-trip on SQLite with default and custom `SPECHATCH_TABLE_PREFIX`.
- `tests/test_incubator_auth_and_projects.py`: FastAPI `TestClient` tests covering health, superuser bootstrap, user creation, API key create/mask/revoke/expiry, `actor_type` (`human` vs `agent`), project creation, membership assignment/removal, cross-project `403` isolation, open mode (`SPECHATCH_AUTH_ENABLED=false`), and audit log verification.
