---
id: '000082'
kind: spec
title: Read-Only Setup and Onboarding Summary (spechatch setup summarize)
status: done
version: 0.75.0
epic_id: E-0005
depends_on:
  - '000081'
authors:
  - ctasca
created: '2026-12-14 09:15'
updated: '2026-12-14 09:32'
files:
  - src/spechatch/setup_summary.py
  - src/spechatch/cli.py
  - src/spechatch/manpage.py
  - docs/cli-reference.md
tests:
  required: true
  files:
    - tests/test_setup_summarize.py
    - tests/test_readme_docs.py
---

# 000082 — Read-Only Setup and Onboarding Summary (spechatch setup summarize)

## 1. Intent & Problem

When onboarding a new teammate, reviewing a repository's SpecHatch configuration, or filing an issue, developers currently have to inspect `spechatch.project.yml`, `spechatch agents status`, `.git/hooks/pre-commit`, `spechatch status`, and MCP configuration separately. `spechatch setup summarize` provides a single, strictly read-only, secret-free snapshot of the repository's SpecHatch setup in `text`, `markdown`, or `json` format — ready to inspect locally or paste directly into onboarding docs and PR descriptions.

## 2. Scope & Non-Goals

### In Scope
- Add `summarize` subcommand under `spechatch setup` in `src/spechatch/cli.py`:
  - `spechatch setup summarize [--format text|markdown|json] [--output PATH] [--profile core|full]`
- Create `src/spechatch/setup_summary.py` with:
  - `SetupSummary` Pydantic model capturing project metadata, initialization & constitution status, detected languages/frameworks/package managers (`scan_repository`), configured test runners & canonical command entrypoints, AI IDE targets & Universal Agent Compiler state, managed skills/rules sync statuses, Git pre-commit hook status, spec & active architectural decision counts, secret-free Incubator connection status (`incubator_configured`, sanitized `incubator_url_host` without credentials, `incubator_auto_sync`, boolean `api_key_configured` / `database_url_configured`), and copy-paste MCP JSON snippet (`core` or `full`).
  - Deterministic renderers: `render_setup_summary_text()`, `render_setup_summary_markdown()`, and `render_setup_summary_json()`.
- Optional `--output PATH` flag writing the rendered summary to disk (creating parent directories if needed) and printing a confirmation message.
- Graceful handling of uninitialized repositories (missing `spechatch.project.yml`): exits `0`, reports `initialized: false`, displays detected stack, and prints a pointer to `spechatch setup wizard`.
- Update `src/spechatch/manpage.py` and regenerate `docs/cli-reference.md`.

### Out of Scope
- `spechatch setup self-update` (Phase C, Spec 3 of `E-0005`).
- Making live network calls to the Incubator server (`setup summarize` is strictly local and offline).
- Exposing or exporting raw secret values (`SPECHATCH_API_KEY`, `SPECHATCH_DATABASE_URL`, passwords, or webhook secrets).

## 3. Acceptance Criteria

- [x] **AC-1:** **GIVEN** a `spechatch`-initialized repository, **WHEN** `spechatch setup summarize --format text`, `--format markdown`, and `--format json` are executed, **THEN** each exits with code `0` and includes project metadata, detected stack, test runners, canonical commands, AI IDE targets & compiler status, skill/rule sync status, Git hook status, spec/decision counts, and the MCP config snippet.
- [x] **AC-2:** **GIVEN** a repository with sensitive secrets (`SPECHATCH_API_KEY`, `SPECHATCH_DATABASE_URL` containing credentials, `SPECHATCH_ADMIN_PASSWORD`) stored in `.spechatch/.env` or global env, **WHEN** `spechatch setup summarize` is executed in `text`, `markdown`, or `json` format, **THEN** zero raw secret values or database credentials appear anywhere in stdout or the written file, while boolean configuration flags (`api_key_configured`, `database_url_configured`) accurately reflect presence.
- [x] **AC-3:** **GIVEN** `--output <path>` is passed to `spechatch setup summarize`, **WHEN** the command executes, **THEN** the rendered summary is written to `<path>` (creating parent directories as needed) with exit code `0`.
- [x] **AC-4:** **GIVEN** an uninitialized directory without `spechatch.project.yml`, **WHEN** `spechatch setup summarize` is executed, **THEN** the command exits with code `0`, sets `initialized: false` in JSON output, reports statically detected stack info, and suggests running `spechatch setup wizard`.
- [x] **AC-5:** **GIVEN** `--profile core` is passed to `spechatch setup summarize`, **WHEN** rendered, **THEN** the embedded MCP snippet includes `"--profile", "core"`.

## 4. Edge Cases, Empty States & Error Handling

- **URL with embedded credentials (`https://user:pass@host:8787/path`):** `incubator_url_host` strips username, password, query, and fragment, retaining only `scheme://hostname[:port]`.
- **No `.git` directory:** `git_hook_installed` reports `false` cleanly without raising an error.
- **Invalid `spechatch.project.yml`:** Fails cleanly with exit code `1` and prints the `ConfigError` message to `stderr`.
- **Docs & CLI reference sync:** Regenerate `docs/cli-reference.md` via `uv run --all-extras spechatch man --markdown -o docs/cli-reference.md`.

## 5. Clarifications / Open Questions

- None — scope, formats (`text`, `markdown`, `json`), and strict secret-free guarantees are defined in `E-0005`.
