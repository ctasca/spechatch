---
id: '000122'
kind: spec
title: Enterprise Live Spec Board and Dependency Graph UI (board.html/js/css) and
  spechatch board CLI
status: done
version: '0.111.0'
epic_id: E-0009
depends_on:
- '000121'
created: 2026-12-22 12:43
updated: '2026-12-22 12:43'
tests:
  required: true
  paths:
  - tests/test_board_ui_and_cli.py
  - tests/test_readme_docs.py
---

# 000122 — Enterprise Live Spec Board & Dependency Graph UI (`board.html`/`board.js`/`board.css`) and `spechatch board` CLI

## 1. Intent & Problem

Child Spec 1 (`000121`) delivered the security-hardened Incubator board auth handshake, DB-backed single-use tickets, project-scoped `HttpOnly` cookies, strict zero-`unsafe-inline` CSP, `/board/data` JSON API, and cookie-authenticated `/events` SSE stream.

Child Spec 2 (`000122`) completes Epic `E-0009` by delivering:
1. An **enterprise-grade, zero-build-step interactive Spec Board & Dependency Graph UI** (`board.html`, `board.js`, `board.css` — zero Jinja2, zero Node/React, zero external CDNs, CI-enforced zero-XSS DOM construction).
2. The **`spechatch board`** CLI command (supporting Incubator launch via `POST /board/session` + `webbrowser.open()`, `--view board|graph`, `--no-open`, `--ttl`, and `--local` offline preview on a temporary `127.0.0.1` server using the exact same static UI).
3. Updated CLI reference, Incubator docs, and `README.md`, plus automated zero-XSS static security tests and CLI/local-server tests.

## 2. Scope & Non-Goals

### In Scope
- **Enterprise Static UI (`src/spechatch/incubator/static/{board.html,board.js,board.css}`):**
  - **Visual Design:** Linear / GitHub Projects enterprise aesthetic with cohesive dark (default) and light themes (`#6366f1` indigo brand accent, 1px hairline borders, crisp system-UI + monospace typography, zero decorative Unicode emojis — crisp monochrome inline SVGs built via `createElementNS` only).
  - **Dual Color Coding (Status + Spec Kind):**
    - **Status:** 3px left accent stripe + soft tinted status pill + column header dot (`draft` slate, `clarified` indigo, `approved` cyan, `in_progress` amber, `done` emerald, `blocked`/regressed rose, `wont_fix`/`abandoned` muted, deterministic fallback for custom statuses).
    - **Spec Kind:** Distinct subtle tinted kind badge + monochrome SVG icon next to monospace ID (`epic` purple, `spec` indigo, `bugfix` orange, `hotfix` rose, `brainstorm` teal, `nice-to-have` sky, `code-review` slate, `decision` violet).
  - **Executive Header & KPI Strip:** Project name + version badge, `Live ●` / `Local` / `Reconnecting…` SSE badge, `[ Board | Graph | Decisions ]` segmented view switcher, instant search (`/` shortcut), filter pills (Epic selector, Kind selector, `Regressed only`, `Leased only`), dark/light theme toggle, `Refresh` button, and `Sign out` button (`POST /board/logout` with `X-SpecHatch-Board: 1`). Compact KPI strip showing Total Specs, Completion %, In Progress, Regressed, and Active Leases.
  - **Board View (Default):** Horizontal Kanban columns matching `data.statuses`, sticky column headers with live counts, collapsible `Done` column (auto-collapsed when >10 done items so active work dominates the viewport), rich cards showing ID, kind badge, title, status pill, epic badge, task progress bar, test health dot, active lease badge, and external tracker chips.
  - **Graph View (`#view=graph` or switcher):** Layered SVG DAG grouping specs by topological depth / epic, rendering crisp curved `depends_on` (solid) and `epic` (dashed) arrows, hover upstream/downstream lineage highlighting (dimming unrelated nodes), and interactive pan/zoom/fit-to-screen/reset controls.
  - **Decisions View:** Clean card grid of `DEC-*` records showing status badge, choice, rejected alternatives, rationale, scope globs, and linked specs.
  - **Slide-Out Inspector Drawer:** Click any card/node to open a smooth right-hand detail panel (`Esc` to close) with copy-ID button, full title, status & kind badges, version, owner, tasks progress, test health, active lease TTL, clickable external tracker links (strictly `http:`/`https:` validated via `new URL()`, `rel="noopener noreferrer" target="_blank"`), dependencies (`depends_on`), and `closed_reason`.
  - **Live Real-Time SSE Updates:** Opens `EventSource("/api/spechatch/v1/projects/{slug}/events?replay=0")` in Incubator mode; refreshes `/board/data` on `spec.*`, `lease.*`, `test.*`, `spec.linked`, `spec.unlinked`, and `decision.*` events and pulses updated cards cleanly; auto-reconnects if dropped.
  - **Zero-XSS Security Contract (CI-Enforced):** Zero `innerHTML`, `outerHTML`, `insertAdjacentHTML`, `document.write`, `eval`, `new Function`, inline `<script>`/`<style>`, inline `on*=` attributes, or `javascript:` URIs across `board.html`, `board.js`, and `board.css`.
- **Incubator Client (`src/spechatch/client.py`):**
  - Add `create_board_session(project_slug, *, ttl_seconds=7200, view="board")` calling `POST /api/spechatch/v1/projects/{slug}/board/session`.
- **Local Board Builder & Offline Preview Server (`src/spechatch/board_local.py`):**
  - Build the exact same `BoardDataResponse`-compatible JSON directly from local `discover_specs()` + `collect_decisions()` + `config` with zero Incubator server required.
  - Serve `board.html`, `board.js`, `board.css`, and `/api/spechatch/v1/projects/{slug}/board/data` on a loopback-only `127.0.0.1` ephemeral port (with the same strict CSP & security headers!) when `spechatch board --local` is invoked.
- **CLI Command (`src/spechatch/cli.py`, alphabetically sorted):**
  - Add `spechatch board [--view board|graph] [--no-open] [--ttl SECONDS] [--local] [--port PORT] [--json]` (also registered in `LOCAL_COMMANDS` / `INCUBATOR_COMMANDS` and `docs/cli-reference.md` via `spechatch man --markdown -o docs/cli-reference.md`).
- **Docs & Wheel Packaging:**
  - Ensure `src/spechatch/incubator/static/*` is included in the built wheel (`pyproject.toml` / `uv_build`), update `docs/cli-reference.md`, `docs/incubator-setup.md`, and `README.md`.

### Out of Scope
- Editing/mutating specs from the browser (strictly read-only).
- Adding Jinja2, Node.js, or any third-party Python/JS packages.
- Adding new MCP tools (stays at `11` full / `5` core).
- Syncing `../spechatch-site` automatically (remind user per workspace rule).

## 3. Acceptance Criteria (BDD)

- [x] **AC-1:** **GIVEN** `src/spechatch/incubator/static/{board.html,board.js,board.css}`, **WHEN** scanned by an automated zero-XSS static security test in `tests/test_board_ui_and_cli.py`, **THEN** zero unsafe sinks (`innerHTML`, `outerHTML`, `insertAdjacentHTML`, `document.write`, `eval(`, `new Function`, inline `<script>`/`<style>`, `on*=` attributes, `javascript:`) exist and all external URLs are validated to `http:`/`https:` with `noopener noreferrer`.
- [x] **AC-2:** **GIVEN** the static UI assets, **WHEN** inspecting `board.html`, `board.js`, and `board.css`, **THEN** they implement the enterprise dark/light Kanban Board (collapsible `done`, status + kind dual color coding, KPI strip, search/filters, slide-out inspector drawer), `[ Board | Graph | Decisions ]` view switcher with SVG DAG + pan/zoom + hover lineage highlighting, live SSE auto-updates, and `Sign out` (`X-SpecHatch-Board: 1`).
- [x] **AC-3:** **GIVEN** an Incubator-configured workspace, **WHEN** running `spechatch board --no-open --view graph --ttl 3600` (and `--json`), **THEN** the CLI calls `POST /api/spechatch/v1/projects/{slug}/board/session` with its Bearer key, prints the one-time `launch_url` (never containing the API key), and opens the browser via `webbrowser.open()` when `--no-open` is omitted.
- [x] **AC-4:** **GIVEN** a local-only repository with specs and decisions and zero Incubator server, **WHEN** building local board data via `build_local_board_data()` or serving via `spechatch board --local`, **THEN** the loopback `127.0.0.1` server serves `board.html`, `board.js`, `board.css`, and `/board/data` with the same strict CSP & security headers and accurate local spec/decision/link/edge data.
- [x] **AC-5:** **GIVEN** `docs/cli-reference.md`, `docs/incubator-setup.md`, `README.md`, and Epic `E-0009`, **WHEN** running `make format && make typecheck && uv run spechatch verify` and `spechatch test run`, **THEN** all tests pass with zero errors, `docs/cli-reference.md` matches `spechatch man --markdown`, `000122` and parent Epic `E-0009` both reach `done`, and MCP tool count remains `11` full / `5` core.

## 4. Edge Cases, Empty States & Error Handling

- **Empty repository / project (0 specs):** Board renders a clean empty-state card instead of broken columns or NaN completion percentages (`0%`).
- **Large `Done` column (>10 specs):** Defaults to collapsed with a one-click expand toggle so active specs (`draft`, `clarified`, `approved`, `in_progress`) remain immediately visible.
- **Unreachable Incubator or missing `SPECHATCH_URL`/`SPECHATCH_API_KEY`:** `spechatch board` exits `1` with a clear actionable hint suggesting `spechatch board --local` for offline preview.
- **SSE unavailable (e.g. `--local` mode):** UI detects local mode cleanly (displays `Local` pill instead of `Reconnecting…` error loop).

## 5. Clarifications / Open Questions

- None. All UI, security, CLI, local-preview, and docs requirements are fully defined.
