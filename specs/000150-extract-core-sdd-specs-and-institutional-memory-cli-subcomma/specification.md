---
id: '000150'
kind: spec
title: Extract Core SDD Specs and Institutional Memory CLI Subcommand Modules
status: done
epic_id: E-0013
depends_on:
- 000149
version: 0.135.3
estimate: 5
created: 2026-12-29 13:03
updated: '2026-12-29 13:28'
scope:
- src/spechatch/cli/__init__.py
- src/spechatch/cli/specs.py
- src/spechatch/cli/memory.py
- tests/test_cli_help_and_man.py
tests:
  required: true
  paths:
  - tests/test_cli_help_and_man.py
  - tests/test_decisions.py
  - tests/test_lessons.py
upstream_hashes:
  000149: 0837978e3e2d3eea
---
# 000150 — Extract Core SDD Specs and Institutional Memory CLI Subcommand Modules

## 1. Intent & Problem

Part 2 of Epic `E-0013` (depends on `000149`). With `src/spechatch/cli/` established as a package and `_common.py`, `incubator.py`, and `agents.py` extracted, `src/spechatch/cli/__init__.py` still holds 7,437 lines including all core spec lifecycle handlers and institutional memory handlers (`decisions`, `lessons`, `link`, `constitute`, `hatch`). Extracting `cli/specs.py` and `cli/memory.py` removes ~2,200 more lines from `cli/__init__.py` while keeping every module `< 1,500` lines and preserving 100% backward compatibility.

## 2. Scope & Non-Goals

### In Scope
- Extract **`src/spechatch/cli/specs.py`** containing core SDD spec lifecycle handlers (`_cmd_new`, `_cmd_create`, `_cmd_promote`, `_expand_spec_ids`, `_cmd_step`, `_cmd_transition`, `_cmd_approve`, `_cmd_revise`, `_cmd_claim`, `_cmd_epic`, `_cmd_context`, `_cmd_sync`, `_cmd_revalidate`, `_parse_clarify_answers`, `_cmd_clarify`, `_cmd_inspect`, `_cmd_resolve`).
- Extract **`src/spechatch/cli/memory.py`** containing institutional memory & brownfield handlers (`_cmd_constitute`, `_cmd_link`, `_sync_decisions_to_incubator`, `_cmd_decisions`, `_lesson_to_sync_payload`, `_maybe_sync_lesson_remote`, `_cmd_lessons`, `_cmd_hatch`).
- Re-export extracted handlers in `src/spechatch/cli/__init__.py`, route any `cli_spinner` usage through `_cli_spinner` from `_common.py`, and prune newly unused imports from `cli/__init__.py`.
- Extend `tests/test_cli_help_and_man.py` to assert `specs.py` and `memory.py` exist and each stay `< 1,500` lines.

### Out of Scope
- Extracting `roadmap` and `quality` handlers or decomposing `build_parser()` (covered by `000151`).
- Changing any CLI behavior, flags, output text, or exit codes.

## 3. Acceptance Criteria

- [x] **AC-1:** **GIVEN** `src/spechatch/cli/specs.py` and `src/spechatch/cli/memory.py`, **WHEN** inspecting their structure and line counts, **THEN** both modules exist under `src/spechatch/cli/`, own their respective cohesive domain handlers, and each stays strictly `< 1,500` lines.
- [x] **AC-2:** **GIVEN** `src/spechatch/cli/__init__.py` as the public facade, **WHEN** importing `main`, `run_cli`, `build_parser`, or any extracted handler/helper, **THEN** all imports, `_cli_spinner` monkeypatch seams, and CLI subcommands behave identically with zero circular imports.
- [x] **AC-3:** **GIVEN** the full test suite and quality gates, **WHEN** `make lint`, `make typecheck`, `spechatch test run`, and `spechatch verify` execute, **THEN** all 619+ tests and `240` specs pass with zero regressions or findings.

## 4. Edge Cases, Empty States & Error Handling

- **Shared helpers across modules:** `_lesson_to_sync_payload` is used by both `memory.py` (`_cmd_lessons`) and `__init__.py` (`_cmd_roadmap` until `000151`); re-exporting it from `memory.py` into `__init__.py` keeps imports clean and acyclic.
- **Monkeypatch compatibility:** Any `cli_spinner` calls inside `specs.py` or `memory.py` must use `_cli_spinner` from `spechatch.cli._common`.

## 5. Clarifications / Open Questions

- None.
