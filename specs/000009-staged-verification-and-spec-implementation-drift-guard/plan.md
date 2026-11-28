# 000009 — Technical Plan

## 1. Architecture & Modules

- **`src/spechatch/specs.py`**:
  - Add `files: list[str] = Field(default_factory=list)` and `contracts: list[str] = Field(default_factory=list)` to `SpecRecord` and parse them from YAML frontmatter in `_parse_spec_file()`.
- **`src/spechatch/runner.py`**:
  - Add stdlib `xml.etree.ElementTree` JUnit report summary helper (`parse_junit_counts(xml_path) -> tuple[int, int]`) returning `(executed_count, failed_count)`.
  - In `_run_linked_tests()`, when `{report}` is produced, enforce `executed_count > 0` (`zero_tests_executed` issue if 0 tests ran).
- **`src/spechatch/verify.py`** *(new)*:
  - `VerifyFinding(BaseModel)`: `code`, `message`, `severity`, `spec_id`, `path`.
  - `VerifyReport(BaseModel)`: `passed`, `mode`, `specs_checked`, `staged_files`, `findings`.
  - `get_staged_files(cwd: Path) -> list[str]`: runs `git diff --cached --name-only --diff-filter=ACMRD`.
  - `detect_spec_drift(config, specs, staged_files) -> list[VerifyFinding]`: checks staged non-spec files against `files`/`contracts` globs of `complete`-category specs.
  - `verify_repository(config, cwd, *, staged=False, run_linked=False, check_roadmap=True, changed_files=None) -> VerifyReport`: aggregates spec checks, roadmap drift, and staged spec drift, applying `mode: advisory | strict`.
- **`src/spechatch/cli.py`**:
  - Add `spechatch verify [--staged] [--run-linked] [--no-roadmap] [--json]` subcommand.

## 2. Data Contracts & Dependencies

- Zero new third-party dependencies (stdlib `fnmatch`, `xml.etree.ElementTree`, `subprocess`, `json`).
- Directly powers the `.git/hooks/pre-commit` shim installed by `spechatch install-hooks`.

## 3. Test Strategy

- `tests/test_verify_and_drift.py`:
  - Clean repo passes `spechatch verify` in `strict` mode (exit `0`) and emits valid `--json`.
  - Staged edit to a file matching `files:` or `contracts:` of a `done` spec triggers `spec_drift` (exit `1` in `strict`, warning + exit `0` in `advisory`).
  - Staged edit accompanied by a staged spec modification clears `spec_drift`.
  - Roadmap drift fails `spechatch verify` in `strict` mode unless `--no-roadmap` is passed.
  - JUnit XML with `tests="0"` triggers `zero_tests_executed` when `--run-linked` is used.
