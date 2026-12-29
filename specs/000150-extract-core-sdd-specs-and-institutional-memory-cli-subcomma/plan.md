# 000150 — Technical Plan

## 1. Architecture & Modules

- `src/spechatch/cli/specs.py` — Core spec lifecycle handlers (`_cmd_new`, `_cmd_create`, `_cmd_promote`, `_expand_spec_ids`, `_cmd_step`, `_cmd_transition`, `_cmd_approve`, `_cmd_revise`, `_cmd_claim`, `_cmd_epic`, `_cmd_context`, `_cmd_sync`, `_cmd_revalidate`, `_parse_clarify_answers`, `_cmd_clarify`, `_cmd_inspect`, `_cmd_resolve`).
- `src/spechatch/cli/memory.py` — Institutional memory & brownfield handlers (`_cmd_constitute`, `_cmd_link`, `_sync_decisions_to_incubator`, `_cmd_decisions`, `_lesson_to_sync_payload`, `_maybe_sync_lesson_remote`, `_cmd_lessons`, `_cmd_hatch`).
- `src/spechatch/cli/__init__.py` — Re-exports all extracted handlers and prunes unused imports.

## 2. Data Contracts & Dependencies

- Zero new dependencies; zero CLI contract changes.
- Strictly acyclic imports: `_common.py` ← `specs.py` / `memory.py` ← `__init__.py`.

## 3. Test Strategy

- Extend `test_000149_cli_package_structure_and_facade_compatibility` (or add `test_000150_cli_specs_and_memory_modules`) in `tests/test_cli_help_and_man.py`.
- Full test suite via `spechatch_test_run` (`619+` tests), `make lint`, `make typecheck`, and `spechatch verify`.
