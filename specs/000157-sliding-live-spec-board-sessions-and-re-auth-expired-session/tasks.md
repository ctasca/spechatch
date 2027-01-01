# 000157 — Atomic Tasks

- [x] **T1 — Add `SPECHATCH_BOARD_SESSION_*` settings & sync docs:** Add `board_session_ttl_seconds`, `board_session_sliding`, and `board_session_max_lifetime_seconds` to `src/spechatch/settings.py` (and `_OptionalSettingsFields`), and update `.env.example` and `docs/project-config-reference.md`.
- [x] **T2 — Implement throttled sliding session renewal in `routes_board.py`:** Resolve default TTL from `get_settings()`, extend `session_expires_at` when remaining TTL `< 50%` (capped at `created_at + board_session_max_lifetime_seconds`), and re-issue `Set-Cookie` on `/board/data` and `/ui/projects/{slug}/board`.
- [x] **T3 — Upgrade `board.js` & `board.css` expired-session UX:** Store and close `EventSource` on `401`/logout, add `Session expired` pill state, and render a non-destructive zero-XSS re-auth banner with Copy `spechatch board` and Retry buttons.
- [x] **T4 — Tests & concurrency verification (`DEC-0001`):** Extend `tests/test_incubator_board_backend.py`, `tests/test_board_ui_and_cli.py`, and `tests/test_concurrent_mcp_incubator_simulation.py`, then run `make lint`, `make typecheck`, `spechatch_test_run`, and `spechatch_verify`.
