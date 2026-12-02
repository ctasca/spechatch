---
id: '000026'
kind: spec
title: Rich CLI Descriptions and Comprehensive Unix Man Page Documentation
status: done
version: 0.25.0
authors:
- ctasca
created: '2026-11-30 13:55'
updated: '2026-11-30 14:09'
files:
  - src/spechatch/manpage.py
  - src/spechatch/cli.py
tests:
  required: true
  files:
    - tests/test_cli_help_and_man.py
---

# 000026 — Rich CLI Descriptions and Comprehensive Unix Man Page Documentation

## 1. Intent & Problem

While `000017` introduced grouped `spechatch --help` and dynamic Unix man page generation (`spechatch man [COMMAND]`), per-command man pages (`spechatch-<cmd>(1)`) currently repeat only the one-line `--help` summary and omit practical `EXAMPLES`, `EXIT STATUS`, relevant `FILES`, and cross-referenced `SEE ALSO` entries. Similarly, several subcommands in `cli.py` lack rich `description=` prose and clear default/behavior hints on options.

This specification delivers Phase 5a from `spechatch-incubator-blueprint.md`: upgrading `src/spechatch/manpage.py` and `src/spechatch/cli.py` so every single command's `--help` and `spechatch man <command>` page serves as genuinely thorough, copy-pasteable terminal reference documentation.

## 2. Scope & Non-Goals

### In Scope
- **Comprehensive per-command documentation registry (`COMMAND_DOCS` in `src/spechatch/manpage.py`):**
  - Covers every registered top-level command (all 15 Local SDD commands + all 11 Incubator & Team commands) with:
    - Detailed multi-sentence `description` explaining purpose, workflow context, and local vs. remote behavior.
    - At least 2 concrete, copy-pasteable `examples` (`(command_line, explanation)`).
    - Explicit `exit_codes` (`0`, `1`, etc.) rendered in `.SH EXIT STATUS`.
    - Command-specific `files` (when applicable) rendered in `.SH FILES`.
    - Related command cross-references (`see_also`) rendered in `.SH SEE ALSO`.
- **Enhanced `render_root_manpage()` and `render_command_manpage()` in `src/spechatch/manpage.py`:**
  - Root `spechatch(1)` gains `.SH EXIT STATUS`, expanded `.SH DESCRIPTION` (Standalone Local SDD vs. Optional Multi-Project Incubator vs. Native MCP), and comprehensive `.SH EXAMPLES`.
  - Every `spechatch-<cmd>(1)` page renders `.SH DESCRIPTION`, `.SH ARGUMENTS` / `.SH OPTIONS`, `.SH SUBCOMMANDS` (with nested descriptions and options), `.SH EXAMPLES`, `.SH EXIT STATUS`, `.SH FILES` (when present), `.SH ENVIRONMENT` (when relevant), and `.SH SEE ALSO`.
- **Richer `cli.py` subparser descriptions & option help text:**
  - Populate `description=` on subcommand parsers in `build_parser()` (pulling from `COMMAND_DOCS` or rich prose) so `spechatch <cmd> --help` is immediately informative even without opening `man`.
  - Clarify option help strings and defaults across subcommands.
- **Automated coverage guard (`tests/test_cli_help_and_man.py`):**
  - Verify `COMMAND_DOCS` covers 100% of registered CLI commands (no missing or orphaned entries).
  - Verify every command's `spechatch man --raw <cmd>` output contains `.SH DESCRIPTION`, `.SH EXAMPLES`, `.SH EXIT STATUS`, and `.SH SEE ALSO`.

### Out of Scope
- Translating man pages into non-English locales.
- Changing CLI flags, subcommand names, or runtime behavior.

## 3. Acceptance Criteria (EARS)

- [x] **AC-1:** WHEN `tests/test_cli_help_and_man.py` inspects `COMMAND_DOCS` against `build_parser()`, THE SYSTEM SHALL confirm every registered top-level CLI command has a dedicated documentation entry with non-empty `description`, at least 2 `examples`, and `exit_codes`.
- [x] **AC-2:** WHEN a user runs `spechatch man --raw <command>` for any registered command, THE SYSTEM SHALL output a valid roff page containing `.SH NAME`, `.SH SYNOPSIS`, `.SH DESCRIPTION`, `.SH EXAMPLES`, `.SH EXIT STATUS`, and `.SH SEE ALSO`.
- [x] **AC-3:** WHEN a user runs `spechatch man --raw`, THE SYSTEM SHALL output an enriched `spechatch(1)` page including `.SH EXIT STATUS`, grouped Local SDD and Incubator commands, all `SpechatchSettings` `SPECHATCH_*` environment variables, and end-to-end examples.
- [x] **AC-4:** WHEN a user runs `spechatch <command> --help` for any top-level command, THE SYSTEM SHALL display the enriched multi-sentence command description alongside its options and subcommands.
- [x] **AC-5:** WHEN `spechatch man --install --dir <tmp>` runs, THE SYSTEM SHALL install valid, roff-escaped `.1` pages for `spechatch.1` and every `spechatch-<command>.1`.

## 4. Edge Cases, Empty States & Error Handling

- **Roff escaping in examples:** Examples containing quotes, dashes (`--remote`, `--lang`), or paths (`.spechatch/.env`, `~/.config/spechatch/.env`) must be safely roff-escaped so `man` renders them cleanly and copy-pastable.
- **Future command drift guard:** The parity test between `COMMAND_DOCS` and `build_parser()` ensures future commands cannot ship without real man-page docs.

## 5. Clarifications / Open Questions

- None.
