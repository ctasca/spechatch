---
id: '000151'
kind: spec
title: Extract Roadmap and Quality CLI Subcommand Modules and Finalize Thin Facade
status: done
epic_id: E-0013
depends_on:
- '000150'
version: 0.135.4
estimate: 3
created: 2026-12-29 13:03
updated: '2026-12-29 13:37'
scope:
- src/spechatch/cli/__init__.py
- src/spechatch/cli/roadmap.py
- src/spechatch/cli/quality.py
- src/spechatch/cli/_parsers_core.py
- src/spechatch/cli/_parsers_workflow.py
- src/spechatch/cli/_parsers_ops.py
- tests/test_cli_help_and_man.py
tests:
  required: true
  paths:
  - tests/test_cli_help_and_man.py
  - tests/test_readme_docs.py
  - tests/test_changelog.py
upstream_hashes:
  '000150': b37d904e931541eb
---
# 000151 — Extract Roadmap and Quality CLI Subcommand Modules and Finalize Thin Facade

## 1. Intent & Problem

Final slice (3/3) of Epic `E-0013` (depends on `000150`). `src/spechatch/cli/__init__.py` still contains 5,239 lines comprising the roadmap/reporting handlers, quality/verification handlers, and the 3,174-line `build_parser()` function. Extracting `cli/roadmap.py`, `cli/quality.py`, and three focused parser registration modules (`_parsers_core.py`, `_parsers_workflow.py`, `_parsers_ops.py`) completes `E-0013` so that `cli/__init__.py` becomes a thin facade (< 400 lines) and **every** module under `src/spechatch/cli/*.py` stays strictly `< 1,500` lines.

## 2. Scope & Non-Goals

### In Scope
- Extract **`src/spechatch/cli/roadmap.py`** (`_cmd_roadmap`, `_cmd_status`, `_cmd_version`, `_cmd_search`, `_cmd_understand`, `_cmd_changelog`, `_cmd_retro`, `_cmd_estimate`, `_cmd_attest`).
- Extract **`src/spechatch/cli/quality.py`** (`_cmd_verify`, `_cmd_test_ingest`, `_cmd_test_run`, `_cmd_test`, `_emit_security_output`, `_cmd_security`, `_cmd_ci`, `_cmd_git`, `_cmd_doctor`, `_cmd_sandbox`).
- Split `build_parser()` subparser registration cleanly into **`_parsers_core.py`**, **`_parsers_workflow.py`**, and **`_parsers_ops.py`**, called sequentially by `build_parser()` in `cli/__init__.py` (preserving exact subcommand help text, ordering, and `docs/cli-reference.md` byte-for-byte parity).
- Keep `src/spechatch/cli/__init__.py` as a thin `< 400`-line facade holding `build_parser`, `run_cli`, `_dispatch_cli`, `configure_windows_stdio`, `main`, and backward-compatible re-exports.
- Update `tests/test_cli_help_and_man.py` to enforce `< 1,500` lines across **every** `.py` file under `src/spechatch/cli/` and `< 400` lines on `src/spechatch/cli/__init__.py`.

### Out of Scope
- Changing any CLI flags, help output, exit codes, or `docs/cli-reference.md` content.

## 3. Acceptance Criteria

- [x] **AC-1:** **GIVEN** `src/spechatch/cli/*.py`, **WHEN** inspecting every Python file in the package, **THEN** `roadmap.py`, `quality.py`, and the parser registration modules exist cleanly, **every** file under `src/spechatch/cli/` is strictly `< 1,500` lines, and `src/spechatch/cli/__init__.py` is `< 400` lines.
- [x] **AC-2:** **GIVEN** `build_parser()`, `run_cli()`, `main()`, and `render_markdown_reference()`, **WHEN** executed after the split, **THEN** every subcommand, flag, alias, help group, and `docs/cli-reference.md` output matches byte-for-byte with zero behavior drift.
- [x] **AC-3:** **GIVEN** the full test suite and quality gates, **WHEN** `make lint`, `make typecheck`, `spechatch test run`, and `spechatch verify` execute, **THEN** all 619+ tests and `240` specs pass with zero regressions or findings.

## 4. Edge Cases, Empty States & Error Handling

- **Exact parser ordering & help parity:** `_sort_subparsers_alphabetically(subparsers)` and `_attach_command_descriptions(subparsers)` continue running at the end of `build_parser()` after all 3 parser registrars complete, guaranteeing identical `--help` and `docs/cli-reference.md`.
- **Monkeypatch compatibility:** Any `cli_spinner` calls in `roadmap.py` or `quality.py` use `_cli_spinner` from `spechatch.cli._common`.

## 5. Clarifications / Open Questions

- None.
