# 000136 — Technical Plan

## 1. Architecture & Modules

- **`src/spechatch/config.py` & `src/spechatch/specs.py`:**
  - Add `max_attempts: int = Field(default=5, ge=1)` and `stall_threshold: int = Field(default=2, ge=1)` to `VerifyConfig`.
  - Add `SpecLimits(BaseModel)` (`max_attempts: int | None`, `stall_threshold: int | None`, `extra="forbid"`, `ge=1`) and optional `limits: SpecLimits | None = None` on `SpecFrontmatter` and `SpecRecord`.
- **`src/spechatch/repair_loop.py` (new module):**
  - `DefectItem`, `AttemptRecord`, `RunLedger`, `ReviewPackage` Pydantic models.
  - `resolve_spec_limits(config, spec) -> tuple[int, int]`
  - `compute_defect_fingerprint(defects) -> str` (deterministic SHA-256 over sorted `(code, source, path, message)`)
  - `load_run_ledger(cwd, spec_id)`, `record_attempt(config, cwd, spec, defects)`, `reset_run_ledger(cwd, spec_id)`
  - `build_review_package(config, cwd, spec_id) -> ReviewPackage` & `render_review_package_markdown(pkg) -> str`
- **`src/spechatch/cli.py` & `docs/`:**
  - Add `--review-package` flag on `spechatch understand <id>` (works with `--json` and `-o <file>`), regenerate `docs/cli-reference.md`, and document `verify.max_attempts` & `verify.stall_threshold` in `docs/project-config-reference.md`.
- **`src/spechatch/mcp_server.py`:**
  - Record structured verify findings into `.spechatch/runs/<spec_id>.json` when `verify(spec_id=...)` runs and return compact `repair_loop` summary in `verify` & focused `context` (0 new MCP tools).
- **`src/spechatch/board_local.py`, `board.js`, `board.css`:**
  - Attach `needs_human` & `repair_verdict` from `.spechatch/runs/<spec_id>.json` onto local board nodes, render `needs human` badge on cards, and subscribe `board.js` to `spec.stalled`.

## 2. Data Contracts & Dependencies

- **New dependencies:** None.
- **MCP surface:** Unchanged (11 `full` / 5 `core`).
- **Git hygiene:** `.spechatch/` is already gitignored; `.spechatch/runs/*.json` remains strictly ephemeral.

## 3. Test Strategy

- `tests/test_repair_loop_and_review_package.py`:
  - Unit tests for `record_attempt` progression (`repair_needed` -> `blocked` on stall/repeated fingerprint -> `exhausted` on `max_attempts` -> `accepted` on 0 defects), per-spec `limits:` override, and corrupted JSON resilience.
  - MCP `spechatch_verify(spec_id=...)` and `spechatch_context(spec_id=...)` tests verifying `repair_loop` payload.
  - CLI `spechatch understand <id> --review-package` (Markdown, `--json`, and `-o <file>`) tests verifying ACs, tasks, hashes, lessons, stale upstreams, and attempt history.
  - Local board test asserting `needs_human` and `repair_verdict` on stalled nodes.
