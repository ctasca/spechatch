---
id: '000017'
kind: spec
title: Grouped CLI Help and Unix Man Page Generator
status: done
version: 0.17.0
created: '2026-11-30 09:49'
updated: '2026-11-30 10:16'
files:
  - src/spechatch/cli.py
  - src/spechatch/manpage.py
  - README.md
tests:
  required: true
  files:
    - tests/test_cli_help_and_man.py
    - tests/test_readme_docs.py
---

# 000017 — Grouped CLI Help and Unix Man Page Generator

## 1. Intent & Problem

As `spechatch` has grown to 22+ subcommands spanning standalone local Spec-Driven Development (SDD) workflows and optional multi-developer Incubator server coordination, two CLI documentation gaps have emerged:

1. `spechatch --help` displays a single flat list of all commands, making it harder for solo/local users to immediately distinguish standalone SDD commands from optional Incubator/Team commands.
2. Users have no built-in Unix `man` page documentation (`man spechatch`, `man spechatch-new`, etc.) to browse comprehensive command reference, options, environment variables, and examples directly in their terminal.

This specification introduces:
- Grouped `spechatch --help` output separating **Local SDD Commands** and **Incubator & Team Commands (optional)** while preserving alphabetical sorting within each group.
- A zero-dependency Unix roff/troff man page generator (`src/spechatch/manpage.py`) and `spechatch man` command that dynamically derives manual pages from `build_parser()` and `SpechatchSettings` so documentation never drifts from the live CLI.

## 2. Scope & Non-Goals

### In Scope
- **Grouped root `--help` formatter** in `src/spechatch/cli.py`:
  - Splits top-level subcommands into two clearly labeled sections:
    - `local SDD commands:` (`agents`, `constitute`, `create`, `init`, `install-hooks`, `man`, `new`, `roadmap`, `rules`, `secret`, `skills`, `step`, `test`, `verify`)
    - `incubator & team commands (optional):` (`admin`, `approve`, `bootstrap`, `claim`, `context`, `epic`, `revise`, `serve`, `sync`)
  - Preserves alphabetical ordering inside each group and in subcommand `--help` listings (preserving `HF-0004` behavior).
  - Keeps every command callable directly regardless of whether an incubator is configured.
- **Dynamic Unix man page generator** (`src/spechatch/manpage.py`):
  - Renders valid roff/troff (`man(7)`) manual pages with `.TH`, `NAME`, `SYNOPSIS`, `DESCRIPTION`, `OPTIONS`, `COMMANDS` (grouped for root page; subcommands for nested commands like `roadmap`, `secret`, `test`, `admin`, `epic`, `create`), `ENVIRONMENT` (derived from `SpechatchSettings`), `FILES`, `EXAMPLES`, and `SEE ALSO`.
  - Supports generating both the main `spechatch(1)` page and per-command `spechatch-<cmd>(1)` pages (e.g., `spechatch-new.1`, `spechatch-roadmap.1`).
  - Escapes roff special characters cleanly (leading `.` / `'`, backslashes `\`, hyphens `-`).
- **New `spechatch man` CLI command**:
  - `spechatch man [command]` — renders the requested man page (default: `spechatch(1)`) to a temporary file and opens it via the system `man` pager (falling back to plain stdout if `man` is unavailable or `--raw` is passed).
  - `spechatch man --raw [command]` — prints raw roff source to stdout (useful for packaging, piping to `mandoc`/`groff`, or inspection).
  - `spechatch man --install [--dir PATH] [--all]` — writes `spechatch.1` (and with `--all`, or by default all `spechatch.1` + `spechatch-<cmd>.1` pages) into `~/.local/share/man/man1` (or `--dir`) so native `man spechatch` / `man spechatch-<cmd>` works directly in the shell, printing a concise `MANPATH` tip if the target directory is not already on `MANPATH`.
- **Documentation & Tests**:
  - Update `README.md` with `spechatch man` usage and options.
  - Add comprehensive `tests/test_cli_help_and_man.py`.

### Out of Scope
- Localized (non-English) man pages (deferred to a future i18n follow-up).
- Hiding or disabling incubator subcommands when no incubator is configured (decided against in favor of grouped `--help`).
- Distributing pre-built `.1` files via Homebrew/apt system-wide `/usr/local/share/man` (handled by package maintainers using `spechatch man --install --dir ...`).

## 3. Acceptance Criteria (EARS)

- [x] **AC-1:** WHEN a user runs `spechatch --help`, THE SYSTEM SHALL display top-level commands grouped under **Local SDD Commands** and **Incubator & Team Commands (optional)**, sorted alphabetically within each group, with every registered CLI command belonging to exactly one group.
- [x] **AC-2:** WHEN a user runs `spechatch man --raw`, THE SYSTEM SHALL output a valid roff `spechatch(1)` manual page containing `.TH SPECHATCH 1`, `NAME`, `SYNOPSIS`, `DESCRIPTION`, `OPTIONS`, grouped `COMMANDS`, `ENVIRONMENT` (covering all `SpechatchSettings` `SPECHATCH_*` variables), `FILES`, `EXAMPLES`, and `SEE ALSO`.
- [x] **AC-3:** WHEN a user runs `spechatch man --raw <command>`, THE SYSTEM SHALL output a valid roff `spechatch-<command>(1)` manual page containing that command's synopsis, description, arguments/options, and any nested subcommands (e.g. `spechatch man --raw secret`).
- [x] **AC-4:** WHEN a user runs `spechatch man <unknown_command>`, THE SYSTEM SHALL exit with code `1` and print a clear error listing valid commands.
- [x] **AC-5:** WHEN a user runs `spechatch man [command]` without `--raw` or `--install`, THE SYSTEM SHALL write the generated roff page to a temporary file and invoke the system `man` viewer (falling back cleanly to stdout with a notice if `man` is not found on `PATH`).
- [x] **AC-6:** WHEN a user runs `spechatch man --install [--dir PATH]`, THE SYSTEM SHALL install `spechatch.1` and all `spechatch-<command>.1` pages into the target directory (default `~/.local/share/man/man1`), creating parent directories as needed, and print installed count plus a `MANPATH` tip when appropriate.
- [x] **AC-7:** WHEN the automated test suite runs, THE SYSTEM SHALL verify group completeness (no ungrouped CLI commands), alphabetical ordering within groups and subcommands, roff generation for root and every subcommand, `--install` file creation, and `README.md` documentation parity.

## 4. Edge Cases, Empty States & Error Handling

- **Unknown command passed to `spechatch man <bad>`:** Exit with code `1` and print `Error: Unknown command '<bad>'. Available commands: ...`.
- **Missing `man` executable on `PATH` (e.g., minimal container/Windows):** Fall back cleanly to printing the rendered roff/text to stdout or a clear message rather than crashing with `FileNotFoundError`.
- **Unwritable `--dir` on `--install`:** Catch `OSError` and exit with code `1` and a clear error message.
- **Roff escaping:** Leading `.` or `'` on lines and `\` characters in option help text must be escaped so `man` / `groff` / `mandoc` never misinterpret prose as roff macros.
- **Mutual exclusivity:** `--raw` and `--install` are mutually exclusive CLI flags.

## 5. Clarifications / Open Questions

- Resolved with user:
  - Chose **Option B** (grouped `--help` into Local SDD Commands vs. Incubator & Team Commands) over hiding commands.
  - Requested real Unix `man` page support generated from the CLI with both direct viewing (`spechatch man`) and local installation (`spechatch man --install`).
