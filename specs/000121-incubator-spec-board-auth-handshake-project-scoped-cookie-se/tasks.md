# 000121 — Atomic Tasks

- [x] **T1 — Add `BoardSession` SQLModel & Alembic migration `0013_board_sessions`:** Define `BoardSession` in `models.py` and add reversible MySQL/PostgreSQL/SQLite-safe migration `0013_board_sessions.py`.
- [x] **T2 — Implement `routes_board.py` & static asset shells:** Implement ticket minting, atomic single-use redeem → `HttpOnly` cookie handshake, strict CSP/security headers, `/ui/static/{asset}` allowlist, `/board/data` JSON aggregation, `/board/logout` with CSRF guard, and mount in `app.py`.
- [x] **T3 — Enable project-scoped cookie auth on `/events` SSE:** Update `routes_coordination.py` so `GET /projects/{slug}/events` accepts the project-scoped board cookie alongside Bearer auth while keeping all mutating routes Bearer-only.
- [x] **T4 — Comprehensive security & migration tests + verification:** Add `tests/test_incubator_board_backend.py` covering AC-1..AC-6, verify `test_incubator_migrations.py`, bump version, and run single-pass verification.
