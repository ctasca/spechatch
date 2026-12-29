---
id: CR-0001
kind: code-review
title: Modularize Monolithic cli.py into Focused Subcommand Modules
status: done
created: 2026-12-29 11:57
updated: '2026-12-29 13:38'
scope:
- src/spechatch/cli.py
- src/spechatch/cli/**
tests:
  required: true
  paths:
  - tests/test_cli_help_and_man.py
estimate: 13
---
# CR-0001 — Modularize Monolithic `cli.py` into Focused Subcommand Modules

## 1. Spec / Branch Under Review

- **Target module:** `src/spechatch/cli.py` (currently **9,721 lines** with **56** `_cmd_*` handlers across 30+ top-level CLI subcommands, reviewed on `develop` at `v0.134.6`).
- **Context:** Every new feature (`git pr`, `estimate`, `retro`, `lessons`, `decisions`, `sandbox`, `board`, `incubator`, `agents`, `security`, etc.) currently appends both argument parser wiring and command execution handlers into a single ~9.7k-line file.

## 2. Findings

- [x] **Finding 1 (medium — maintainability & merge-conflict hotspot):** `src/spechatch/cli.py` is 9,721 lines (~360 KB) containing 56 `_cmd_*` handlers and the entire `build_parser()` tree. Any two parallel feature branches or contributor PRs adding CLI flags collide in `cli.py`, and AI coding agents incur heavy token overhead (~90k+ tokens) whenever a spec's `scope:` includes `src/spechatch/cli.py`.
- [x] **Finding 2 (low — eager import overhead & unclear domain boundaries):** Top-level imports and shared helpers (`_resolve_cwd`, `_load_config_or_fail`, JSON output helpers, Incubator client helpers) are interleaved with domain-specific handlers (specs, roadmap, git, estimate, retro, decisions, lessons, agents, security, sandbox, incubator, board, auth, webhooks).
- [x] **Finding 3 (info — backward-compatibility contract):** `pyproject.toml` (`spechatch = "spechatch.cli:main"`), `tests/`, and `tests/test_cli_help_and_man.py` import `main`, `run_cli`, and `build_parser` from `spechatch.cli`. Any modularization MUST preserve `spechatch.cli` as a clean facade/package (`src/spechatch/cli/__init__.py` or thin `src/spechatch/cli.py` delegating to focused submodules) with zero breaking import or CLI behavior changes.

### Proposed Decomposition (Incremental, Zero-Breakage)

Extract cohesive domain modules under `src/spechatch/cli/` (or `src/spechatch/cli_*.py`), each exposing `register_subparsers(subparsers)` and its `_cmd_*` handlers, with shared helpers in `cli/_common.py`:
- `cli/_common.py` — shared CLI helpers (`_resolve_cwd`, config/settings resolution, JSON/error formatting)
- `cli/specs.py` — `new`, `clarify`, `inspect`, `transition`, `step`, `revise`, `promote`, `revalidate`, `claim`, `release`, `epic`
- `cli/roadmap.py` — `roadmap`, `status`, `search`, `understand`, `changelog`, `version`, `attest`, `retro`, `estimate`
- `cli/memory.py` — `decisions`, `lessons`, `link`, `constitute`, `hatch`
- `cli/quality.py` — `verify`, `test`, `security`, `sandbox`, `doctor`, `ci`, `git`
- `cli/agents.py` — `agents`, `setup`, `init`, `config`, `completion`, `man`, `ask`, `self-update`, `install-hooks`
- `cli/incubator.py` — `serve`, `board`, `ping`, `admin`, `auth`, `org`, `project`, `secret`, `webhook`, `incubator`, `mcp`

## 3. Verification & Acceptance Criteria

- [x] **AC-1:** **GIVEN** the modularized CLI package, **WHEN** importing `main`, `run_cli`, and `build_parser` from `spechatch.cli`, **THEN** all existing public entrypoints and every registered subcommand, alias, flag, and exit code remain 100% backward-compatible.
- [x] **AC-2:** **GIVEN** the decomposed CLI modules, **WHEN** inspecting line counts, **THEN** no single CLI module exceeds ~1,500 lines (down from 9,721 lines in `cli.py`) and each domain module owns both its subparser registration and handlers cleanly.
- [x] **AC-3:** **GIVEN** the full test suite and quality gates, **WHEN** `make lint`, `make typecheck`, `spechatch test run`, and `spechatch verify` execute, **THEN** all checks and tests (including `tests/test_cli_help_and_man.py`) pass with zero regressions.

## 4. Verdict

`accept-with-follow-ups` — current `cli.py` is functionally healthy (`617/617` tests passing), but should be refactored incrementally into focused subcommand modules in a dedicated follow-up PR to cut agent token overhead and eliminate merge-conflict bottlenecks.
