---
id: '000028'
kind: spec
title: Promote Brainstorm and Nice-to-Have Specs
status: done
version: 0.27.0
authors:
- ctasca
created: '2026-11-30 15:10'
updated: '2026-11-30 15:16'
files:
  - src/spechatch/specs.py
  - src/spechatch/cli.py
  - src/spechatch/mcp_server.py
  - src/spechatch/manpage.py
  - src/spechatch/completion.py
  - README.md
tests:
  required: true
  files:
    - tests/test_promote.py
---

# 000028 — Promote Brainstorm and Nice-to-Have Specs

## 1. Intent & Problem

Ideation specs (`brainstorm` / `BS-*` and `nice-to-have` / `NTH-*`) capture exploratory options, trade-offs, and backlog ideas. Once an idea is ready for implementation, developers currently have to manually create a new `spec` or `epic`, copy context across files, cross-link the two documents, and update the source document's status so it does not linger as an orphaned `draft`.

This specification introduces `spechatch promote <spec_id>` (and the matching `spechatch_promote` MCP tool) to perform this graduation cleanly in one command while preserving the full audit trail and never deleting or reusing spec IDs.

## 2. Scope & Non-Goals

### In Scope
- **Core helper `promote_spec()` in `src/spechatch/specs.py`:**
  - `PROMOTABLE_KINDS = ("brainstorm", "nice-to-have")` and `PROMOTE_TARGET_KINDS = ("spec", "epic")`.
  - Validates that the source spec exists, its `kind` is in `PROMOTABLE_KINDS`, the target kind (`to_kind`, default `"spec"`) is in `PROMOTE_TARGET_KINDS` and configured in `config.paths.kinds`, and that the source spec has not already been promoted (`promoted_to` frontmatter field) unless `force=True`.
  - Creates the target `spec` (or `epic`) via `create_spec(...)` carrying over `title` (unless overridden via `--title`) and `authors` (or `--author` / `SPECHATCH_AUTHOR`), plus optional `--epic`, `--depends-on`, `--version`, `--id`.
  - Injects `promoted_from: <source_id>` into the new spec's frontmatter and appends an `## Origin` section linking back to the source file and quoting its body context.
  - Updates the source spec's frontmatter in-place with `promoted_to: <new_id>`, `status: done` (or the first configured `complete` status), and `updated: <timestamp>`, and appends a `> Promoted to ...` back-link callout.
  - Returns `(source_record, target_record)`.
- **CLI Command `spechatch promote <spec_id>` in `src/spechatch/cli.py`:**
  - Registered under `LOCAL_COMMANDS`.
  - Arguments: `spec_id`, `--to {spec,epic}` (default `spec`), `--title`, `--epic`, `--depends-on`, `--version`, `--author`, `--remote`, `--force`, `--no-hooks`.
  - With `--remote`, atomically allocates the new target ID from the Incubator (`POST /ids` with `Idempotency-Key`), creates the target spec, updates the source spec, syncs `specs/ROADMAP.md`, and upserts both source and target specs to `/roadmap`.
  - Always syncs `specs/ROADMAP.md` after promotion.
- **MCP Tool `spechatch_promote` in `src/spechatch/mcp_server.py`:**
  - Exposes `promote(...)` on `SpechatchMCPToolset` and registers `spechatch_promote`, honoring `SPECHATCH_AUTHOR` and `SPECHATCH_INCUBATOR_AUTO_SYNC` with graceful local fallback.
- **Documentation & Shell Completion:**
  - Add `COMMAND_DOCS["promote"]` in `src/spechatch/manpage.py`.
  - Add `"promote"` to `_SPEC_ID_COMMANDS` in `src/spechatch/completion.py`.
  - Document `spechatch promote` and `spechatch_promote` in `README.md`.
- **Tests (`tests/test_promote.py`):**
  - Promoting `BS-*` to `spec` and `NTH-*` to `epic`.
  - Double-promote guard (`SpecError`) and `--force` override.
  - Rejection of non-promotable kinds (`spec`, `bugfix`, etc.).
  - CLI `run_cli(["promote", ...])` and MCP `toolset.promote(...)` integration.
  - `verify_repository()` passing in `strict` mode after promotion.

### Non-Goals
- Deleting or renaming the source brainstorm/nice-to-have file (IDs and history are strictly immutable).
- Promoting `bugfix`, `hotfix`, `epic`, or `spec` kinds.

## 3. Acceptance Criteria

- [x] `spechatch promote BS-0001` creates a new `spec` with `promoted_from: BS-0001`, updates `BS-0001` with `promoted_to: <new_id>` and `status: done`, and syncs `specs/ROADMAP.md`.
- [x] `spechatch promote NTH-0001 --to epic` creates a new `epic` (`E-XXXX`) with `promoted_from: NTH-0001`.
- [x] Re-promoting an already-promoted spec fails with a clear error unless `--force` is passed.
- [x] Attempting to promote a non-promotable kind (`spec`, `bugfix`, etc.) fails with a clear error.
- [x] `spechatch_promote` MCP tool works locally and honors `SPECHATCH_INCUBATOR_AUTO_SYNC`.
- [x] `spechatch verify` passes in `strict` mode after promotion, and `tests/test_promote.py` + `tests/test_cli_help_and_man.py` + `tests/test_readme_docs.py` all pass.
