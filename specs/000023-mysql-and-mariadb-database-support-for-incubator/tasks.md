# 000023 — Atomic Tasks

- [x] **T1 — Add `[mysql]` optional extra & URL normalization:** Add `mysql` optional dependencies (`pymysql`, `cryptography`) to `pyproject.toml` and update `normalize_database_url()` / `get_db_engine()` in `src/spechatch/incubator/database.py`.
- [x] **T2 — Make Alembic environment & migrations (`0003`–`0005`) MySQL-safe:** Restrict `render_as_batch` to SQLite in `migrations/env.py` and guard `sa.Text()` `server_default` clauses for MySQL/MariaDB in `0003`, `0004`, and `0005`.
- [x] **T3 — Tests & docs:** Add `tests/test_mysql_support.py` (URL normalization, full MySQL DDL compilation, offline Alembic `0001`–`0005` MySQL SQL verification, missing driver hint), update `.env.example` and `README.md`, and verify.
