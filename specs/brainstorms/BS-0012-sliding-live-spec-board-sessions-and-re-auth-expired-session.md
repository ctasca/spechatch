---
id: BS-0012
kind: brainstorm
title: Sliding Live Spec Board Sessions and Re-Auth Expired Session Banner
status: done
created: 2026-12-29 09:51
updated: 2027-01-01 11:05
tests:
  required: false
promoted_to: '000157'
---
# BS-0012 — Sliding Live Spec Board Sessions and Re-Auth Expired Session Banner

## 1. Problem

When running the Live Interactive Spec Board connected to the Incubator (`spechatch board`), `BOARD_DEFAULT_SESSION_TTL_SECONDS = 7200` (2 hours) in `src/spechatch/incubator/routes_board.py` uses a fixed, non-sliding expiration:

1. **Silent `401 Unauthorized` polling loops:** If a developer keeps the Live Spec Board open in a browser tab past 2 hours, the existing SSE `/events` stream stays open, and every incoming SSE event triggers a `GET /api/spechatch/v1/projects/{slug}/board/data` refetch that fails with `401 Unauthorized` — spamming Incubator logs while leaving the UI frozen on stale data with no clear explanation.
2. **Poor UX on expiry:** The user has to guess why updates stopped and manually look at server logs to discover the board cookie expired.
3. **Hardcoded default TTL:** Teams working full 8-hour days on a Live Board must remember `--ttl 86400` on every `spechatch board` launch.

## 2. Options Considered

1. **Option A — Longer Static TTL Only (e.g. 24h default):**
   - Bump `BOARD_DEFAULT_SESSION_TTL_SECONDS` from `7200` to `86400`.
   - *Trade-off:* Delays the problem by a day, but still hits the same silent `401` loop on expiry and keeps idle sessions alive longer than necessary.

2. **Option B — Sliding Session Renewal (with Absolute Cap) + Graceful Re-Auth Overlay (Recommended):**
   - **Sliding renewal (`routes_board.py`):** When `resolve_board_cookie_session()` validates a cookie on active `/board/data` (or `/ui/projects/{slug}/board`) traffic and remaining TTL drops below a threshold (e.g. `< 50%` of `session_ttl_seconds`), atomically extend `session_expires_at` by `session_ttl_seconds` (capped at a configurable absolute max lifetime, e.g. `SPECHATCH_BOARD_SESSION_MAX_LIFETIME_SECONDS = 604800` / 7 days, read via `SpechatchSettings`) and re-issue the `Set-Cookie` header (`HttpOnly; SameSite=Strict; Secure` on HTTPS).
   - **Configurable default TTL (`settings.py`):** Expose `SPECHATCH_BOARD_SESSION_TTL_SECONDS` (default `7200` or `28800`) and `SPECHATCH_BOARD_SESSION_SLIDING` (default `true`) through `SpechatchSettings`.
   - **Graceful expired-session UX (`board.js`):** When `/board/data` returns `401` (or SSE closes with auth failure):
     - Immediately close the active `EventSource` to stop `401` log spam.
     - Update the connection pill to **`Session expired`** (amber/red).
     - Display a clean, non-destructive zero-XSS banner/overlay: *"Board session expired — run `spechatch board` in your terminal to reconnect"* with a one-click copy button for `spechatch board` and a `Retry` button.
   - **Multi-DB Concurrency (`DEC-0001`):** Cover concurrent sliding-window renewals across SQLite, PostgreSQL, MySQL, and MariaDB in `tests/test_concurrent_mcp_incubator_simulation.py` to avoid write-lock contention or stale reads.

3. **Option C — Silent Refresh Token Endpoint in Browser:**
   - Issue a second long-lived refresh cookie.
   - *Rejected:* Adds unnecessary token complexity and widens browser credential surface compared to bounded sliding renewal on the existing HttpOnly `SameSite=Strict` board cookie.

## 3. Recommendation

Pursue **Option B**:
- Keeps active developers seamlessly connected all day without re-launching `spechatch board`, while still enforcing an absolute session cap and immediate revocation on logout (`POST .../board/logout`).
- Eliminates `401` retry storms completely by closing `EventSource` on `401` and surfacing an actionable zero-XSS re-auth banner in `board.js`.
- Only rewrites `session_expires_at` when `< 50%` TTL remains (throttled sliding window), avoiding a DB write on every single SSE-triggered `/board/data` fetch.

## 4. Open Questions

- Should the default `SPECHATCH_BOARD_SESSION_TTL_SECONDS` remain `7200` (2h sliding) or increase to `28800` (8h sliding) with a 7-day absolute cap (`604800`)?
- Should the throttled sliding renewal threshold be `50%` of TTL remaining (e.g., refresh at most once per hour for a 2h TTL) to minimize DB writes on SQLite/MySQL?
- Should `BoardSession` need a new DB column (`max_expires_at` via Alembic migration) or compute the absolute cap directly from `created_at + SPECHATCH_BOARD_SESSION_MAX_LIFETIME_SECONDS` (zero migration)?
- Should SSE `/events` also periodically check `session_expires_at` and emit a clean `session.expired` event before closing the stream?

> Promoted to `000157` ([specs/000157-sliding-live-spec-board-sessions-and-re-auth-expired-session/specification.md](specs/000157-sliding-live-spec-board-sessions-and-re-auth-expired-session/specification.md)) on 2027-01-01 11:05.
