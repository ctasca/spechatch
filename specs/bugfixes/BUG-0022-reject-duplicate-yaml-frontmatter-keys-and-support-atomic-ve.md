---
id: BUG-0022
kind: bugfix
title: Reject Duplicate YAML Frontmatter Keys and Support Atomic Version on Transition
status: done
version: 0.139.3
created: 2026-12-31 10:39
updated: '2026-12-31 10:54'
tests:
  required: true
  files:
  - tests/test_bug0022_frontmatter_and_transition.py
  - tests/test_concurrent_mcp_incubator_simulation.py
scope:
- src/spechatch/specs.py
- src/spechatch/cli/_parsers_core.py
- src/spechatch/cli/specs.py
- src/spechatch/mcp_server.py
---

# BUG-0022 — Reject Duplicate YAML Frontmatter Keys and Support Atomic Version on Transition

## 1. Bug Summary & Reproduction Steps

1. Open a spec or hotfix file in an IDE, edit its YAML frontmatter to add `version: 0.139.2`, and immediately call `spechatch_spec_lifecycle(action="transition", spec_id=..., status="done")` (or `spechatch transition <id> done`).
2. Because `transition` rewrites the same file on disk right after the editor edit, IDE diff buffers can re-apply the `+version:` hunk, producing duplicate `version:` lines in YAML frontmatter:
   ```yaml
   status: done
   version: 0.139.2
   version: 0.139.2
   ```
3. Run `spechatch verify`: `yaml.safe_load()` silently overwrites the first `version:` key with the second and reports **0 findings**, letting duplicate frontmatter keys slip through unnoticed.

## 2. Root Cause

1. **Silent duplicate keys in `parse_frontmatter()`:** `src/spechatch/specs.py` calls PyYAML's default `yaml.safe_load()`, which silently discards earlier keys when a mapping contains duplicate keys.
2. **Two-step write on `transition`:** `transition_spec_status()`, `spechatch transition`, and `spechatch_spec_lifecycle(action="transition")` do not accept an optional `version` argument, forcing callers and AI agents to manually edit `version:` in frontmatter right before calling `transition`.

## 3. Proposed Fix

1. **Reject duplicate YAML keys (`src/spechatch/specs.py`):** Add a lightweight `_UniqueKeySafeLoader(yaml.SafeLoader)` used by `parse_frontmatter()` that raises `yaml.constructor.ConstructorError` (`Duplicate frontmatter key '<key>'`) whenever any YAML mapping contains a repeated key. Because `_parse_spec_file()` catches `yaml.YAMLError`, `discover_specs()`, `spechatch verify`, and `spechatch doctor` automatically fail with a clear error message.
2. **Atomic `version` on transition (`specs.py`, `cli/_common.py`, `cli/specs.py`, `mcp_server.py`):**
   - Extend `set_frontmatter_status()` and `transition_spec_status()` with optional `version: str | None = None` to update or insert `version: <ver>` atomically in the same single write as `status:` and `updated:` (never duplicating an existing `version:` line).
   - Add `--version` to `spechatch transition <id> <status> [--version <ver>]`.
   - Reuse the existing `version` parameter on `spechatch_spec_lifecycle` for `action="transition"` (zero change to MCP tool count or schema character budget).

## 4. Regression Test & Acceptance Criteria

- [x] **AC-1:** **GIVEN** a spec file with duplicate `version:` (or any repeated YAML key) in its frontmatter, **WHEN** `parse_frontmatter()`, `discover_specs()`, or `spechatch verify` runs, **THEN** parsing fails with a clear `Duplicate frontmatter key` error and `spechatch verify` returns `passed=False`.
- [x] **AC-2:** **GIVEN** a spec in `in_review` (either without `version:` or with an older `version:`), **WHEN** `transition_spec_status(..., "done", version="0.139.2")` or `spechatch transition <id> done --version 0.139.2` runs, **THEN** `status: done` and a single `version: 0.139.2` line are written atomically in one pass with zero duplicate keys.
- [x] **AC-3:** **GIVEN** `spechatch_spec_lifecycle(action="transition", spec_id=..., status="done", version="0.139.2")`, **WHEN** invoked via MCP, **THEN** the spec transitions to `done` with `version: 0.139.2` written atomically, `specs/ROADMAP.md` and Incubator stay in sync, and MCP tool count / schema budgets remain unchanged.
- [x] **AC-4:** **GIVEN** multi-developer concurrent MCP sessions in `tests/test_concurrent_mcp_incubator_simulation.py` (per `DEC-0001`), **WHEN** developers transition specs to `done` with `version` via `spechatch_spec_lifecycle`, **THEN** all concurrent operations succeed across SQLite, PostgreSQL, MySQL, and MariaDB with zero duplicate frontmatter keys.
