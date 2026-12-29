# 000151 — Technical Plan

## 1. Architecture & Modules

- `src/spechatch/cli/roadmap.py` — Roadmap, reporting, versioning, and estimation handlers (`_cmd_roadmap`, `_cmd_status`, `_cmd_version`, `_cmd_search`, `_cmd_understand`, `_cmd_changelog`, `_cmd_retro`, `_cmd_estimate`, `_cmd_attest`).
- `src/spechatch/cli/quality.py` — Verification, testing, security, CI, Git, doctor, and sandbox handlers (`_cmd_verify`, `_cmd_test_ingest`, `_cmd_test_run`, `_cmd_test`, `_emit_security_output`, `_cmd_security`, `_cmd_ci`, `_cmd_git`, `_cmd_doctor`, `_cmd_sandbox`).
- `src/spechatch/cli/_parsers_core.py`, `_parsers_workflow.py`, `_parsers_ops.py` — Balanced (~1,050-line each) subparser registration modules invoked by `build_parser()`.
- `src/spechatch/cli/__init__.py` — Thin `< 400`-line facade with `build_parser`, `run_cli`, `_dispatch_cli`, `configure_windows_stdio`, `main`, and backward-compatible re-exports.

## 2. Data Contracts & Dependencies

- Zero new dependencies; zero CLI contract or `docs/cli-reference.md` changes.

## 3. Test Strategy

- Update `test_000149_cli_package_structure_and_facade_compatibility` in `tests/test_cli_help_and_man.py` to enforce `< 1,500` lines on every `.py` file under `src/spechatch/cli/` and `< 400` lines on `src/spechatch/cli/__init__.py`.
- Full `spechatch_test_run` (`619+` tests), `make lint`, `make typecheck`, and `spechatch verify`.
