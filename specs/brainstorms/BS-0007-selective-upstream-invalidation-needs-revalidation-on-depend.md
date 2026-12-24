---
id: BS-0007
kind: brainstorm
title: Selective Upstream Invalidation (needs_revalidation) on depends_on Edges
status: done
created: 2026-12-24 08:35
updated: 2026-12-24 09:54
tests:
  required: false
promoted_to: '000135'
---
# BS-0007 — Selective Upstream Invalidation (`needs_revalidation`) on `depends_on` Edges

## 1. Problem

SpecHatch already models a dependency DAG via `depends_on:` frontmatter, `spechatch_epic(action="next")`, the Live Spec Board **Graph** view, and deterministic `compute_content_hash()` digests per spec.

However, when an upstream spec is revised post-merge (`spechatch revise 000010` / `spechatch_spec_lifecycle(action="revise")`) or its content hash changes, **downstream specs with `depends_on: ["000010"]` are not automatically flagged as stale (`needs_revalidation`)**. Today:
- Teams must manually remember which downstream specs relied on an assumption or contract that changed upstream.
- Without incremental-build invalidation, teams either miss silent contract drift in downstream specs or over-react by re-auditing the entire epic/project instead of only the affected downstream subgraph.

## 2. Options Considered

1. **Option A — Local Frontmatter `upstream_hashes` + Deterministic `spechatch verify` & `spechatch_context` Staleness Detection:**
   - Record an optional `upstream_hashes: { "<dep_id>": "<16-char-sha256>" }` map in downstream spec frontmatter (automatically stamped when transitioning to `approved` / `in_progress` / `done` or via `spechatch revalidate <id>`).
   - Whenever an upstream spec's `compute_content_hash()` diverges from the recorded `upstream_hashes[dep_id]` (including after `spechatch revise <dep_id>`), compute a deterministic `needs_revalidation: true` state (with exact changed upstream IDs and revision delta summary) — **never mutating unrelated sibling branches**.
   - Surface `needs_revalidation` in:
     - `spechatch verify` (configurable warning or error in `strict` mode)
     - `spechatch_context` (alerting the agent before implementing a spec whose upstream contract changed)
     - `specs/ROADMAP.md` (compact badge/indicator)
     - `spechatch_epic(action="status"|"next")` (warning when next child has stale upstream dependencies)
   - Clear `needs_revalidation` explicitly via `spechatch revalidate <id>` (or `spechatch_spec_lifecycle` without adding a 12th MCP tool), refreshing `upstream_hashes` after human/agent review.
2. **Option B — Option A + Live Spec Board (`Board` & `Graph` Views) + Incubator Propagation & SSE Events:**
   - Extend Incubator's `Spec` / dependency edge state with `needs_revalidation` (and `stale_upstream_ids`), computed atomically inside the DB transaction when `revise` or an upstream upsert changes `content_hash`.
   - Emit a dedicated `spec.needs_revalidation` SSE event (strictly *after* DB commit, per `HF-0027`) and optional batched webhook notifications.
   - Render a distinct **Needs Revalidation** badge on affected cards in the Live Spec Board (`Board` view) and highlight the invalidated downstream edges/nodes in the **Graph** view (`--local` and Incubator UI) — leaving unaffected branches green.
   - **Bundled Skills & Templates (all 5 locales):** Update `spechatch-driven-development`, `spechatch-context`, `spechatch-review`, and `specs/constitution.md` templates to document `needs_revalidation` and `spechatch revalidate`.
   - **Multi-Developer Concurrency (`tests/test_concurrent_mcp_incubator_simulation.py`):** Extend the 5-dev concurrent simulation (SQLite, PostgreSQL 16, MySQL 8.4, MariaDB 11.4) to verify concurrent upstream `revise` + downstream `transition` / `revalidate` operations without lost invalidation flags, stale `REPEATABLE READ` reads, or premature SSE events.
3. **Option C — Transitive Graph Invalidation (Multi-Hop Cascade):**
   - Same as Option B, plus configurable `invalidation_depth: direct | transitive` so revising `A` in `A → B → C` can either flag only direct dependents (`B`) or cascade across the full downstream subgraph (`B` and `C`), with cycle-safe BFS traversal.

## 3. Recommendation

Pursue **Option B** with `invalidation_depth: direct` as the clean default and an opt-in `transitive` mode (from Option C) in `spechatch.project.yml`:
- Keeps **zero new MCP tools** (11 `full` / 5 `core` budget intact — reuse `spechatch_spec_lifecycle`, `spechatch_context`, `spechatch_verify`, and `spechatch_epic`).
- Works **100% offline/local** from Git frontmatter hashes and seamlessly propagates across the **Incubator + Live Board Graph** when connected.
- Enforces **post-commit SSE & multi-DB concurrency tests** in `tests/test_concurrent_mcp_incubator_simulation.py` from day one.

## 4. Open Questions

All open questions resolved:
- **Blocking `done` transition:** Emit a **warning by default** in `verify` / `transition`, with opt-in strict blocking via `spechatch.project.yml` (`verify.block_stale_done: true`).
- **Storage of `upstream_hashes`:** Store `upstream_hashes` directly in **`specification.md` frontmatter** (Git-tracked, auditable in PR diffs, works 100% offline across clones).
- **v1 scope:** Scope v1 strictly to **`depends_on:` spec edges** (with `verify.invalidation_depth: direct` default + opt-in `transitive` BFS mode), leaving `DEC-*` scope invalidation for a follow-up.
- **Live Spec Board UI:** Render `needs_revalidation` as a **boolean badge/overlay on cards + highlighted stale edges in Graph view** (like `regressed`), keeping Kanban columns clean.

> Promoted to `000135` ([specs/000135-selective-upstream-invalidation-needs-revalidation-on-depend/specification.md](specs/000135-selective-upstream-invalidation-needs-revalidation-on-depend/specification.md)) on 2026-12-24 09:54.
