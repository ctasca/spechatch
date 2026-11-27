# 000006 — Technical Plan

## 1. Architecture & Modules

```text
Dockerfile                                    # Stateless non-root container (`spechatch serve` + Neon Postgres)
migrations/versions/
└── 0002_ledger_and_counters.py               # spec_counters, idempotency_records, spec_ledger, spec_test_runs
src/spechatch/
├── client.py                                 # Stdlib urllib.request HTTP client (`IncubatorClient`)
├── cli.py                                    # Add `serve`, `bootstrap`, and `new --remote`
└── incubator/
    ├── database.py                           # Add Neon URL normalization + pool_pre_ping / pool_recycle
    ├── models.py                             # Add SpecCounter, IdempotencyRecord, SpecLedgerRow, SpecTestRun + schemas
    ├── routes_ledger.py                      # /projects/{slug}/{ids,roadmap,bootstrap,specs/{id}/tests,specs/{id}/abandon}
    └── app.py                                # Register ledger_router alongside auth_router
```

No new third-party dependencies are required.

## 2. Atomic Counter & Idempotency Contract
- `POST /api/spechatch/v1/projects/{slug}/ids`:
  - Requires `Idempotency-Key` header.
  - Inside a DB transaction (serialized with a process lock for SQLite tests and `SELECT ... FOR UPDATE` / unique constraint on PostgreSQL):
    1. Check `idempotency_records` for `(project_id, idempotency_key)` — if found, return `allocated_id` (`reused=True`).
    2. Fetch or initialize `spec_counters` row for `(project_id, counter_name)` using request's `prefix`, `start`, `pad`, `step`.
    3. Compute `num = max(counter.next_value, start)`, format `f"{prefix}{num:0{pad}d}"`, advance `counter.next_value = num + step`.
    4. Insert `idempotency_records` row and commit.

## 3. Test Strategy
- `tests/test_incubator_migrations.py`: verify `0002_ledger_and_counters` tables exist after `upgrade("head")` and drop cleanly on `downgrade("base")`, plus `normalize_database_url()` unit tests for Neon URLs.
- `tests/test_incubator_ledger.py`: TestClient tests for idempotent `POST /ids`, concurrent multi-thread ID uniqueness, `POST/GET /roadmap`, `POST /specs/{id}/tests` (`content_hash`), `POST /specs/{id}/abandon`, `POST /bootstrap` seeding, and RBAC (`viewer` gets `403` on writes, unassigned user gets `403`).
- `tests/test_client_and_cli_incubator.py`: `IncubatorClient` against a real local `uvicorn`/WSGI or mocked HTTP server + `spechatch bootstrap` and `spechatch new --remote` CLI tests.
