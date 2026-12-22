# 000124 — Technical Plan

## 1. Architecture & Modules

- **`src/spechatch/specs.py` (or `src/spechatch/clarify.py` reuse)**
  - Add `TransitionResult` dataclass and `transition_spec_status(config, cwd, spec_id, new_status, *, force=False) -> TransitionResult`.
  - Reuse `_set_frontmatter_status` (or extract to a shared helper in `specs.py` imported by `clarify.py`) to update `status:` and `updated:` cleanly without disturbing YAML comments or markdown body.
  - Validate against `config.statuses.definitions`, `config.statuses.by_kind`, `config.statuses.transitions` (bypassed only when `force=True`), and `requires_no_ambiguity` (via `audit_spec_clarity`, bypassed only when `force=True`).
  - Regenerate `specs/ROADMAP.md` via `sync_roadmap(config, cwd)` after updating frontmatter.
- **`src/spechatch/cli.py`**
  - Register `spechatch transition <spec_id> <status>` subcommand (`--force`, `--remote` / `--no-remote`, `--json`) wired to `transition_spec_status` + optional Incubator `upsert_roadmap` (mirroring `clarify` / `step` auto-sync behavior).
- **`src/spechatch/mcp_server.py`**
  - Add `SpechatchToolset.transition(spec_id, status, force=False, remote=None)` calling `transition_spec_status` and auto-syncing via `client.upsert_roadmap`.
  - Extend `spechatch_spec_lifecycle` `action` Literal to include `"transition"` and add optional `status: str | None = None` parameter with concise `>= 20`-char description so full/core schema char budgets stay well below `18,500` / `8,500`.
- **`src/spechatch/agents.py`**
  - Update `_render_skill_sdd` (`spechatch-driven-development`) and `_render_rule_incubator_lifecycle` (`spechatch-incubator-lifecycle.md`) to direct agents to use `spechatch_spec_lifecycle(action="transition", ...)` / `spechatch transition` on every status change.
  - Run `spechatch skills sync` and `spechatch rules sync` to update `.agents/` and `.cursor/rules/`.
- **`src/spechatch/board_local.py` & `src/spechatch/incubator/static/board.js`**
  - Add `compute_local_board_fingerprint(config, cwd) -> str` using SHA-256 over sorted `(rel_posix_path, st_mtime_ns, st_size)` for `*.md` under `specs_dir` and `decisions_dir`.
  - Include `"fingerprint"` in `build_local_board_data()` and expose `GET /api/spechatch/v1/projects/{slug}/board/fingerprint` on `create_local_board_server()`.
  - In `board.js`, store `state.localFingerprint`, start `startLocalPoll()` (2000ms interval, skips when `document.hidden`) once `state.localMode === true`, and call `fetchBoardData(null)` only when the fingerprint changes.

## 2. Data Contracts & Dependencies

- **CLI:** `spechatch transition <spec_id> <status> [--force] [--remote | --no-remote] [--json]`
- **MCP:** `spechatch_spec_lifecycle(action="transition", spec_id="000124", status="in_progress", force=False, remote=None)` -> JSON with `spec_id`, `previous_status`, `status`, `changed`, `requires_human_approval`, `roadmap_updated`, `synced_remote`, `auto_synced`, optional `warning`.
- **Local Board HTTP:** `GET /api/spechatch/v1/projects/{slug}/board/fingerprint` -> `200 OK`, `application/json`, `{"fingerprint": "<sha256-hex>"}`.
- **Zero new dependencies:** Stdlib `hashlib`, `os.stat`, and vanilla JS `setInterval` + `fetch`.

## 3. Test Strategy

- **`tests/test_spec_transition.py`** (new): Unit & CLI tests for `transition_spec_status` and `spechatch transition` covering happy path, idempotency, unknown status, `by_kind` restriction, `transitions` graph enforcement + `--force`, `requires_no_ambiguity` gate, offline mode, and Incubator auto-sync mock.
- **`tests/test_mcp_server.py`**: Tests for `spechatch_spec_lifecycle(action="transition", ...)` (success, missing `status`, validation error) plus existing 11-tool / `18,500`-char / `8,500`-char / `>= 20`-char description budget guards.
- **`tests/test_agents_sync.py`**: Verify updated `spechatch-driven-development` and `spechatch-incubator-lifecycle.md` templates include transition guidance.
- **`tests/test_board_ui_and_cli.py`**: Test `compute_local_board_fingerprint`, `GET /api/spechatch/v1/projects/{slug}/board/fingerprint` changing on spec edit, and `board.js` `startLocalPoll` / `localFingerprint` tokens with zero-XSS compliance.
