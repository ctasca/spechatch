---
id: '000135'
kind: spec
title: Selective Upstream Invalidation (needs_revalidation) on depends_on Edges
status: done
version: 0.124.0
created: 2026-12-24 09:54
updated: '2026-12-24 10:07'
tests:
  required: true
  files:
    - tests/test_upstream_invalidation.py
    - tests/test_concurrent_mcp_incubator_simulation.py
    - tests/test_readme_docs.py
promoted_from: BS-0007
---

# 000135 — Selective Upstream Invalidation (`needs_revalidation`) on `depends_on` Edges

## 1. Intent & Problem

SpecHatch models spec dependencies via `depends_on:` frontmatter, `compute_content_hash()`, `spechatch_epic(action="next")`, and the Live Spec Board **Graph** view. However, when an upstream spec is revised (`spechatch revise <id>`) or edited, downstream specs referencing it in `depends_on:` are not automatically flagged as stale (`needs_revalidation`).

Spec `000135` adds deterministic, incremental-build **Selective Upstream Invalidation**: downstream specs record `upstream_hashes` in their Git-tracked YAML frontmatter; whenever an upstream dependency's content hash diverges, only the affected downstream specs (direct by default, or opt-in `transitive` BFS) are flagged `needs_revalidation` across `spechatch verify`, `spechatch_context`, `spechatch_epic`, `specs/ROADMAP.md`, and the Live Spec Board (`Board` badge + `Graph` stale edge highlight) — without disturbing unrelated branches or adding a 12th MCP tool.

## 2. Scope & Non-Goals

### In Scope
- **Config (`src/spechatch/config.py`, `docs/project-config-reference.md`):**
  - Add `invalidation_depth: Literal["direct", "transitive"] = "direct"` and `block_stale_done: bool = False` to `VerifyConfig`.
- **Frontmatter & Deterministic Staleness Engine (`src/spechatch/specs.py`):**
  - Allow optional `upstream_hashes: dict[str, str]` in `SpecFrontmatter` (`{ "<dep_id>": "<16-char-sha256>" }`) and expose `upstream_hashes` on `SpecRecord`.
  - Add `compute_upstream_invalidation(specs, *, depth="direct") -> dict[str, list[str]]` returning `{downstream_id: [stale_upstream_ids...]}` with cycle-safe traversal (`direct` checks immediate `depends_on` whose recorded hash differs from current `content_hash`; `transitive` cascades via BFS to downstream dependents of any stale spec).
  - Add `revalidate_spec(spec_id, config, cwd) -> tuple[SpecRecord, dict[str, str]]` which stamps/refreshes `upstream_hashes` in the spec's YAML frontmatter to the current `compute_content_hash()` of each `depends_on` target.
  - Auto-stamp `upstream_hashes` on `transition_spec_status()` when entering `approved` or `in_progress` if the spec has `depends_on` and has not yet recorded hashes for those dependencies; if `config.verify.block_stale_done` is `True` and `new_status == "done"` while `stale_upstream_ids` is non-empty, raise `SpecError` instructing the developer to run `spechatch revalidate <id>`.
- **CLI & Docs (`src/spechatch/cli.py`, `src/spechatch/manpage.py`, `docs/cli-reference.md`):**
  - Add `spechatch revalidate <spec_id...>` (`--json`, `--all-stale`) to refresh `upstream_hashes` on one or more specs (and sync `ROADMAP.md` / Incubator when `auto_sync=on`).
- **Surfacing (`verify.py`, `mcp_server.py`, `roadmap.py`, `epic_local.py`):**
  - `spechatch verify`: emit `upstream_needs_revalidation` finding (`warning` by default; `error` only if `block_stale_done` is enabled and a `done` spec is stale).
  - `spechatch_context`: include `stale_specs` summary (and `needs_revalidation` + `stale_upstream_ids` on `spec` when focused) with **zero new MCP tools** (11 `full` / 5 `core` preserved).
  - `specs/ROADMAP.md`: append a compact `⚠ stale` indicator on affected spec rows when `stale_upstream_ids` is non-empty.
- **Live Spec Board & Incubator (`board_local.py`, `routes_board.py`, `routes_ledger.py`, `board.js`, `board.css`):**
  - Compute `needs_revalidation: bool` and `stale_upstream_ids: list[str]` on board nodes (both `--local` and Incubator `/board/data`, using `upstream_hashes` / upstream `content_hash` comparison) and `stale: bool` on affected `depends_on` edges.
  - Render an amber **`Needs Revalidation`** badge on affected cards (overlay like `regressed`, no new Kanban column) and highlight stale dependency edges in the **Graph** view.
  - Publish post-commit `spec.needs_revalidation` SSE event on Incubator `revise` when downstream dependents exist (strictly after DB commit per `HF-0027`).
- **Multi-Dev Concurrency (`tests/test_concurrent_mcp_incubator_simulation.py`):**
  - Verify upstream `revise` triggers downstream `needs_revalidation` visibility cleanly without corrupting unrelated branches or SSE streams.

### Out of Scope
- `DEC-*` architectural decision scope invalidation (deferred to a follow-up).
- Adding a dedicated Kanban column for `needs_revalidation`.
- Adding a 12th MCP tool.

## 3. Acceptance Criteria

- [x] **AC-1:** **GIVEN** a spec `000002` with `depends_on: ["000001"]`, **WHEN** `000002` transitions to `approved`/`in_progress` (or `spechatch revalidate 000002` runs), **THEN** `upstream_hashes: { "000001": "<16-char-hash>" }` is stamped in `000002`'s YAML frontmatter; **WHEN** `000001` is subsequently revised or edited, **THEN** `compute_upstream_invalidation()` flags `000002` (and in `transitive` mode, `000003` depending on `000002`) without flagging unrelated specs.
- [x] **AC-2:** **GIVEN** a stale downstream spec, **WHEN** `spechatch verify`, `spechatch_context`, and `spechatch roadmap sync` execute, **THEN** `verify` emits `upstream_needs_revalidation` (warning by default), `spechatch_context` surfaces `needs_revalidation` & `stale_upstream_ids`, `specs/ROADMAP.md` marks the stale row, and when `verify.block_stale_done: true`, transitioning to `done` is blocked until `spechatch revalidate <id>` clears staleness.
- [x] **AC-3:** **GIVEN** local or Incubator Live Spec Board data with stale downstream specs, **WHEN** `/board/data` renders, **THEN** affected nodes carry `needs_revalidation: true` + `stale_upstream_ids`, affected `depends_on` edges carry `stale: true`, `board.js` renders the `Needs Revalidation` badge + highlighted Graph edge, and Incubator `revise` publishes post-commit `spec.needs_revalidation` SSE.
- [x] **AC-4:** **GIVEN** all changes implemented for `000135`, **WHEN** `make lint`, `make typecheck`, `spechatch_security(mode="audit")`, `spechatch_verify(mode="all", strict=True)`, and `spechatch_test_run(remote=True)` execute, **THEN** all checks pass with zero errors and `000135` tests are attributed cleanly.

## 4. Edge Cases, Empty States & Error Handling

- **Cycles in `depends_on:`:** `compute_upstream_invalidation()` tracks a visited set during BFS so cyclic graphs never infinite-loop.
- **Missing upstream spec ID in `depends_on:`:** Ignored gracefully by hash comparison (already caught by existing dangling-dependency checks).
- **Specs without `upstream_hashes`:** Not falsely flagged as stale until `upstream_hashes` has been stamped (prevents noisy false positives on 190+ existing historical specs).
- **Backward compatibility:** `verify.invalidation_depth` and `verify.block_stale_done` are optional with safe defaults (`"direct"`, `False`).

## 5. Clarifications / Open Questions

- None. All design choices were resolved in `BS-0007`.

## Origin

> Promoted from `BS-0007` ([specs/brainstorms/BS-0007-selective-upstream-invalidation-needs-revalidation-on-depend.md](specs/brainstorms/BS-0007-selective-upstream-invalidation-needs-revalidation-on-depend.md)) on 2026-12-24 09:54.
