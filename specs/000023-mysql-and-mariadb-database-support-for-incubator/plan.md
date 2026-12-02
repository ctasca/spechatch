# 000023 — Technical Plan

## 1. Architecture & Modules

- **`pyproject.toml`**:
  - Add `[project.optional-dependencies] mysql = ["pymysql>=1.1.0", "cryptography>=43.0.0"]`.
- **`src/spechatch/incubator/database.py`**:
  - Update `normalize_database_url()`:
    - `mysql://...` → `mysql+pymysql://...`
    - `mariadb://...` → `mysql+pymysql://...`
  - In `get_db_engine()`: if normalized URL starts with `mysql+pymysql://` and `pymysql` is missing, raise an actionable `ImportError` pointing to `uv sync --extra incubator --extra mysql` / `pip install 'spechatch[incubator,mysql]'`.
- **`migrations/env.py`**:
  - In `run_migrations_offline()`: detect SQLite via `url.startswith("sqlite")` and set `render_as_batch=url.startswith("sqlite")`.
  - In `run_migrations_online()`: set `render_as_batch=(connection.dialect.name == "sqlite")`.
- **`migrations/versions/0003_coordination_and_events.py`**, **`0004_health_and_webhooks.py`**, **`0005_project_settings.py`**:
  - Helper check `_is_mysql() -> bool`: `op.get_context().dialect.name in ("mysql", "mariadb")` (works in both online AND offline `--sql` mode!).
  - Omit `server_default` on `sa.Text()` columns when `_is_mysql()` is `True`:
    - `0003`: `depends_on_json` (add nullable on MySQL → `UPDATE ... SET depends_on_json = '[]' WHERE depends_on_json IS NULL` → `alter_column(..., existing_type=sa.Text(), nullable=False)`), plus `delta_added_json`, `delta_modified_json`, `delta_removed_json`.
    - `0004`: `events_json`.
    - `0005`: `human_approval_phases_json`.
- **`.env.example` & `README.md`**:
  - Document `mysql://` / `mariadb://` URLs and `[mysql]` extra installation.

## 2. Data Contracts & Dependencies

- Optional extra `[mysql]`: `pymysql>=1.1.0`, `cryptography>=43.0.0`.
- `SPECHATCH_DATABASE_URL` now supports PostgreSQL/Neon (`postgres://`, `postgresql://`), MySQL/MariaDB (`mysql://`, `mariadb://`), and SQLite (`sqlite:///...`).

## 3. Test Strategy

- `tests/test_mysql_support.py`:
  - `normalize_database_url` for `mysql://`, `mariadb://`, `mysql+pymysql://`, `postgres://`, `sqlite:///`.
  - Compile every `SQLModel.metadata.sorted_tables` table against `sqlalchemy.dialects.mysql.dialect()` and assert valid DDL.
  - Run Alembic `command.upgrade(cfg, "head", sql=True)` against `mysql+pymysql://user:pass@localhost:3306/spechatch` and assert:
    - Zero exceptions,
    - Contains `CREATE TABLE` for all tables across `0001`–`0005`,
    - Contains zero `_alembic_tmp_` batch tables,
    - Contains zero `TEXT NOT NULL DEFAULT` / `TEXT DEFAULT` clauses.
  - Verify actionable `ImportError` when `pymysql` is unavailable.
- `tests/test_incubator_migrations.py`:
  - Existing SQLite upgrade/downgrade round-trip tests pass unchanged.
