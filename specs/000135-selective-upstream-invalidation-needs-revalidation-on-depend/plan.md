# 000135 — Technical Plan

## 1. Architecture & Modules

- **`src/spechatch/config.py`:** Add `invalidation_depth: Literal["direct", "transitive"] = "direct"` and `block_stale_done: bool = False` to `VerifyConfig`.
- **`src/spechatch/specs.py`:**
  - Add `upstream_hashes: dict[str, str] = Field(default_factory=dict)` to `SpecFrontmatter` and `SpecRecord`.
  - Add `compute_upstream_invalidation(specs, *, depth="direct") -> dict[str, list[str]]` (direct comparison + cycle-safe BFS for `transitive`).
  - Add `revalidate_spec(spec_id, config, cwd) -> tuple[SpecRecord, dict[str, str]]` to stamp current upstream `content_hash` values into YAML frontmatter.
  - Update `transition_spec_status()` to auto-stamp missing `upstream_hashes` when entering `approved`/`in_progress`, and enforce `block_stale_done` when entering `done`.
- **`src/spechatch/cli.py` & `src/spechatch/manpage.py`:**
  - Add `spechatch revalidate [spec_id ...] [--all-stale] [--json]` to `cli.py` + `LOCAL_COMMANDS` + `COMMAND_DOCS` + regenerate `docs/cli-reference.md` and update `docs/project-config-reference.md`.
- **`src/spechatch/verify.py`, `mcp_server.py`, `roadmap.py`:**
  - `verify.py`: emit `upstream_needs_revalidation` finding for stale specs.
  - `mcp_server.py`: include `stale_specs` in `spechatch_context` (and `needs_revalidation` / `stale_upstream_ids` on focused `spec`).
  - `roadmap.py`: append `⚠ stale` indicator on stale rows in `specs/ROADMAP.md`.
- **`src/spechatch/board_local.py`, `incubator/routes_board.py`, `incubator/routes_coordination.py`, `incubator/static/board.js`, `board.css`:**
  - Expose `needs_revalidation`, `stale_upstream_ids` on board nodes and `stale` on `depends_on` edges; render `Needs Revalidation` badge + amber edge highlight in Graph view; publish post-commit `spec.needs_revalidation` SSE in Incubator `revise` endpoint when downstream specs exist.

## 2. Data Contracts & Dependencies

- **New dependencies:** None.
- **MCP surface:** Unchanged (11 `full` / 5 `core`).
- **DB migrations:** None required (Incubator computes downstream `depends_on` staleness dynamically from `SpecLedgerRow` + `depends_on_json` / `content_hash`).

## 3. Test Strategy

- `tests/test_upstream_invalidation.py`: Unit & CLI tests covering `upstream_hashes` stamping, direct vs. transitive BFS invalidation, cycle safety, `spechatch revalidate`, `block_stale_done`, `verify`, `spechatch_context`, `ROADMAP.md`, local board payload/edges, and Incubator `revise` post-commit `spec.needs_revalidation` SSE.
- `tests/test_concurrent_mcp_incubator_simulation.py` & `tests/test_readme_docs.py`: Verify CLI reference, config reference, and multi-dev concurrency health.
