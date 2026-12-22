---
id: '000124'
kind: spec
title: Spec Status Transition Action, Skill Sync Guidance, and Local Board Live Refresh
status: done
depends_on:
- '000122'
version: 0.113.0
created: 2026-12-22 14:00
updated: '2026-12-22 14:12'
tests:
  required: true
  files:
  - tests/test_spec_transition.py
  - tests/test_mcp_server.py
  - tests/test_board_ui_and_cli.py
  - tests/test_agents_sync.py
---

# 000124 — Spec Status Transition Action, Skill Sync Guidance, and Local Board Live Refresh

## 1. Intent & Problem

Currently, transitioning a specification through active lifecycle statuses (`approved`, `in_progress`, `in_review`, `blocked`, `done`) requires hand-editing the `status:` field in `specification.md` frontmatter and remembering to manually invoke `spechatch roadmap sync` or `spechatch_spec_lifecycle(action="step")`. When an agent or developer edits `status: in_progress` directly without syncing, the Incubator never receives an upsert and never emits an SSE event — leaving the card stuck in the **Clarified** column on the Live Spec Board until a much later sync.

In addition, offline `--local` Spec Boards (`spechatch board --local`) currently disable SSE and never detect disk changes under `specs/`, forcing users to click **Refresh** manually to see cards move between columns.

This specification introduces:
1. A first-class, offline-first **status transition** operation (`spechatch transition <id> <status>` CLI and `spechatch_spec_lifecycle(action="transition", spec_id=..., status=...)` MCP action) that validates transitions, updates frontmatter + `specs/ROADMAP.md`, and auto-syncs to Incubator in one atomic step.
2. Updated bundled SDD skill (`spechatch-driven-development`) and lifecycle rule (`spechatch-incubator-lifecycle.md`) instructing agents to use the `transition` tool on every status change.
3. Lightweight fingerprint-based auto-refresh for `--local` Spec Boards so cards move automatically in real time when local spec files change on disk.

## 2. Scope & Non-Goals

### In Scope
- Core helper `transition_spec_status(config, cwd, spec_id, new_status, *, force=False)` validating `statuses.definitions`, `statuses.by_kind`, `statuses.transitions`, and `requires_no_ambiguity`, updating frontmatter (`status:` and `updated:`), and regenerating `specs/ROADMAP.md`.
- CLI command `spechatch transition <spec_id> <status>` supporting `--force`, `--remote` / `--no-remote`, and `--json`, working offline-first and auto-syncing to Incubator when enabled.
- MCP action `action="transition"` on existing `spechatch_spec_lifecycle` with optional `status: str | None = None` parameter (`>= 20`-char description), keeping the MCP surface at **11 tools (`full`) / 5 tools (`core`)** within `<= 18,500` / `<= 8,500` schema character budgets.
- Bundled skill (`_render_skill_sdd`) and rule (`_render_rule_incubator_lifecycle`) updates in `src/spechatch/agents.py` plus synchronized `.agents/` and `.cursor/rules/` files.
- Lightweight `GET /api/spechatch/v1/projects/{slug}/board/fingerprint` endpoint (stat-only `mtime_ns`/`size` hash over `specs/` and `decisions/` `*.md` files) and `fingerprint` field in `build_local_board_data()` (`src/spechatch/board_local.py`).
- Lightweight local polling in `src/spechatch/incubator/static/board.js` when `state.localMode === true` (pauses while `document.hidden`, re-fetches `/board/data` only when `fingerprint` changes).
- Automated tests covering CLI, MCP action & schema budget, bundled skill/rule sync, and `--local` board fingerprint & auto-refresh assets.

### Out of Scope
- Adding new top-level MCP tools beyond the 11-tool budget.
- Adding a third-party file-watcher dependency (`watchdog`, etc.) — `--local` board uses stdlib `os.stat` fingerprinting only.
- Bypassing human approval checkpoints for human-gated statuses (`approved`, `done`); agents must still obtain human confirmation before calling `transition` into human-gated statuses.
- Changes to Incubator database schema or SSE wire protocol.

## 3. Acceptance Criteria

- [x] **AC-1:** **GIVEN** an existing spec (e.g., `000001` in status `clarified`) in a valid SpecHatch workspace, **WHEN** a user runs `spechatch transition 000001 in_progress` (or calls `spechatch_spec_lifecycle(action="transition", spec_id="000001", status="in_progress")`), **THEN** the spec's primary file frontmatter updates `status` to `in_progress` and refreshes `updated`, `specs/ROADMAP.md` is regenerated with the new status, and when Incubator `auto_sync` is enabled (or `remote=True`) the spec is upserted to Incubator so the Live Spec Board moves the card immediately.
- [x] **AC-2:** **GIVEN** a project configuration with `statuses.definitions`, optional `statuses.by_kind`, optional `statuses.transitions`, and `requires_no_ambiguity=True` on `clarified`, **WHEN** `transition` is invoked with an undeclared status, a status disallowed for the spec's kind, a disallowed transition edge (without `--force`/`force=True`), or a target requiring zero ambiguity while `[NEEDS CLARIFICATION]` markers remain, **THEN** the operation fails with a clear error message, makes zero file edits, and exits non-zero (CLI) or returns an error payload (MCP).
- [x] **AC-3:** **GIVEN** the native MCP server (`full` and `core` profiles) after adding `action="transition"` and `status` to `spechatch_spec_lifecycle`, **WHEN** the MCP tool schemas are inspected, **THEN** the tool count remains **11 (`full`) / 5 (`core`)**, total schema size stays `<= 18,500` (`full`) and `<= 8,500` (`core`), and every parameter description is `>= 20` characters.
- [x] **AC-4:** **GIVEN** the bundled `spechatch-driven-development` skill and `spechatch-incubator-lifecycle.md` rule generated by `src/spechatch/agents.py`, **WHEN** synced via `spechatch skills sync` and `spechatch rules sync`, **THEN** both explicitly instruct agents to use `spechatch_spec_lifecycle(action="transition", ...)` / `spechatch transition` on every status change (`approved`, `in_progress`, `in_review`, `done`) rather than hand-editing `status:` without syncing.
- [x] **AC-5:** **GIVEN** a `--local` Spec Board server (`create_local_board_server`), **WHEN** a client requests `GET /api/spechatch/v1/projects/{slug}/board/fingerprint`, **THEN** the server returns `200 OK` with `{"fingerprint": "<hex>"}` computed from `specs/` and `decisions/` file stats, the fingerprint changes immediately when any spec file is modified or created on disk, and `board.js` polls this endpoint in `localMode` (skipping while `document.hidden`) and triggers `fetchBoardData(null)` only on fingerprint change while maintaining zero-XSS and strict `LOCAL_BOARD_CSP` compliance.

## 4. Edge Cases, Empty States & Error Handling

- **Idempotent transition (same status):** Transitioning a spec to its current status succeeds cleanly without error, updates `ROADMAP.md` / Incubator if out of sync, and reports `changed: false` (or `previous_status == status`).
- **Missing `status` argument in MCP:** Calling `spechatch_spec_lifecycle(action="transition", spec_id="000001")` without `status` raises a clear `ValueError` ("Parameter 'status' is required when action='transition'.").
- **Unknown spec ID:** Returns a clear not-found error without modifying any files or roadmap.
- **Offline / unreachable Incubator with `auto_sync=true`:** Local frontmatter and `specs/ROADMAP.md` still succeed; remote sync failure degrades gracefully to a `warning` (matching `spechatch_clarify` / `spechatch_new_spec` auto-sync semantics), while explicit `remote=True` / `--remote` surfaces the error.
- **Empty `specs/` directory in `--local` board:** `compute_local_board_fingerprint()` returns a deterministic digest without raising `FileNotFoundError`.
- **Transient fetch failure during local polling:** `board.js` catches network errors silently (e.g., if the local server restarts) without crashing or clearing the rendered board.

## 5. Clarifications / Open Questions

- None. All transition validation rules, MCP schema budget constraints, skill/rule updates, and `--local` board fingerprint polling semantics are fully specified.
