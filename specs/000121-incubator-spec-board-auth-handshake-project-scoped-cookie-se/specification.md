---
id: '000121'
kind: spec
title: Incubator Spec Board Auth Handshake, Project-Scoped Cookie Sessions, Data API,
  and Cookie-Authenticated SSE
status: done
version: '0.110.0'
epic_id: E-0009
created: 2026-12-22 12:29
updated: '2026-12-22 12:31'
tests:
  required: true
  paths:
  - tests/test_incubator_board_backend.py
  - tests/test_incubator_migrations.py
---

# 000121 — Incubator Spec Board Auth Handshake, Project-Scoped Cookie Sessions, Data API, and Cookie-Authenticated SSE

## 1. Intent & Problem

Child Spec 1 of Epic `E-0009` builds the complete, security-hardened Incubator backend for the **Live Interactive Spec Board (`spechatch board`)**.

Because the board is viewed in a standard web browser (and connects to live SSE updates), passing a long-lived `SPECHATCH_API_KEY` in the browser URL would leak credentials into browser history, proxy logs, and screen shares. Instead, this spec implements a **DB-backed, single-use 30-second ticket → project-scoped `HttpOnly; SameSite=Strict` cookie handshake** (safe across stateless Cloud Run / multi-replica deployments and Safari localhost dev), a typed **Board & Graph JSON Data API**, **cookie-authenticated SSE** on `/events`, and **strict browser security headers** (zero-`'unsafe-inline'` CSP).

## 2. Scope & Non-Goals

### In Scope
- **SQLModel & Alembic Migration (`0013_board_sessions`):**
  - Add `BoardSession` model (`board_sessions` table via `prefixed_table_name("board_sessions")`) storing:
    - `id` (`String(64)` PK)
    - `project_id` (`String(64)` FK → `projects.id` `ON DELETE CASCADE`)
    - `principal_id` (`String(128)`)
    - `ticket_hash` (`String(64)`, nullable, unique index — SHA-256 hex digest of the single-use `30s` launch ticket; cleared to `None` immediately when redeemed)
    - `ticket_expires_at` (`DateTime(timezone=True)`, nullable)
    - `session_hash` (`String(64)`, nullable, unique index — SHA-256 hex digest of the `256`-bit `HttpOnly` cookie token; populated on redeem)
    - `session_expires_at` (`DateTime(timezone=True)`, nullable)
    - `revoked_at` (`DateTime(timezone=True)`, nullable)
    - `created_at` (`DateTime(timezone=True)`)
  - Fully portable across PostgreSQL, MySQL `utf8mb4` (all indexed strings `<= 128` chars), and SQLite.
- **New Router `src/spechatch/incubator/routes_board.py` (mounted in `app.py`):**
  - **`POST /api/spechatch/v1/projects/{slug}/board/session`** (Bearer API key, `viewer`+ role via `assert_project_access`):
    - Optional JSON body `{ "ttl_seconds": 7200, "view": "board" | "graph" }` (`ttl_seconds` clamped `300..86400`, default `7200`).
    - Mints a 256-bit opaque `ticket = secrets.token_urlsafe(32)`, stores `sha256(ticket)` in `board_sessions` with `30s` TTL, and returns `{ "launch_url": "<base>/ui/projects/{slug}/board/redeem?ticket=<ticket>[#view=graph]", "expires_in_seconds": 30, "session_ttl_seconds": <ttl> }`. Never returns or embeds `SPECHATCH_API_KEY`.
  - **`GET /ui/projects/{slug}/board/redeem`** (`ticket` query param):
    - Atomically looks up `sha256(ticket)` matching `project_id`, verifies `revoked_at is None` and `ticket_expires_at > now`, burns `ticket_hash = None`, mints `session_token = secrets.token_urlsafe(32)`, stores `session_hash = sha256(session_token)` with `session_expires_at`, sets cookie `spechatch_board_session=<session_token>` (`httponly=True`, `samesite="strict"`, `path="/"`, `secure=is_https_request(request)` — `False` on local `http://127.0.0.1` for Safari compatibility, `True` on `https://` or `X-Forwarded-Proto: https`), and returns `303 See Other` → `/ui/projects/{slug}/board` with `Cache-Control: no-store` & `Referrer-Policy: no-referrer`.
    - Invalid, expired, replayed, or cross-project tickets return `401 Unauthorized`.
  - **`GET /ui/projects/{slug}/board`** (requires valid project-scoped `spechatch_board_session` cookie matching `{slug}`):
    - Returns `401 Unauthorized` without a valid, unexpired, non-revoked cookie bound to `{slug}`.
    - Serves `src/spechatch/incubator/static/board.html` (minimal valid shell placeholder in Child Spec 1; full enterprise UI delivered in Child Spec 2) with all hardened browser security headers:
      - `Content-Security-Policy: default-src 'none'; script-src 'self'; style-src 'self'; img-src 'self' data:; connect-src 'self'; font-src 'self'; object-src 'none'; base-uri 'none'; form-action 'none'; frame-ancestors 'none'`
      - `X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY`, `Referrer-Policy: no-referrer`, `Cache-Control: no-store`, `Cross-Origin-Opener-Policy: same-origin`, `Cross-Origin-Resource-Policy: same-origin`, `Permissions-Policy: camera=(), microphone=(), geolocation=(), payment=(), usb=()`.
  - **`GET /ui/static/{asset}`** (`board.js`, `board.css` allowlist only — zero path traversal) with `X-Content-Type-Options: nosniff` and `Cross-Origin-Resource-Policy: same-origin`.
  - **`GET /api/spechatch/v1/projects/{slug}/board/data`** (accepts valid project-scoped board cookie **or** Bearer API key with `viewer`+ role):
    - Returns typed `BoardDataResponse` JSON: `project` (`slug`, `name`, `current_version`), `statuses` (ordered list), `summary` (total, done, in_progress, regressed, active_leases), `nodes` (all `SpecLedgerRow` specs/epics/bugfixes/hotfixes with `id`, `kind`, `title`, `status`, `epic_id`, `depends_on`, `version`, `ac_checked`, `ac_total`, `closed_reason`, `test_status`, `lease`, `links`), `decisions` (active `DEC-*` rows), and `edges` (`epic_id` + `depends_on`).
  - **`POST /api/spechatch/v1/projects/{slug}/board/logout`** (requires valid project-scoped board cookie + `X-SpecHatch-Board: 1` CSRF guard header):
    - Marks `revoked_at = now` on the DB session row and clears `spechatch_board_session`.
- **Cookie-Authenticated SSE (`routes_coordination.py`):**
  - Allow `GET /api/spechatch/v1/projects/{slug}/events` to authenticate via either Bearer API key (`viewer`+) **or** a valid project-scoped `spechatch_board_session` cookie matching `{slug}`.
  - Explicitly verify that board cookies are **rejected** (`401`) on all mutating Incubator endpoints (e.g. `POST /roadmap`, `POST /specs/{id}/links`).

### Out of Scope
- Full interactive Kanban Board / DAG frontend styling and JS rendering (Child Spec 2).
- `spechatch board` CLI command and `--local` offline server (Child Spec 2).
- New runtime dependencies (zero Jinja2) or MCP tool additions.

## 3. Acceptance Criteria (BDD)

- [x] **AC-1:** **GIVEN** an authenticated project `{slug}` and a `viewer`+ Bearer API key, **WHEN** calling `POST /api/spechatch/v1/projects/{slug}/board/session`, **THEN** the response returns `200 OK` with a `launch_url` containing a single-use `30s` ticket (and zero API key material), and the DB stores only the SHA-256 `ticket_hash`; invalid keys or keys for another project return `401`/`403`.
- [x] **AC-2:** **GIVEN** a valid single-use ticket for `{slug}`, **WHEN** requesting `GET /ui/projects/{slug}/board/redeem?ticket=...`, **THEN** the server burns `ticket_hash`, stores a SHA-256 `session_hash`, sets `spechatch_board_session` with `HttpOnly; SameSite=Strict; Path=/` (`Secure` on HTTPS / `X-Forwarded-Proto: https`, non-`Secure` on plain `http://127.0.0.1` for Safari), and returns `303` to `/ui/projects/{slug}/board`; replaying the ticket or passing an expired/cross-project ticket returns `401`.
- [x] **AC-3:** **GIVEN** a valid project-scoped board cookie for project `A`, **WHEN** requesting `GET /ui/projects/A/board`, **THEN** the server returns `200 OK` with strict zero-`unsafe-inline` CSP, `X-Frame-Options: DENY`, `Referrer-Policy: no-referrer`, and `Cache-Control: no-store`; requesting `/ui/projects/A/board` without a cookie or requesting `/ui/projects/B/board` with project `A`'s cookie returns `401`.
- [x] **AC-4:** **GIVEN** a valid project-scoped board cookie for project `A`, **WHEN** requesting `GET /api/spechatch/v1/projects/A/board/data` and `GET /api/spechatch/v1/projects/A/events`, **THEN** both succeed with project `A`'s typed board/graph payload and SSE stream, while using project `A`'s cookie on project `B` or on any mutating Incubator endpoint (`POST /roadmap`, `POST /specs/.../links`) returns `401`/`403`.
- [x] **AC-5:** **GIVEN** an active board session cookie for `{slug}`, **WHEN** calling `POST /api/spechatch/v1/projects/{slug}/board/logout` with header `X-SpecHatch-Board: 1`, **THEN** the DB session is revoked and subsequent requests to `/ui/projects/{slug}/board` or `/board/data` with the old cookie return `401`; calling logout without `X-SpecHatch-Board: 1` returns `403`.
- [x] **AC-6:** **GIVEN** Alembic migration `0013_board_sessions`, **WHEN** running `test_incubator_migrations.py` and `test_incubator_board_backend.py`, **THEN** upgrade and downgrade succeed cleanly with MySQL `utf8mb4`-safe column lengths, and `make lint`, `make typecheck`, `uv run spechatch verify`, and `spechatch test run` pass with zero errors.

## 4. Edge Cases, Empty States & Error Handling

- **Empty project (0 specs, 0 decisions):** `GET /board/data` returns `200 OK` with empty `nodes: []`, `edges: []`, `decisions: []`, and zeroed `summary` counters.
- **Safari over local HTTP (`http://127.0.0.1:8787`):** `secure` cookie flag is `False` unless `request.url.scheme == "https"` or `X-Forwarded-Proto == "https"`.
- **Path traversal on `/ui/static/{asset}`:** Only an explicit allowlist (`{"board.js", "board.css"}`) is served; any other path returns `404`.
- **Expired session cookie:** Returns `401 Unauthorized` cleanly without mutating server state.

## 5. Clarifications / Open Questions

- None. All auth, cookie, CSP, DB migration, and API contracts are fully specified.
