# 000006 — Atomic Tasks

- [x] **T1 — Add Neon URL normalization & pool config in `src/spechatch/incubator/database.py`:** Normalize `postgres://`/`postgresql://` → `postgresql+psycopg://` and enable `pool_pre_ping=True`, `pool_recycle=300` for PostgreSQL.
- [x] **T2 — Add ledger SQLModel tables & Alembic migration `0002_ledger_and_counters.py`:** `SpecCounter`, `IdempotencyRecord`, `SpecLedgerRow`, `SpecTestRun` + Pydantic schemas in `models.py`.
- [x] **T3 — Implement `src/spechatch/incubator/routes_ledger.py` & wire into `app.py`:** Atomic `POST /ids` (with `Idempotency-Key`), `POST/GET /roadmap`, `POST /specs/{id}/tests`, `POST /specs/{id}/abandon`, and `POST /bootstrap`.
- [x] **T4 — Implement stdlib `src/spechatch/client.py`, CLI (`serve`, `bootstrap`, `new --remote`), and stateless `Dockerfile`.**
- [x] **T5 — Write migration, ledger/concurrency, and client/CLI tests:** `tests/test_incubator_ledger.py`, `tests/test_client_and_cli_incubator.py`, expand `tests/test_incubator_migrations.py`, and verify `make check` + `spechatch test`.
