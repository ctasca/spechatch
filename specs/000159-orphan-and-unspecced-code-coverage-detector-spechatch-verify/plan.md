# 000159 — Technical Plan

## 1. Architecture & Modules

### `src/spechatch/config.py` & `spechatch.project.yml` (`LL-0001`)
- Add `DEFAULT_COVERAGE_IGNORE: tuple[str, ...]` with the 16 polyglot ignore globs (`specs/**`, `docs/**`, `*.md`, `uv.lock`, `package-lock.json`, `yarn.lock`, `pnpm-lock.yaml`, `Cargo.lock`, `go.sum`, `composer.lock`, `.github/**`, `.agents/**`, `.cursor/**`, `.claude/**`, `.gitignore`, `LICENSE`).
- Extend `VerifyConfig` with:
  - `coverage: Literal["off", "warn", "strict"] = "off"`
  - `coverage_ignore: list[str] = Field(default_factory=lambda: list(DEFAULT_COVERAGE_IGNORE))`
- Update `spechatch.project.yml` `verify:` block (`coverage: off`) and `docs/project-config-reference.md`.

### `src/spechatch/verify.py`
- Add `CoverageSummary(BaseModel)` with `total_source_files`, `covered_count`, `orphan_count`, `coverage_pct`, `covered_by_pr_spec`, `covered_by_historical_spec`, `orphan_files`, `ignored_files`, and `mode: Literal["warn", "strict"]`.
- Add `coverage: CoverageSummary | None = None` to `VerifyReport`.
- Add helper `_evaluate_spec_coverage(specs, cwd, changed_files, ignore_patterns, *, coverage_mode, allow_orphan, head_commit, file_commit_cache) -> tuple[CoverageSummary, list[VerifyFinding]]`:
  1. Normalize all `changed_files` to POSIX repo-relative paths.
  2. Partition into `ignored_files` (matching `ignore_patterns` via `scope_matches_path`) vs `source_files`.
  3. Identify `pr_specs` (specs whose own primary file or spec directory appears in `changed_files`).
  4. For each `src_file` in `source_files`:
     - If matched by any `pr_spec`'s `scope` or `files` → `covered_by_pr_spec`.
     - Else if matched by any spec in `specs` (`scope` or `files`) → `covered_by_historical_spec`.
     - Else → `orphan_files`.
  5. Compute `covered_count = len(covered_by_pr_spec) + len(covered_by_historical_spec)` and `coverage_pct = 100.0 if not source_files else round((covered_count / len(source_files)) * 100.0, 1)`.
  6. Unless `allow_orphan=True`, emit `VerifyFinding(code="unspecced_code_change", severity="error" if coverage_mode == "strict" else "warning", path=orphan, message=..., expected="matched by spec scope:", current="orphan (no matching spec)", commit=...)` for each orphan file.
- Extend `verify_repository(...)` with `coverage: bool | None = None` and `allow_orphan: bool = False`:
  - Effective coverage mode: if `coverage is False` → off; if `coverage is True` → `"strict"` if `config.verify.coverage == "strict"` else `"warn"`; if `coverage is None` → `config.verify.coverage` (`"off"` / `"warn"` / `"strict"`).
  - Run `_evaluate_spec_coverage(...)` whenever effective coverage mode != `"off"` and `active_changed_files` is non-empty.

### CLI (`_parsers_core.py`, `_parsers_workflow.py`, `quality.py`)
- Add `--coverage` and `--allow-orphan` to `spechatch verify`.
- Print a concise `Coverage: X/Y modified source files governed (Z%), N orphan file(s)` line in `_cmd_verify` when `report.coverage is not None`.
- Add `--coverage` and `--allow-orphan` to `spechatch ci pr-comment`.

### CI Summary & PR Comment (`ci_init.py`, `ci_pr_comment.py`)
- Attach `coverage: CoverageSummary | None = None` to `CISummary` and `PRCommentReport`.
- Render `- **Spec Coverage:** \`X/Y\` modified source files governed (\`Z%\`) · \`N\` orphan file(s)` in both `render_ci_summary_markdown` and `render_pr_comment_markdown` when `coverage is not None`.

### MCP (`src/spechatch/mcp_server.py`)
- Add `coverage: Annotated[bool, Field(description="(verify) Detect orphan unspecced code edits.")] = False` to `spechatch_verify`, forwarding `coverage=True if coverage else None` to `verify_repository()`.
- Verify `tests/test_mcp_server.py` schema budget (`<= 18,500` full, `<= 8,500` core, `>= 20`-char descriptions) passes cleanly.

## 2. Data Contracts & Dependencies

- Zero new dependencies; 100% offline, deterministic.
- `spechatch.project.yml`:
  ```yaml
  verify:
    coverage: off  # off | warn | strict
    coverage_ignore: [...]
  ```

## 3. Test Strategy

- **`tests/test_verify_coverage.py`** (new):
  - `AC-1`: `VerifyConfig` defaults (`off` + polyglot `coverage_ignore`), `off` returns `report.coverage is None`.
  - `AC-2`: 3-bucket classification (`covered_by_pr_spec`, `covered_by_historical_spec`, `orphan_files`, `ignored_files`), exact `coverage_pct`, and `unspecced_code_change` finding with `expected`/`current`/`commit`.
  - `AC-3`: `warn` exits `0`, `strict` exits `1`, `--allow-orphan` suppresses failure and exits `0` while keeping coverage counts.
  - `AC-4`: `spechatch ci pr-comment --diff <base> --coverage` and `spechatch ci summary` Markdown & JSON coverage output.
  - `AC-5`: `spechatch_verify(mode="verify", diff_base=..., coverage=True)` MCP tool invocation + empty/docs-only diff edge case.
- **`tests/test_concurrent_mcp_incubator_simulation.py`** (`DEC-0001`):
  - Exercise `spechatch_verify(coverage=True)` cleanly within the concurrency test suite.
- **Full gates:** `make lint`, `make typecheck`, `spechatch_test_run` (including `test_mcp_server.py` budget & `test_readme_docs.py`), and `spechatch_verify`.
