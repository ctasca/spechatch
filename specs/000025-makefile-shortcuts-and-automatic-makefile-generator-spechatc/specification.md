---
id: '000025'
kind: spec
title: Makefile Shortcuts and Automatic Makefile Generator (spechatch create makefile)
status: done
version: 0.24.0
authors:
- ctasca
created: '2026-11-30 13:38'
updated: '2026-11-30 13:50'
files:
  - src/spechatch/makefile_gen.py
  - src/spechatch/cli.py
  - Makefile
  - README.md
tests:
  required: true
  files:
    - tests/test_create_makefile.py
    - tests/test_cli_help_and_man.py
    - tests/test_readme_docs.py
---

# 000025 — Makefile Shortcuts and Automatic `Makefile` Generator (`spechatch create makefile`)

## 1. Intent & Problem

Typing full `spechatch` invocations (`uv run --all-extras spechatch roadmap sync --remote`, `uv run --all-extras spechatch test run --remote`, `uv run --all-extras spechatch verify --staged`, etc.) repeatedly during daily development adds unnecessary friction. At the same time, teams adopting `spechatch` in their own repositories often want a ready-made, collision-free `Makefile` (or managed `Makefile` include block) exposing short, memorable targets for every `spechatch` workflow.

This specification delivers Phase 5b from `spechatch-incubator-blueprint.md`:
1. A dedicated `spechatch create makefile` CLI command and `src/spechatch/makefile_gen.py` module that automatically generates (or non-destructively appends/updates a managed block inside) a `Makefile` with `sh-*` shortcut targets for every `spechatch` command.
2. Dogfooding the generated `sh-*` targets inside `spechatch`'s own root `Makefile` alongside existing targets (`make test`, `make lint`, `make format`, `make typecheck`, `make check`, `make bump-version`, `make build-wheel`).

## 2. Scope & Non-Goals

### In Scope
- **New `src/spechatch/makefile_gen.py` module:**
  - `MakefileGenError(Exception)` for overwrite conflicts or invalid target paths.
  - `detect_spechatch_runner(cwd: Path) -> str`: auto-detects `uv run spechatch` when `pyproject.toml` + `uv.lock` exist in `cwd`, otherwise `spechatch` (overridable via `--runner`).
  - `render_makefile_block(*, runner: str, include_incubator: bool = True) -> str`: renders a deterministic managed block delimited by `# --- spechatch:begin ---` and `# --- spechatch:end ---` using real TAB indentation (`\t`) for Make recipes, defining `SPECHATCH ?= <runner>` and collision-free `sh-*` targets:
    - **Local SDD shortcuts:** `sh-help`, `sh-init`, `sh-constitute`, `sh-new`, `sh-test`, `sh-test-run`, `sh-verify`, `sh-roadmap`, `sh-roadmap-diff`, `sh-step`, `sh-agents`, `sh-hooks`, `sh-secret-list`, `sh-blueprint`, `sh-man`, `sh-mcp`.
    - **Incubator & Team shortcuts (unless `--local-only`):** `sh-serve`, `sh-ping`, `sh-bootstrap`, `sh-sync`, `sh-context`, `sh-claim`, `sh-approve`, `sh-revise`, `sh-epic`.
  - `create_makefile(cwd: Path, *, directory: str | None = None, output_path: str | None = None, runner: str | None = None, include_incubator: bool = True, append: bool = False, force: bool = False) -> tuple[Path, str]`:
    - Target resolution: writes `<dir>/Makefile` (where `--dir` defaults to the project root `cwd`), or resolves `--output` relative to `--dir` (creating parent directories automatically).
    - Standalone mode (default): creates a new `Makefile` (or `--output` file); fails with `MakefileGenError` if target exists unless `--force` or `--append` is passed.
    - Managed append/update mode (`--append`): if target exists and already contains `# --- spechatch:begin ---` ... `# --- spechatch:end ---`, replaces **only** that managed block in place (idempotent!); if target exists without markers, appends the managed block cleanly at the end without touching existing user targets.
- **CLI subcommand `spechatch create makefile` (`src/spechatch/cli.py`):**
  - Registered under `spechatch create <blueprint|makefile>` (sorted alphabetically).
  - Options: `--dir PATH` (target directory, defaults to project root `.`), `--output PATH` (filename or path, default `Makefile`), `--runner CMD`, `--local-only`, `--append`, `--force`.
- **Dogfood in `spechatch`'s own `Makefile`:**
  - Append the managed `sh-*` shortcuts block to `/Users/carlo.tasca/spechatch/Makefile` with `SPECHATCH ?= uv run --all-extras spechatch` while preserving all existing targets and `make help`.
- **Docs & Tests:**
  - Document `spechatch create makefile` in `README.md`.
  - Add `tests/test_create_makefile.py` covering standalone generation, `--local-only`, `--runner`, `--append` (create, append to existing, idempotent in-place update), `--force`, overwrite refusal, real TAB indentation, and `make -n sh-help` execution sanity check.

### Out of Scope
- Generating non-Make task runners (`Justfile`, `Taskfile.yml`, `package.json` scripts).
- Automatically modifying `spechatch.project.yml` `commands.entrypoints`.

## 3. Acceptance Criteria (EARS)

- [x] **AC-1:** WHEN a user runs `spechatch create makefile` in a directory without a `Makefile`, THE SYSTEM SHALL create a valid `Makefile` containing `sh-*` targets for all Local SDD and Incubator commands with proper TAB-indented recipes and a `sh-help` listing target.
- [x] **AC-2:** WHEN a user runs `spechatch create makefile --local-only`, THE SYSTEM SHALL omit Incubator-only targets (`sh-serve`, `sh-ping`, `sh-bootstrap`, `sh-sync`, `sh-context`, `sh-claim`, `sh-approve`, `sh-revise`, `sh-epic`) and include only Local SDD targets.
- [x] **AC-3:** WHEN a `Makefile` already exists and the user runs `spechatch create makefile` without `--force` or `--append`, THE SYSTEM SHALL exit with code `1` and instruct the user to pass `--append` or `--force`.
- [x] **AC-4:** WHEN a user runs `spechatch create makefile --append` against an existing `Makefile`, THE SYSTEM SHALL preserve all existing user targets untouched and append (or idempotently update in place) the `# --- spechatch:begin ---` ... `# --- spechatch:end ---` block.
- [x] **AC-5:** WHEN `make sh-help` is run in this repository (and in a generated `Makefile`), THE SYSTEM SHALL succeed with exit code `0` and print the grouped `sh-*` shortcuts cleanly.

## 4. Edge Cases, Empty States & Error Handling

- **Make TAB requirement:** Every recipe line inside the generated `Makefile` MUST start with a literal `\t` (tab character), never spaces, so GNU/BSD `make` never fails with `missing separator`.
- **Idempotent `--append`:** Running `spechatch create makefile --append` twice must not duplicate the managed block.
- **Unmatched markers:** If a file contains `# --- spechatch:begin ---` without `# --- spechatch:end ---`, raise `MakefileGenError` instead of corrupting the file.
- **Argument validation in parameterized targets:** Targets requiring an ID/name (e.g. `sh-new`, `sh-step`, `sh-claim`, `sh-approve`, `sh-revise`, `sh-epic`, `sh-blueprint`) accept clean Make variables (`KIND=spec TITLE="..."`, `ID=000001`, `REMOTE=1`, `STAGED=1`, `DB=1`, `ARGS="..."`).

## 5. Clarifications / Open Questions

- None.
