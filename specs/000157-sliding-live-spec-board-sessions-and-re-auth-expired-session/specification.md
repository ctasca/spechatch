---
id: '000157'
kind: spec
title: Sliding Live Spec Board Sessions and Re-Auth Expired Session Banner
status: done
version: 0.141.0
created: 2027-01-01 11:06
updated: '2027-01-01 11:17'
scope:
  - src/spechatch/settings.py
  - src/spechatch/incubator/routes_board.py
  - src/spechatch/incubator/static/board.js
  - src/spechatch/incubator/static/board.css
  - .env.example
  - docs/project-config-reference.md
  - tests/test_incubator_board_backend.py
  - tests/test_board_ui_and_cli.py
  - tests/test_concurrent_mcp_incubator_simulation.py
tests:
  required: true
  paths:
    - tests/test_incubator_board_backend.py
    - tests/test_board_ui_and_cli.py
    - tests/test_concurrent_mcp_incubator_simulation.py
promoted_from: BS-0012
---
# 000157 — Sliding Live Spec Board Sessions and Re-Auth Expired Session Banner

## 1. Intent & Problem

When running the Live Interactive Spec Board connected to the Incubator (`spechatch board`), `BOARD_DEFAULT_SESSION_TTL_SECONDS` in `src/spechatch/incubator/routes_board.py` currently uses a fixed, non-sliding 2-hour (`7200`s) expiration:

1. **Silent `401 Unauthorized` polling loops:** If a developer keeps the Live Spec Board open past the TTL, the existing SSE `/events` stream stays open (the `EventSource` reference is never stored or closed), and every incoming SSE event triggers a `GET /api/spechatch/v1/projects/{slug}/board/data` refetch that fails with `401 Unauthorized` — spamming Incubator logs.
2. **Destructive UX on expiry:** On `401`, `board.js` wipes the entire `#app` DOM instead of preserving the visible board state and presenting a clean, actionable re-auth banner with one-click copy and retry controls.
3. **Short hardcoded default TTL:** Developers working full 8-hour days must pass `--ttl 86400` on every `spechatch board` launch because neither default TTL, sliding renewal, nor absolute max session lifetime is configurable via `SpechatchSettings`.

## 2. Scope & Non-Goals

### In Scope
- **Typed `SpechatchSettings` fields (`src/spechatch/settings.py`):**
  - `board_session_ttl_seconds: int = Field(default=28800, ge=300, le=86400)` (`SPECHATCH_BOARD_SESSION_TTL_SECONDS`, default 8h).
  - `board_session_sliding: bool = True` (`SPECHATCH_BOARD_SESSION_SLIDING`).
  - `board_session_max_lifetime_seconds: int = Field(default=604800, ge=300, le=2592000)` (`SPECHATCH_BOARD_SESSION_MAX_LIFETIME_SECONDS`, default 7 days).
  - Mirror all 3 fields in `_OptionalSettingsFields` and keep `.env.example` and `docs/project-config-reference.md` in sync.
- **Throttled sliding session renewal (`src/spechatch/incubator/routes_board.py`):**
  - `BoardSessionRequest.ttl_seconds` defaults to `None`, resolving to `get_settings().board_session_ttl_seconds` when omitted (explicit `ttl_seconds` in `[300, 86400]` still honored).
  - When `resolve_board_cookie_session()` validates a cookie on active `/ui/projects/{slug}/board` or `/api/spechatch/v1/projects/{slug}/board/data` requests and `board_session_sliding` is enabled:
    - Compute absolute cap `max_expires_at = _as_utc(board_sess.created_at) + timedelta(seconds=settings.board_session_max_lifetime_seconds)`.
    - If `remaining_ttl < session_ttl_seconds / 2` and `session_expires_at < max_expires_at`, extend `session_expires_at = min(now + timedelta(seconds=board_sess.session_ttl_seconds), max_expires_at)` in the DB and re-issue the `Set-Cookie` header (`HttpOnly; SameSite=Strict; Secure` on HTTPS) with `max_age` equal to the new remaining seconds.
    - When `remaining_ttl >= session_ttl_seconds / 2` (or already at `max_expires_at`, or `board_session_sliding=False`), perform zero DB writes and emit no redundant `Set-Cookie`.
  - Logout (`POST .../board/logout`) immediately revokes the session (`revoked_at`) regardless of sliding settings.
  - Zero DB schema migrations required (reuses existing `BoardSession.created_at`, `session_expires_at`, `session_ttl_seconds`, `revoked_at`).
- **Graceful expired-session UX & SSE shutdown (`board.js`, `board.css`):**
  - Store the active `EventSource` handle in `state.eventSource` and close it cleanly on `401` expiry or logout so zero `401` retry storms occur.
  - Add `state.sessionExpired` and `state.sseState = "expired"`, rendering the header connection pill as **`Session expired`** (amber/red dot).
  - Render a non-destructive, zero-XSS (DOM API only, zero `innerHTML`) expired-session banner above the existing board view: *"Board session expired — run `spechatch board` in your terminal to reconnect"* with a one-click **Copy `spechatch board`** button and a **Retry** button that re-fetches `/board/data` and reconnects SSE if a fresh cookie is present.
- **Multi-DB Concurrency Coverage (`DEC-0001`):**
  - Extend `tests/test_concurrent_mcp_incubator_simulation.py` to test concurrent sliding-window renewals alongside concurrent reads/writes across SQLite, PostgreSQL, MySQL, and MariaDB.

### Out of Scope
- Separate refresh-token cookies or browser-side credential storage.
- Automatic silent re-login without a valid API key or `spechatch board` launch ticket.
- Alembic schema migrations (existing `board_sessions` columns are sufficient).

## 3. Acceptance Criteria

- [x] **AC-1:** **GIVEN** default `SpechatchSettings` (or custom `SPECHATCH_BOARD_SESSION_TTL_SECONDS`, `SPECHATCH_BOARD_SESSION_SLIDING`, `SPECHATCH_BOARD_SESSION_MAX_LIFETIME_SECONDS`), **WHEN** `POST /api/spechatch/v1/projects/{slug}/board/session` is called without an explicit `ttl_seconds`, **THEN** `session_ttl_seconds` defaults to `28800` (or the configured `SPECHATCH_BOARD_SESSION_TTL_SECONDS`) and `.env.example` + `docs/project-config-reference.md` document all three environment variables.
- [x] **AC-2:** **GIVEN** an active redeemed `BoardSession` with `board_session_sliding=True` and remaining TTL `< 50%` of `session_ttl_seconds`, **WHEN** `GET /api/spechatch/v1/projects/{slug}/board/data` or `GET /ui/projects/{slug}/board` is called with the board cookie, **THEN** `session_expires_at` is extended by `session_ttl_seconds` (capped at `created_at + board_session_max_lifetime_seconds`) and the HTTP response includes a refreshed `Set-Cookie` header (`HttpOnly; SameSite=Strict`); when remaining TTL `>= 50%` (or `board_session_sliding=False`), no DB write or `Set-Cookie` header is emitted.
- [x] **AC-3:** **GIVEN** an active `BoardSession` whose `created_at + board_session_max_lifetime_seconds` has been reached or whose `revoked_at` was set by `POST .../board/logout`, **WHEN** `/board/data` or `/ui/projects/{slug}/board` is called, **THEN** sliding renewal never extends past `created_at + board_session_max_lifetime_seconds`, expired or revoked sessions return `401 Unauthorized`, and no `Set-Cookie` is emitted.
- [x] **AC-4:** **GIVEN** the Live Spec Board frontend (`board.js` / `board.css`), **WHEN** `/board/data` returns `401`, **THEN** `board.js` immediately closes `state.eventSource` to stop `401` polling loops, preserves the rendered board state without wiping `#app`, updates the connection pill to `Session expired`, and renders a zero-XSS banner containing a one-click copy button for `spechatch board` and a `Retry` button.
- [x] **AC-5:** **GIVEN** multiple concurrent board clients accessing `/board/data` while their sessions cross the `< 50%` sliding renewal threshold (`DEC-0001`), **WHEN** `tests/test_concurrent_mcp_incubator_simulation.py` runs, **THEN** concurrent sliding-window renewals complete cleanly without write-lock errors, stale reads, or failed requests.

## 4. Edge Cases, Empty States & Error Handling

- **Bearer API key auth on `/board/data`:** Callers authenticating with `Authorization: Bearer <key>` (no board cookie) bypass cookie sliding renewal cleanly with zero DB writes.
- **`auth_enabled=False` mode:** Anonymous access without a cookie continues to work without touching `BoardSession`.
- **Short absolute cap (`max_lifetime < session_ttl_seconds`):** Renewal clamps `new_expires_at` to `min(now + ttl, max_expires_at)` and never shortens an existing `session_expires_at`.
- **Clipboard API unavailable in `board.js`:** Copy button falls back gracefully (e.g., visual confirmation / no uncaught exception) if `navigator.clipboard` is unavailable in insecure contexts.
- **Retry button after expiry:** Clicking `Retry` re-runs `fetchBoardData()`; if still `401`, keeps the expired banner visible without reopening SSE; if `200`, clears `state.sessionExpired`, hides the banner, and reconnects SSE.
- **Logout (`handleLogout`):** Closes `state.eventSource` immediately before showing the signed-out state so no stray SSE events fire after logout.

## 5. Clarifications / Open Questions

Resolved with the user prior to drafting:
- Default `SPECHATCH_BOARD_SESSION_TTL_SECONDS = 28800` (8h sliding window) with `SPECHATCH_BOARD_SESSION_MAX_LIFETIME_SECONDS = 604800` (7-day absolute cap) and `SPECHATCH_BOARD_SESSION_SLIDING = true`.

## Origin

> Promoted from `BS-0012` ([specs/brainstorms/BS-0012-sliding-live-spec-board-sessions-and-re-auth-expired-session.md](specs/brainstorms/BS-0012-sliding-live-spec-board-sessions-and-re-auth-expired-session.md)) on 2027-01-01 11:06.
