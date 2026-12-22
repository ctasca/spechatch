---
id: E-0009
kind: epic
title: Live Interactive Spec Board (spechatch board — Board and Graph Views, Project-Scoped
  Auth and Real-Time SSE)
status: done
version: '0.111.0'
created: 2026-12-22 12:13
updated: 2026-12-22 12:48
tests:
  required: true
  paths:
  - tests/test_incubator_board_backend.py
  - tests/test_incubator_migrations.py
  - tests/test_board_ui_and_cli.py
---

# E-0009 — Live Interactive Spec Board (`spechatch board` — Board & Graph Views, Project-Scoped Auth & Real-Time SSE)

## 1. Goal

Give developers, tech leads, and AI-assisted teams a **live, interactive browser-based Spec Board** (`spechatch board`) powered by the Incubator Server (with an optional `--local` offline preview mode) that is **strictly accessible only via a CLI launch command authenticated by a project-scoped API key** — never publicly browsable and never leaking long-lived API keys into browser URLs.

The UI defaults to a clean, immediately scannable **Kanban Board** (columns driven by the project's configured statuses, with collapsible `done` column, epic filters, active agent leases, test health indicators, AC progress, and external Jira/GitHub/Linear link chips) and includes a built-in **`[ Board | Graph ]` view switcher** so users can seamlessly toggle to a layered dependency & epic DAG powered by the exact same JSON payload and real-time Server-Sent Events (SSE) stream.

## 2. Scope & Non-Goals

### In Scope
- **Child Spec 1 — Incubator Board Auth Handshake, Data API & Cookie-Authenticated SSE:**
  - DB-backed, single-use, short-lived launch ticket (`30s` TTL, SHA-256 hashed at rest, bound to `project_slug` + `principal_id`) and project-scoped `HttpOnly; SameSite=Strict; Secure` session cookie (`2h` default TTL, configurable via `--ttl`), stored via Alembic migration **`0013_board_sessions`** (PostgreSQL, MySQL `utf8mb4`, and SQLite compatible for stateless Cloud Run / multi-replica deployments).
  - `POST /api/spechatch/v1/projects/{slug}/board/session` (Bearer API key with at least `viewer` role on `{slug}`) → mints a single-use launch ticket and returns `{ launch_url, expires_in_seconds }`.
  - `GET /ui/projects/{slug}/board/redeem?ticket=<opaque>` → atomically validates & burns the single-use ticket, sets the project-scoped `HttpOnly` cookie (`Path=/`), and `303`-redirects to `/ui/projects/{slug}/board` (preserving optional `#view=graph` fragment).
  - `GET /ui/projects/{slug}/board` → serves the static HTML viewer **only** when a valid, unexpired cookie matching `{slug}` is present (returns `401 Unauthorized` otherwise).
  - `GET /api/spechatch/v1/projects/{slug}/board/data` → returns a typed JSON payload (`project`, `statuses`, `nodes` for epics/specs/bugfixes/hotfixes/decisions with status, version, AC counts, test health, active leases, external links; `edges` for `epic_id` and `depends_on`). Accepts either project-scoped cookie or Bearer API key (`viewer`+).
  - Extend `GET /api/spechatch/v1/projects/{slug}/events` (existing SSE stream) to accept the same project-scoped `HttpOnly` board cookie alongside Bearer auth.
- **Child Spec 2 — Zero-Build-Step Interactive Live Board & Graph UI (`board.html` + `board.js` + `board.css`) & `spechatch board` CLI:**
  - Self-contained static assets bundled in `src/spechatch/incubator/static/` (`board.html`, `board.js`, `board.css` — **zero Jinja2**, **zero Node/React build pipeline**, **zero external CDN dependencies**). Splitting `board.js` and `board.css` out of `board.html` enables a **zero-`unsafe-inline`, zero-`unsafe-eval` Content-Security-Policy (`default-src 'none'; script-src 'self'; style-src 'self'`)**.
  - **Board View (default):** Kanban columns driven by configured statuses (`draft`, `clarified`, `approved`, `in_progress`, `done`, etc.), collapsible `done` column, rich spec cards with distinct color coding for both **status** (3px left accent stripe + status pill + column dot) and **spec kind** (tinted kind badge + monochrome SVG icon for `epic`, `spec`, `bugfix`, `hotfix`, `brainstorm`, `nice-to-have`, `code-review`, `decision`), AC progress, test health dot, live agent lease badge, external Jira/GitHub/Linear link chips, and optional `DEC-*` architectural decisions drawer/tab.
  - **Graph View (`[ Board | Graph ]` switcher):** Layered DAG showing Epic containers with progress bars (`done/total`), spec/bugfix/hotfix cards, typed `depends_on` / `epic_id` arrows, and pan/zoom/fit-to-screen.
  - **Shared Controls, Enterprise Polish & Inspector:** Linear/GitHub-Projects-grade dark & light theme tokens (`#6366f1` indigo accent, 1px hairline borders, crisp system-UI + monospace typography, zero decorative emojis — monochrome inline SVGs only), compact top KPI strip (total specs, completion %, active, regressed, active leases), instant search (`/` shortcut), filters (epic, kind, status, "regressed only", "leased only"), hover lineage highlighting in Graph view, keyboard shortcuts (`Esc` to close drawer), and a smooth right-hand slide-out inspector drawer (full title, AC progress bar, clickable external links, linked `tests.paths`, latest JUnit result, active lease TTL, copy-ID button, `closed_reason`).
  - **Live Auto-Updating (SSE):** `EventSource` subscription to `/api/spechatch/v1/projects/{slug}/events` with `"Live ●"` / `"Reconnecting…"` indicator — cards move across columns and pulse in real time on `spec.*`, `lease.*`, `test.*`, `spec.linked`/`spec.unlinked`, and `decision.*` events, with automatic resync on reconnect.
  - **CLI Command `spechatch board`:** Supports `--view board|graph`, `--no-open` (print launch URL without opening browser), `--ttl <seconds>`, and `--local` (serves the exact same `board.html` locally on a temporary `127.0.0.1` port with zero Incubator server required).
  - Documentation updates (`docs/incubator-setup.md`, `docs/cli-reference.md`, `README.md`) and full unit/integration tests.

### Out of Scope
- Editing, approving, dragging-to-transition, or mutating specs from the browser UI (the board is strictly **read-only**; all mutations remain governed by CLI/MCP + human checkpoints).
- Public / unauthenticated sharing links or embedding long-lived `SPECHATCH_API_KEY` values in URLs.
- Adding Jinja2, Node.js, React, or any new runtime dependencies to `pyproject.toml`.
- Adding new MCP tools (MCP server stays at `11` full / `5` core tools).

## 3. Shared Architecture & Contracts

```mermaid
flowchart LR
    CLI["CLI: spechatch board<br/>(uses SPECHATCH_API_KEY)"]
    SESS["POST /projects/{slug}/board/session<br/>(mints 30s single-use ticket)"]
    REDEEM["GET /ui/projects/{slug}/board/redeem<br/>(burns ticket -> sets HttpOnly cookie -> 303)"]
    UI["GET /ui/projects/{slug}/board<br/>(static board.html: Board | Graph, 401 without cookie)"]
    DATA["GET /projects/{slug}/board/data<br/>(typed JSON statuses + nodes + edges)"]
    SSE["GET /projects/{slug}/events<br/>(live EventSource stream)"]

    CLI -- "1. Bearer API key" --> SESS
    SESS -- "2. one-time launch_url" --> CLI
    CLI -- "3. webbrowser.open()" --> REDEEM
    REDEEM -- "4. 303 + HttpOnly cookie" --> UI
    UI -- "5. fetch JSON (cookie)" --> DATA
    UI -- "6. live SSE (cookie)" --> SSE
```

### Security Invariants
- **Zero API keys in URLs:** `SPECHATCH_API_KEY` is sent strictly in the `Authorization: Bearer` header from CLI → Incubator and never appears in any browser URL, cookie, or HTML response.
- **Strict Project Isolation & Read-Only Cookie Scope:** A board cookie minted for project `A` MUST be rejected (`401`/`403`) on any other project `B` AND rejected on all mutating Incubator API routes (it is accepted *only* on `GET /ui/projects/{slug}/board`, `GET /api/spechatch/v1/projects/{slug}/board/data`, `GET /api/spechatch/v1/projects/{slug}/events`, and `POST /api/spechatch/v1/projects/{slug}/board/logout`).
- **Single-Use Hashed Tickets & Sessions:** Both the 30s launch ticket and the 256-bit session cookie token (`secrets.token_urlsafe(32)`) are stored **SHA-256 hashed** in `board_sessions` (a DB leak cannot forge a live session). Replaying a redeemed or expired ticket returns `401 Unauthorized`. Cookies set `HttpOnly; SameSite=Strict; Path=/` plus `Secure` over HTTPS (`X-Forwarded-Proto: https`).
- **Strictest-Possible Browser Security Headers:** All `/ui/projects/{slug}/board*` responses emit:
  - `Content-Security-Policy: default-src 'none'; script-src 'self'; style-src 'self'; img-src 'self' data:; connect-src 'self'; font-src 'self'; object-src 'none'; base-uri 'none'; form-action 'none'; frame-ancestors 'none'` (zero `'unsafe-inline'`, zero `'unsafe-eval'`, zero CDNs)
  - `X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY`, `Referrer-Policy: no-referrer`, `Cache-Control: no-store`, `Cross-Origin-Opener-Policy: same-origin`, `Cross-Origin-Resource-Policy: same-origin`, and `Permissions-Policy: camera=(), microphone=(), geolocation=(), payment=(), usb=()`.
- **Zero-XSS DOM & URL Hygiene (CI-Enforced):** `board.html` and `board.js` MUST NEVER use `innerHTML`, `outerHTML`, `insertAdjacentHTML`, `document.write`, `eval`, `new Function`, inline `on*=` handlers, or `javascript:` URLs (enforced by an automated static unit test). All DOM nodes are built via `createElement` / `createElementNS` + `.textContent`; external tracker links are validated via `new URL()` to allow strictly `http:`/`https:` and always include `rel="noopener noreferrer" target="_blank"`.
- **Cross-DB Portability:** Migration `0013_board_sessions` uses SQLModel columns safe across PostgreSQL, MySQL `utf8mb4` (indexed strings `<= 255` chars), and SQLite.

## 4. Acceptance Criteria (BDD)

- [x] **AC-1:** **GIVEN** an authenticated Incubator project `{slug}` and a valid project-scoped API key (`viewer`+ role), **WHEN** calling `POST /api/spechatch/v1/projects/{slug}/board/session`, **THEN** the Incubator returns a single-use `launch_url` with a `30s` ticket that does not contain the API key; calling it with an invalid key or a key for a different project returns `401`/`403`.
- [x] **AC-2:** **GIVEN** a freshly minted single-use launch ticket for `{slug}`, **WHEN** the browser requests `/ui/projects/{slug}/board/redeem?ticket=...`, **THEN** the Incubator burns the ticket, sets an `HttpOnly; SameSite=Strict` project-scoped session cookie, and redirects (`303`) to `/ui/projects/{slug}/board`; replaying the same ticket or visiting `/ui/projects/{slug}/board` without a valid cookie for `{slug}` returns `401 Unauthorized`.
- [x] **AC-3:** **GIVEN** a valid project-scoped board session cookie for `{slug}`, **WHEN** fetching `GET /api/spechatch/v1/projects/{slug}/board/data` and `GET /api/spechatch/v1/projects/{slug}/events`, **THEN** both succeed with the project's full typed board/graph payload (statuses, epics, specs, bugfixes, hotfixes, `DEC-*` decisions, `epic_id`/`depends_on` edges, test health, active leases, external links) and live SSE updates, while attempting to use that cookie on any other project returns `401`/`403`.
- [x] **AC-4:** **GIVEN** the bundled static `board.html`, `board.js`, and `board.css` served with strict CSP (`default-src 'none'; script-src 'self'; style-src 'self'`), `X-Frame-Options: DENY`, `Referrer-Policy: no-referrer`, and `Cache-Control: no-store`, **WHEN** loaded in a browser with board JSON and live SSE events, **THEN** it renders a Kanban Board by default (with collapsible `done`, status pills, epic badges, test health, live leases, external link chips), a `[ Board | Graph ]` switcher to the dependency DAG, search/filters, a click-to-inspect drawer, and live SSE auto-updates with zero Jinja2, zero external CDNs, and an automated test confirming zero unsafe DOM sinks (`innerHTML`, `eval`, `insertAdjacentHTML`, `document.write`, inline `on*=`).
- [x] **AC-5:** **GIVEN** a configured workspace, **WHEN** running `spechatch board` (with optional `--view board|graph`, `--no-open`, or `--ttl`), **THEN** the CLI exchanges its project API key for a one-time launch URL and opens the browser (or prints the URL when `--no-open` is passed); when running `spechatch board --local`, it renders the local repository's board & graph on `127.0.0.1` without requiring an Incubator server.
- [x] **AC-6:** **GIVEN** all child specs of `E-0009` are complete, **WHEN** running `make lint`, `make typecheck`, `uv run spechatch verify`, and `spechatch test run`, **THEN** all checks pass with zero errors, zero new runtime dependencies, and zero MCP tool count regressions (`11` full / `5` core).
