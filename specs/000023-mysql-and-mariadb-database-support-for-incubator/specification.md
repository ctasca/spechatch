---
id: '000023'
kind: spec
title: MySQL and MariaDB Database Support for Incubator
status: done
version: 0.22.0
authors:
- ctasca
created: '2026-11-30 13:16'
updated: '2026-11-30 13:26'
files:
  - pyproject.toml
  - src/spechatch/incubator/database.py
  - migrations/env.py
  - migrations/versions/0003_coordination_and_events.py
  - migrations/versions/0004_health_and_webhooks.py
  - migrations/versions/0005_project_settings.py
  - .env.example
  - README.md
tests:
  required: true
  files:
    - tests/test_mysql_support.py
    - tests/test_incubator_migrations.py
    - tests/test_readme_docs.py
---

# 000023 — MySQL and MariaDB Database Support for Incubator

## 1. Intent & Problem

Currently, the `spechatch` Incubator database layer supports PostgreSQL (including Neon) and SQLite, but attempting to run against MySQL or MariaDB fails for three concrete reasons:
1. `normalize_database_url()` only normalizes `postgres://` / `postgresql://` and does not map `mysql://` or `mariadb://` to a pure-Python SQLAlchemy driver (`mysql+pymysql://`).
2. Alembic migrations `0003`, `0004`, and `0005` define literal `server_default` values on `sa.Text()` columns (which MySQL rejects with Error 1101: `BLOB, TEXT, GEOMETRY or JSON column can't have a default value`).
3. `migrations/env.py` unconditionally sets `render_as_batch=True` (needed only for SQLite), which causes unnecessary table-recreation DDL on MySQL/MariaDB that can conflict with foreign keys.

This specification delivers Phase 5c from `spechatch-incubator-blueprint.md`: first-class MySQL 8+ and MariaDB support via an optional `[mysql]` extra (`pymysql`, `cryptography`), URL normalization, MySQL-safe Alembic migrations (`0001`–`0005`), and automated MySQL DDL compilation tests.

## 2. Scope & Non-Goals

### In Scope
- **Optional `[mysql]` extra in `pyproject.toml`:**
  - `mysql = ["pymysql>=1.1.0", "cryptography>=43.0.0"]` (pure Python, zero native compilation, supports MySQL 8 `caching_sha2_password` and TLS).
- **URL normalization & engine configuration (`src/spechatch/incubator/database.py`):**
  - `normalize_database_url()` maps `mysql://` and `mariadb://` → `mysql+pymysql://` while preserving explicit SQLAlchemy drivers (e.g. `mysql+pymysql://`, `mysql+mysqldb://`, `mariadb+pymysql://`) and query parameters (`charset=utf8mb4`, SSL params).
  - Non-SQLite engines (PostgreSQL and MySQL/MariaDB) continue to enable `pool_pre_ping=True` and `pool_recycle=300` for resilient connection pooling.
  - Helpful `RuntimeError` / `ImportError` guidance if a user configures a `mysql://` / `mariadb://` URL without `[mysql]` installed (`uv sync --extra incubator --extra mysql` or `pip install 'spechatch[incubator,mysql]'`).
- **MySQL-safe Alembic environment & migrations:**
  - `migrations/env.py`: enable `render_as_batch` only for SQLite (`dialect == "sqlite"`), using native `ALTER TABLE` on PostgreSQL and MySQL/MariaDB.
  - `migrations/versions/0003_coordination_and_events.py`, `0004_health_and_webhooks.py`, and `0005_project_settings.py`: omit `server_default` on `sa.Text()` columns when running under `mysql` / `mariadb` dialects (using nullable add → backfill `UPDATE` → `alter_column(existing_type=sa.Text(), nullable=False)` for `0003`'s `depends_on_json`), while preserving exact existing behavior on SQLite and PostgreSQL.
- **Automated MySQL DDL verification (`tests/test_mysql_support.py`):**
  - URL normalization tests (`mysql://`, `mariadb://`, explicit `mysql+pymysql://`, query params).
  - Full SQLModel metadata DDL compilation against SQLAlchemy's `mysql.dialect()` verifying zero `CompileError` (every `VARCHAR` has explicit length, no invalid indexes).
  - Full Alembic offline SQL generation (`alembic upgrade head --sql` with `mysql+pymysql://`) verifying all 5 migrations (`0001`–`0005`) compile cleanly with zero `TEXT ... DEFAULT` clauses.
  - Existing SQLite migration upgrade/downgrade tests continue to pass untouched.
- **Documentation:** Update `.env.example` and `README.md` with MySQL/MariaDB URL format and `[mysql]` extra installation instructions.

### Out of Scope
- Requiring a live MySQL server during CI/pytest (offline MySQL dialect DDL compilation + unit tests run deterministically in any sandbox/CI without Docker/MySQL daemon).
- Oracle / MSSQL dialects.

## 3. Acceptance Criteria (EARS)

- [x] **AC-1:** WHEN `normalize_database_url()` receives a `mysql://...` or `mariadb://...` URL, THE SYSTEM SHALL normalize it to `mysql+pymysql://...` while preserving credentials, host, port, database name, and query parameters (and leaving explicit `mysql+<driver>://` URLs unchanged).
- [x] **AC-2:** WHEN all SQLModel tables in `src/spechatch/incubator/models.py` are compiled with SQLAlchemy's MySQL dialect, THE SYSTEM SHALL produce valid MySQL DDL with explicit `VARCHAR(n)` lengths and zero compilation errors.
- [x] **AC-3:** WHEN Alembic migrations `0001` through `0005` are compiled in offline SQL mode targeting `mysql+pymysql://`, THE SYSTEM SHALL succeed without error, emit native `ALTER TABLE` statements (no SQLite batch `_alembic_tmp_` tables), and emit zero `TEXT ... DEFAULT` clauses.
- [x] **AC-4:** WHEN `get_db_engine()` is called with a `mysql://` or `mariadb://` URL and `pymysql` is not installed, THE SYSTEM SHALL raise an actionable `ImportError` instructing the user to install `spechatch[incubator,mysql]`.
- [x] **AC-5:** WHEN SQLite and PostgreSQL migrations and tests run, THE SYSTEM SHALL remain 100% backward-compatible with zero regressions.

## 4. Edge Cases, Empty States & Error Handling

- **Explicit driver URLs** (`mysql+pymysql://`, `mysql+asyncmy://`, `mariadb+mariadbconnector://`): Must NOT be double-prefixed or rewritten.
- **MySQL 8 `caching_sha2_password` auth:** Including `cryptography` in the `[mysql]` extra ensures `pymysql` authenticates against default MySQL 8+ servers without `RuntimeError: 'cryptography' package is required`.
- **SQLite batch mode preserved:** `render_as_batch=(dialect == "sqlite")` ensures SQLite `ALTER TABLE` migrations still work identically.

## 5. Clarifications / Open Questions

- Note: Adding the optional `[mysql]` dependencies (`uv add --optional mysql pymysql cryptography`) will be confirmed with the user before running `uv add` per repo rules (`always-uv-add.md`).
