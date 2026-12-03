---
id: '000051'
kind: spec
title: Markdown CLI Reference Exporter (spechatch man --markdown)
status: done
version: 0.50.0
authors:
- ctasca
created: '2026-12-03 13:41'
updated: '2026-12-03 13:47'
files:
  - src/spechatch/manpage.py
  - src/spechatch/cli.py
  - README.md
  - docs/cli-reference.md
tests:
  required: true
  files:
    - tests/test_cli_help_and_man.py
    - tests/test_readme_docs.py
---

# 000051 — Markdown CLI Reference Exporter (`spechatch man --markdown`)

## 1. Intent & Problem

Currently, `spechatch man` outputs Unix roff/troff source (`--raw`), opens the system `man` pager, or installs `man1` files (`--install`), while `docs/cli-reference.md` has to be regenerated via an ad-hoc script. Moreover, Windows users (who lack Unix `man`) and teams who want offline Markdown CLI docs for wikis or LLM prompts have no built-in way to export clean Markdown documentation from their installed `spechatch` version.

Adding `--markdown` and `-o / --output PATH` to `spechatch man` makes complete or single-command Markdown CLI documentation a first-class, deterministic, cross-platform feature — and lets `spechatch` dogfood `spechatch man --markdown -o docs/cli-reference.md` with an automated zero-drift test.

## 2. Scope & Non-Goals

### In Scope
- Add `render_markdown_reference(parser, command=None, *, local_commands=None, incubator_commands=None) -> str` in `src/spechatch/manpage.py`:
  - Renders either the complete CLI reference (`command=None`: Global Options, grouped Commands Index, and every top-level command with nested subcommands, options, choices, examples, relevant files, exit codes, and `See also`) or a single command's full Markdown reference (`command="<cmd>"`).
  - Raises `ManPageError` if an unknown `command` is requested.
- Extend `spechatch man [COMMAND]` in `src/spechatch/cli.py`:
  - Add `--markdown` to `man_mode` mutually exclusive group alongside `--raw` and `--install`.
  - Add `-o / --output PATH` (writes rendered Markdown with UTF-8 LF line endings, creating parent directories if needed).
  - Works anywhere (no `spechatch.project.yml` required).
- Update `COMMAND_DOCS["man"]` in `src/spechatch/manpage.py` and `README.md`.
- Dogfood `spechatch man --markdown -o docs/cli-reference.md` to regenerate `docs/cli-reference.md`.
- Add unit tests in `tests/test_cli_help_and_man.py` (full `--markdown`, single-command `--markdown`, `-o PATH`, unknown command error) and a zero-drift assertion in `tests/test_readme_docs.py` confirming `docs/cli-reference.md` stays in sync with `render_markdown_reference()`.

### Out of Scope
- HTML or PDF export formats.

## 3. Acceptance Criteria

- [x] **AC-1:** **GIVEN** `spechatch man --markdown`, **WHEN** run from any directory (with or without `spechatch.project.yml`), **THEN** it prints a deterministic GitHub-Flavored Markdown reference covering Global Options and every top-level command, nested subcommand, flag, example, file, and exit code.
- [x] **AC-2:** **GIVEN** `spechatch man <command> --markdown` (e.g. `spechatch man ci --markdown`), **WHEN** run, **THEN** it prints the Markdown reference for that single command (and exits `1` with a clear error for an unknown command).
- [x] **AC-3:** **GIVEN** `spechatch man --markdown -o <path>`, **WHEN** run, **THEN** it writes UTF-8 LF Markdown to `<path>`, and `docs/cli-reference.md` matches `render_markdown_reference()` with zero drift (verified by automated test).
- [x] **AC-4:** **GIVEN** `make check` and `spechatch verify`, **WHEN** executed, **THEN** all lint, typecheck, test, and verification checks pass with 0 issues.
