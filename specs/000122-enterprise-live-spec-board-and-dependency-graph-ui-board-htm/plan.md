# 000122 — Technical Plan

## 1. Architecture & Modules

1. **`src/spechatch/incubator/static/board.html`, `board.css`, `board.js`**
   - Enterprise-grade zero-build-step frontend:
     - `board.html`: Clean semantic shell linking `/ui/static/board.css` and `/ui/static/board.js` (zero inline scripts/styles).
     - `board.css`: Enterprise dark & light CSS custom properties, 1px hairline borders, status accent palette, spec-kind badge palette, sticky Kanban columns, collapsible Done column, SVG DAG canvas, smooth slide-out inspector drawer, and subtle SSE pulse keyframe animation.
     - `board.js`: Pure ES2020 IIFE using strictly `document.createElement`, `document.createElementNS`, `.textContent`, `.addEventListener`, and `new URL()` protocol validation (`http:`/`https:` only). Implements `[ Board | Graph | Decisions ]` views, KPI strip, instant `/` search, epic/kind/regressed/leased filters, layered SVG DAG with Bezier dependency arrows + pan/zoom/fit + hover lineage highlighting, right-hand inspector drawer (`Esc` to close, copy-ID), live `EventSource` SSE auto-refresh with pulse indicator, and CSRF-guarded `Sign out` (`X-SpecHatch-Board: 1`).
2. **`src/spechatch/board_local.py`** *(new)*
   - `build_local_board_data(config, cwd) -> dict[str, Any]`: Builds the exact same JSON schema as Incubator's `BoardDataResponse` from local `discover_specs()` + `collect_decisions()`.
   - `create_local_board_server(config, cwd, *, port=0)`: Stdlib `http.server.ThreadingHTTPServer` bound strictly to `127.0.0.1` serving `board.html`, `board.js`, `board.css`, and `/api/spechatch/v1/projects/{slug}/board/data` with the exact same strict zero-`unsafe-inline` CSP & security headers (`local_mode: true` flag so UI shows `Local` badge instead of opening SSE).
3. **`src/spechatch/client.py`**
   - Add `IncubatorClient.create_board_session(project_slug, *, ttl_seconds=7200, view="board")`.
4. **`src/spechatch/cli.py`**
   - Add `board` subcommand (alphabetically ordered!) with `--view`, `--no-open`, `--ttl`, `--local`, `--port`, `--json`.
5. **Docs & Epic Close-out**
   - Regenerate `docs/cli-reference.md` via `uv run spechatch man --markdown -o docs/cli-reference.md`.
   - Document `spechatch board` & board endpoints in `docs/incubator-setup.md` and `README.md`.
   - Mark `000122` and parent Epic `E-0009` `done`.

## 2. Data Contracts & Dependencies

- Zero new Python or JS dependencies.
- Local and Incubator modes share the identical `BoardDataResponse` JSON contract and identical `board.html`/`board.js`/`board.css` assets.

## 3. Test Strategy

- `tests/test_board_ui_and_cli.py` *(new)*:
  - Zero-XSS static audit test scanning `board.html`, `board.js`, `board.css` for forbidden DOM/script sinks.
  - UI feature verification (Board/Graph/Decisions views, status + kind classes, SSE EventSource, `X-SpecHatch-Board` logout header, `noopener noreferrer`).
  - `spechatch board --no-open --view graph --json` CLI test bridged to live `TestClient` Incubator.
  - `build_local_board_data()` & loopback `127.0.0.1` local board server test (verifying strict CSP headers, `/board/data` JSON, and path-traversal `404`).
- `tests/test_readme_docs.py`: Verifies `docs/cli-reference.md` sync, `README.md <= 320` lines, and zero emojis.
