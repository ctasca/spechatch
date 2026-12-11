---
id: '000076'
kind: spec
title: Interactive Decision Wizard, Scope File Picker, and Shell Autocompletion
status: done
epic_id: E-0004
depends_on:
  - '000073'
version: 0.71.0
authors:
  - ctasca
created: '2026-12-11 10:45'
updated: '2026-12-11 12:19'
files:
  - src/spechatch/decisions_wizard.py
  - src/spechatch/cli.py
  - src/spechatch/completion.py
  - src/spechatch/manpage.py
  - docs/cli-reference.md
  - README.md
tests:
  required: true
  files:
    - tests/test_decisions_wizard.py
---

# 000076 — Interactive Decision Wizard, Scope File Picker, and Shell Autocompletion

## 1. Problem Statement

Authoring an architectural decision via CLI flags (`--choice`, `--rejected`, `--reason`, `--scope`, `--specs`) is great for scripts and agents, but tedious for humans in the terminal — and typos in `--scope` globs silently fail to match files until `spechatch verify` warns later. Meanwhile, native shell completion (`spechatch completion`) does not yet complete `--scope` file paths or `--spec`/`--specs` spec IDs on `spechatch decisions`.

## 2. Scope & Contracts

### 2.1. Zero-Dependency Interactive Wizard (`spechatch decisions add -i` / `--interactive`)

- Triggered explicitly via `spechatch decisions add -i` / `--interactive`, OR automatically when `spechatch decisions add` is invoked without `--choice` and `--reason` while `stdin.isatty()` is `True`.
- When `--choice` or `--reason` is omitted in a **non-TTY** stream (and `-i` is not passed), exits cleanly with code `1` and an actionable usage message (never hangs in CI!).
- Step-by-step prompts (zero third-party TUI dependencies, pure stdlib `input()` + optional `readline` Tab-completion on POSIX):
  1. **Choice** *(required; re-prompts if blank)*
  2. **Rejected alternatives** *(optional, comma-separated)*
  3. **Reason** *(required; re-prompts if blank)*
  4. **Affected spec IDs** *(optional; shows discovered active/recent specs as a hint; supports comma-separated IDs or `?keyword` search)*
  5. **Scope file/glob picker** *(repeatable loop until empty Enter):*
     - Enter a path or glob directly (with POSIX `readline` file-path Tab-completion).
     - Type `?keyword` (e.g. `?auth` or `?status`) to list numbered matching repository files and directories (skipping `.git`, `.venv`, `node_modules`, `__pycache__`, `dist`, `build`) and select one or more by number (e.g. `1,3` or `2`).
     - After each entered pattern, immediately prints a **live match preview**:
       - `✓ Matches N file(s): src/auth/oidc.py, ...`
       - or `⚠ Matches 0 files — keep anyway? [y/N]` (if `n`/Enter, discards the typo so the user can re-enter!).
  6. **Confirmation summary** showing `Choice`, `Rejected`, `Reason`, `Specs`, and `Scope` before creating the standalone decision file (and syncing to Incubator if `--remote` / auto-sync is enabled).

### 2.2. Native Shell Autocompletion (`src/spechatch/completion.py`)

- Wire `spechatch decisions` subcommands (`list`, `show`, `add`, `supersede`, `deprecate`) into dynamic completion (`__complete`):
  - `decisions show <TAB>`, `decisions supersede <TAB>`, `decisions deprecate <TAB>`, and `--by <TAB>` → live discovered `DEC-*` decision IDs!
  - `--spec <TAB>` and `--specs <TAB>` → live discovered spec IDs!
  - `--scope <TAB>` and `--file <TAB>` → repository file paths!

## 3. Acceptance Criteria

- [x] **AC-1:** **GIVEN** a user runs `spechatch decisions add -i` (tested with injected stdin/stdout streams), **WHEN** they enter `Choice`, `Rejected`, `Reason`, `Specs`, and `Scope` patterns (including `?keyword` numbered selection), **THEN** the wizard creates a valid standalone `DEC-0001-<slug>.md` file with all fields populated and zero third-party TUI dependencies.
- [x] **AC-2:** **GIVEN** a user enters a typo scope pattern matching 0 files during the wizard, **WHEN** prompted `keep anyway? [y/N]`, **THEN** answering `n` discards the 0-match glob while answering `y` keeps it, and a valid glob prints `Matches N file(s)` live.
- [x] **AC-3:** **GIVEN** `spechatch decisions add` invoked without `--choice`/`--reason` in a non-TTY stream, **WHEN** executed, **THEN** it exits with code `1` and an actionable error message without hanging.
- [x] **AC-4:** **GIVEN** `spechatch __complete` for `decisions show`, `decisions supersede`, `decisions deprecate`, `--by`, `--spec`, and `--scope`, **WHEN** invoked in a repo with specs and decisions, **THEN** it returns matching `DEC-*` IDs, spec IDs, and repo file paths respectively.
- [x] **AC-5:** **GIVEN** updated `manpage.py`, `docs/cli-reference.md`, `README.md`, and `tests/test_decisions_wizard.py`, **WHEN** `make check` and `spechatch verify` run, **THEN** all checks and tests pass with 0 issues.

## 4. Out of Scope

- Adding heavy third-party TUI libraries (`textual`, `curses`, `prompt_toolkit`).
- Adding new MCP tools (MCP surface remains strictly 19 tools).
