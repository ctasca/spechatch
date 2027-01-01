# 000157 — Technical Plan

## 1. Architecture & Modules

### `src/spechatch/settings.py`
- Add three typed fields to `SpechatchSettings` (and mirror them as optional fields on `_OptionalSettingsFields`):
  - `board_session_ttl_seconds: int = Field(default=28800, ge=300, le=86400)`
  - `board_session_sliding: bool = True`
  - `board_session_max_lifetime_seconds: int = Field(default=604800, ge=300, le=2592000)`
- Keep `.env.example` and `docs/project-config-reference.md` synchronized with these three `SPECHATCH_BOARD_SESSION_*` variables.

### `src/spechatch/incubator/routes_board.py`
- Update `BOARD_DEFAULT_SESSION_TTL_SECONDS = 28800`.
- Change `BoardSessionRequest.ttl_seconds: int | None = PydanticField(default=None, ge=300, le=86400)` and resolve `effective_ttl = opts.ttl_seconds if opts.ttl_seconds is not None else get_settings().board_session_ttl_seconds` in `create_board_session()`.
- Add a clean helper `_maybe_slide_board_session(request, response, session, board_sess, raw_cookie) -> bool`:
  - Reads `settings = get_settings()`.
  - Returns `False` immediately if `not settings.board_session_sliding` or `board_sess.session_expires_at is None`.
  - Computes `now = datetime.now(UTC)`, `expires_at = _as_utc(board_sess.session_expires_at)`, `remaining = (expires_at - now).total_seconds()`.
  - Throttling guard: if `remaining >= board_sess.session_ttl_seconds / 2`, returns `False` (no DB write).
  - Absolute cap: `max_expires_at = _as_utc(board_sess.created_at) + timedelta(seconds=settings.board_session_max_lifetime_seconds)`.
  - Computes `target_expires = min(now + timedelta(seconds=board_sess.session_ttl_seconds), max_expires_at)`.
  - If `target_expires <= expires_at`, returns `False` (already at absolute cap).
  - Updates `board_sess.session_expires_at = target_expires`, commits to DB, and calls `response.set_cookie(key=BOARD_COOKIE_NAME, value=raw_cookie, max_age=max(1, int((target_expires - now).total_seconds())), path="/", httponly=True, samesite="strict", secure=is_https_request(request))`.
- Wire `_maybe_slide_board_session` into:
  - `serve_board_page` (`GET /ui/projects/{slug}/board`)
  - `get_board_data` (`GET /api/spechatch/v1/projects/{slug}/board/data` — accepts `response: Response` injected by FastAPI so it can attach `Set-Cookie` when authenticated via board cookie; Bearer / anonymous callers skip sliding cleanly).

### `src/spechatch/incubator/static/board.js` & `board.css`
- Track `eventSource: null` and `sessionExpired: false` in `state`.
- Add `closeSse()` helper that calls `state.eventSource.close()` and resets `state.eventSource = null`.
- In `connectSse()`: close any prior `EventSource`, store `state.eventSource = es`.
- In `fetchBoardData()`:
  - On `resp.status === 401`: call `closeSse()`, set `state.sessionExpired = true`, `state.sseState = "expired"`, call `render()` (preserving existing board DOM instead of wiping `#app`).
  - On `resp.ok`: if `state.sessionExpired` was `true`, reset `state.sessionExpired = false` and call `connectSse()` to resume live updates.
- In `handleLogout()`: call `closeSse()` immediately.
- In header pill rendering: support `state.sseState === "expired"` → amber/red dot (`sh-live-dot expired`) + label `"Session expired"`.
- Add zero-XSS `renderExpiredBanner()` helper (DOM APIs only: `document.createElement` / `textContent`) rendered at the top of `#app` when `state.sessionExpired` is true:
  - Message: `Board session expired — run spechatch board in your terminal to reconnect.`
  - **Copy `spechatch board`** button (copies `"spechatch board"` via `navigator.clipboard.writeText` with safe fallback & brief `"Copied!"` label).
  - **Retry** button (triggers `fetchBoardData(null)`).
- Style `.sh-expired-banner` and `.sh-live-dot.expired` cleanly in `board.css` matching both dark and light themes.

## 2. Data Contracts & Dependencies

- Zero new runtime dependencies, zero Alembic migrations.
- `SpechatchSettings` env vars:
  - `SPECHATCH_BOARD_SESSION_TTL_SECONDS` (int, default `28800`, range `300..86400`)
  - `SPECHATCH_BOARD_SESSION_SLIDING` (bool, default `true`)
  - `SPECHATCH_BOARD_SESSION_MAX_LIFETIME_SECONDS` (int, default `604800`, range `300..2592000`)

## 3. Test Strategy

- **`tests/test_incubator_board_backend.py`:**
  - Verify default `session_ttl_seconds == 28800` and env var override via `SPECHATCH_BOARD_SESSION_TTL_SECONDS`.
  - Verify throttled sliding renewal: no DB write / no `Set-Cookie` when remaining TTL `>= 50%`; DB extension + `Set-Cookie` (`HttpOnly; SameSite=Strict`) when remaining TTL `< 50%` on both `/board/data` and `/ui/projects/{slug}/board`.
  - Verify absolute cap (`SPECHATCH_BOARD_SESSION_MAX_LIFETIME_SECONDS`), `SPECHATCH_BOARD_SESSION_SLIDING=false`, and logout revocation still returning `401`.
- **`tests/test_board_ui_and_cli.py`:**
  - Verify `board.js` tracks `eventSource`, closes SSE on `401` and logout, sets `sessionExpired` / `"Session expired"` pill, renders zero-XSS expired banner with copy + Retry buttons (no `innerHTML`), and `board.css` styles `.sh-expired-banner` / `.sh-live-dot.expired`.
- **`tests/test_concurrent_mcp_incubator_simulation.py` (`DEC-0001`):**
  - Add concurrent sliding-window renewal phase/assertions across multiple board clients while specs are concurrently updated, verified across SQLite (and CI Postgres/MySQL/MariaDB).
- **Docs parity (`tests/test_readme_docs.py`):** Verify `.env.example` and `docs/project-config-reference.md` cover all new `SPECHATCH_BOARD_SESSION_*` settings.
