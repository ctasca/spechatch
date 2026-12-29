---
id: E-0013
kind: epic
title: Modularize Monolithic cli.py into Focused Subcommand Modules
status: done
created: 2026-12-29 13:03
updated: '2026-12-29 13:38'
tests:
  required: true
  paths:
    - tests/test_cli_help_and_man.py
---

# E-0013 — Modularize Monolithic `cli.py` into Focused Subcommand Modules

## 1. Strategic Objective

Origin: `CR-0001` (`13 pts` — split into 3 incremental atomic slices).

`src/spechatch/cli.py` has grown to **9,721 lines** with **56 `_cmd_*` handlers** across 30+ subcommands, creating a merge-conflict hotspot and heavy AI agent token overhead (~90k tokens whenever a spec touches `cli.py`). This epic incrementally decomposes `src/spechatch/cli.py` into a clean, backward-compatible `src/spechatch/cli/` package where every domain module is `< 1,500` lines and all 81 test/source imports from `spechatch.cli` remain 100% intact.

## 2. Child Specifications (`5 + 5 + 3 = 13 pts`)

1. **`000149` (`5 pts`):** CLI Package Facade, Shared Helpers (`cli/_common.py`), and Incubator (`cli/incubator.py`) & Agents (`cli/agents.py`) Subcommand Modules
2. **`000150` (`5 pts`, depends on `000149`):** Extract Core SDD Specs (`cli/specs.py`) and Institutional Memory (`cli/memory.py`) CLI Subcommand Modules
3. **`000151` (`3 pts`, depends on `000150`):** Extract Roadmap (`cli/roadmap.py`) and Quality (`cli/quality.py`) CLI Subcommand Modules and Finalize Thin Facade (`cli/__init__.py`)

## 3. Epic Acceptance Criteria

- [x] **AC-1:** **GIVEN** the modularized `src/spechatch/cli/` package after `000149`–`000151` complete, **WHEN** importing `main`, `run_cli`, `build_parser`, `LOCAL_COMMANDS`, `INCUBATOR_COMMANDS`, or any existing symbol from `spechatch.cli`, **THEN** all public entrypoints, CLI flags, exit codes, and existing test monkeypatch targets behave identically with zero regressions.
- [x] **AC-2:** **GIVEN** the decomposed `src/spechatch/cli/*.py` modules, **WHEN** inspecting module sizes and running quality gates (`make lint`, `make typecheck`, `spechatch test run`, `spechatch verify`), **THEN** no single CLI module exceeds ~1,500 lines and all tests and verification checks pass with zero findings.
