---
id: '000159'
kind: spec
title: Orphan and Unspecced Code Coverage Detector (spechatch verify --coverage)
status: done
version: 0.143.0
estimate: 8
created: 2027-01-02 09:16
updated: '2027-01-02 09:31'
scope:
  - src/spechatch/config.py
  - src/spechatch/verify.py
  - src/spechatch/ci_init.py
  - src/spechatch/ci_pr_comment.py
  - src/spechatch/cli/_parsers_core.py
  - src/spechatch/cli/_parsers_workflow.py
  - src/spechatch/cli/quality.py
  - src/spechatch/mcp_server.py
  - spechatch.project.yml
  - docs/cli-reference.md
  - docs/project-config-reference.md
  - tests/test_verify_coverage.py
  - tests/test_concurrent_mcp_incubator_simulation.py
tests:
  required: true
  paths:
    - tests/test_verify_coverage.py
    - tests/test_concurrent_mcp_incubator_simulation.py
promoted_from: BS-0017
---
# 000159 — Orphan and Unspecced Code Coverage Detector (`spechatch verify --coverage`)

## 1. Intent & Problem

SpecHatch's `spechatch verify --staged` / `--diff <base>` already enforces `live_spec_drift` and `strict_scope` **when an active spec declares `scope:` globs**. However, if a developer or AI coding agent modifies production source files *without* creating or updating any spec (or omits a modified module from a spec's `scope:`), those changes can slip through CI with zero spec attribution.

In Truth-Driven Lifecycle Engineering (TDLE), teams need a deterministic, 100% offline answer on every staged commit or PR diff:
> *"Across `--staged` or `--diff <base>`, which modified source files are governed by a spec touched in this PR, which are governed by a historical spec, and which files are **orphan / unspecced edits**?"*

## 2. Scope & Non-Goals

### In Scope
- **`VerifyConfig` fields (`src/spechatch/config.py`, `spechatch.project.yml`, `docs/project-config-reference.md` per `LL-0001`):**
  - `coverage: Literal["off", "warn", "strict"] = "off"` (opt-in by default so existing repos never break).
  - `coverage_ignore: list[str]` with built-in polyglot defaults: `specs/**`, `docs/**`, `*.md`, `uv.lock`, `package-lock.json`, `yarn.lock`, `pnpm-lock.yaml`, `Cargo.lock`, `go.sum`, `composer.lock`, `.github/**`, `.agents/**`, `.cursor/**`, `.claude/**`, `.gitignore`, `LICENSE`.
- **Typed Coverage Report (`src/spechatch/verify.py`):**
  - `CoverageSummary(BaseModel)`: `total_source_files`, `covered_count`, `orphan_count`, `coverage_pct`, `covered_by_pr_spec: list[str]`, `covered_by_historical_spec: list[str]`, `orphan_files: list[str]`, `ignored_files: list[str]`, `mode: Literal["warn", "strict"]`.
  - Attach optional `coverage: CoverageSummary | None = None` to `VerifyReport`.
  - Classify every changed file (from `--staged` or `--diff <base>`) after excluding `coverage_ignore` globs into 3 buckets:
    1. `covered_by_pr_spec`: matched by `scope:` globs (or `files`) of a spec touched/referenced in the same diff.
    2. `covered_by_historical_spec`: not in `covered_by_pr_spec`, but matched by `scope:` globs (or `files`) of any existing spec in the repository.
    3. `orphan_files`: matched by neither — emitted as structured `VerifyFinding(code="unspecced_code_change", severity="error" if strict else "warning", path=..., expected="matched by spec scope:", current="orphan (no matching spec)", commit=...)`.
- **CLI Flags (`spechatch verify`):**
  - `--coverage`: enable orphan/unspecced code coverage detection (uses `strict` severity if `config.verify.coverage == "strict"` or `config.mode == "strict"` when explicitly passed? Wait: uses `"error"` when `config.verify.coverage == "strict"` or `--strict-coverage`, and `"warning"` by default when `--coverage` is passed with `verify.coverage == "off"|"warn"` — keeping `--coverage` non-breaking while `verify.coverage: strict` enforces hard failure!).
  - `--allow-orphan`: explicit opt-out flag for chore/formatting/Dependabot PRs that suppresses `unspecced_code_change` failures (downgrades to informational / skips emitting findings while still computing coverage metrics).
- **CI Integration (`src/spechatch/ci_init.py`, `src/spechatch/ci_pr_comment.py`, `src/spechatch/cli/_parsers_workflow.py`, `src/spechatch/cli/quality.py`):**
  - Surface `coverage` summary (`Coverage: X/Y modified source files governed (Z%), N orphan file(s)`) in `spechatch ci summary` and `spechatch ci pr-comment` (plus `--coverage` flag on `spechatch ci pr-comment`).
- **MCP Tool (`src/spechatch/mcp_server.py`):**
  - Add `coverage: bool = False` parameter (with `>= 20`-char Glama TDQS description) to `spechatch_verify`, staying strictly within the 11-tool `full` (`<= 18,500` chars) and 5-tool `core` (`<= 8,500` chars) schema budgets.
- **Docs & Multi-DB Concurrency (`DEC-0001`):**
  - Regenerate `docs/cli-reference.md`, update `docs/project-config-reference.md`, and cover `spechatch_verify(coverage=True)` in `tests/test_concurrent_mcp_incubator_simulation.py`.

### Out of Scope
- Repo-wide static scan of all tracked files (`--all` brownfield coverage mode — deferred to a follow-up spec).
- Automatic commit-message-based orphan skipping (explicit `--allow-orphan` flag only, so skips are always visible and auditable).
- Adding any new top-level MCP tool (preserves 11/5 tool count).

## 3. Acceptance Criteria

- [x] **AC-1:** **GIVEN** `VerifyConfig` in `src/spechatch/config.py`, `spechatch.project.yml`, and `docs/project-config-reference.md`, **WHEN** `coverage` (`off|warn|strict`) and `coverage_ignore` (polyglot defaults) are loaded, **THEN** defaults match across code, config, and docs (`LL-0001`), and `verify.coverage == "off"` preserves existing `spechatch verify` behavior with `report.coverage is None`.
- [x] **AC-2:** **GIVEN** a Git diff (`--diff <base>` or `--staged`) containing a file covered by a spec touched in the same diff, a file covered only by a historical spec, an ignored file (e.g. `uv.lock`, `README.md`), and an orphan source file (e.g. `src/orphan.py`), **WHEN** `spechatch verify --diff <base> --coverage` runs, **THEN** `VerifyReport.coverage` accurately populates `covered_by_pr_spec`, `covered_by_historical_spec`, `ignored_files`, `orphan_files`, and `coverage_pct`, and emits `unspecced_code_change` ONLY for `src/orphan.py` (with `path`, `expected`, `current`, and `commit` SHA).
- [x] **AC-3:** **GIVEN** an orphan source file in the diff, **WHEN** `verify.coverage` is `"warn"` (or `--coverage` is passed with `verify.coverage == "off"`), **THEN** `unspecced_code_change` has `severity="warning"` and `verify` exits `0`; **WHEN** `verify.coverage` is `"strict"`, **THEN** `unspecced_code_change` has `severity="error"` and `verify` exits `1`; **WHEN** `--allow-orphan` is passed, **THEN** `unspecced_code_change` findings are suppressed and `verify` exits `0` while still reporting coverage counts.
- [x] **AC-4:** **GIVEN** `spechatch ci pr-comment --diff <base> --coverage` (and `spechatch ci summary --base <base>` when `verify.coverage != "off"`), **WHEN** rendered to Markdown and `--json`, **THEN** the Spec Coverage line (`Coverage: X/Y modified source files governed (Z%), N orphan file(s)`) and orphan details appear cleanly in both outputs.
- [x] **AC-5:** **GIVEN** `spechatch_verify(mode="verify", diff_base=..., coverage=True)` via the native MCP server, **WHEN** invoked (including in `tests/test_concurrent_mcp_incubator_simulation.py` per `DEC-0001`), **THEN** it returns the structured `coverage` object and stays strictly within the 11-tool / 5-tool MCP schema character budgets (`<= 18,500` full, `<= 8,500` core) with `>= 20`-char parameter descriptions.

## 4. Edge Cases, Empty States & Error Handling

- **Zero changed source files (e.g. docs-only or lockfile-only PR):** `total_source_files == 0`, `orphan_count == 0`, `coverage_pct == 100.0`, zero `unspecced_code_change` findings.
- **`--coverage` passed without `--staged` or `--diff <base>`:** No changed-file list is active; `report.coverage` is `None` (no false positives on a clean working tree).
- **Custom `verify.coverage_ignore` in `spechatch.project.yml`:** Respects configured patterns cleanly; POSIX path normalization (`as_posix()`) ensures Windows/macOS/Linux parity.
- **Spec touched in diff with `files:` instead of `scope:`:** Counts both `spec.scope` globs and `spec.files` entries as covering a modified source file.
- **Deleted files in diff:** Deleted source files are handled gracefully without crashing on missing paths on disk.

## 5. Clarifications / Open Questions

All 4 open questions from `BS-0017` were resolved with the user prior to drafting:
1. **3-bucket classification:** Report `covered_by_pr_spec`, `covered_by_historical_spec`, and `orphan_files`; only `orphan_files` emit `unspecced_code_change`.
2. **Polyglot `coverage_ignore` defaults:** `specs/**`, `docs/**`, `*.md`, `uv.lock`, `package-lock.json`, `yarn.lock`, `pnpm-lock.yaml`, `Cargo.lock`, `go.sum`, `composer.lock`, `.github/**`, `.agents/**`, `.cursor/**`, `.claude/**`, `.gitignore`, `LICENSE`.
3. **Opt-out:** Explicit `--allow-orphan` CLI flag only (no silent commit-message bypass).
4. **MCP exposure:** Add `coverage: bool = False` to `spechatch_verify` within existing 11/5 tool & character budgets.

## Origin

> Promoted from `BS-0017` ([specs/brainstorms/BS-0017-orphan-and-unspecced-code-coverage-detector-spechatch-verify.md](specs/brainstorms/BS-0017-orphan-and-unspecced-code-coverage-detector-spechatch-verify.md)) on 2027-01-02 09:16.
