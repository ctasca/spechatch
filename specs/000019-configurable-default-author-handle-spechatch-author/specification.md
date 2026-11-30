---
id: '000019'
kind: spec
title: Configurable Default Author Handle (SPECHATCH_AUTHOR)
status: done
version: 0.19.0
authors:
- ctasca
created: '2026-11-30 11:06'
updated: '2026-11-30 11:11'
files:
  - src/spechatch/settings.py
  - src/spechatch/cli.py
  - src/spechatch/mcp_server.py
  - src/spechatch/manpage.py
  - .env.example
  - README.md
tests:
  required: true
  files:
    - tests/test_default_author.py
    - tests/test_readme_docs.py
---

# 000019 — Configurable Default Author Handle (`SPECHATCH_AUTHOR`)

## 1. Intent & Problem

When scaffolding specs via `spechatch new` or the `spechatch_new_spec` MCP tool, developers currently must pass `--author <handle>` every time to populate `authors:` in YAML frontmatter. Omitting `--author` leaves `authors:` empty, causing local specs to lack attribution and Incubator upserts to fall back to the API principal (or `"anonymous"` in open mode).

This specification delivers Phase 4b from `spechatch-incubator-blueprint.md`: a typed `SPECHATCH_AUTHOR` setting in `SpechatchSettings` so developers can configure their default author handle once (in process env, repo-local `.spechatch/.env`, `.env`, or user-global `~/.config/spechatch/.env` via `spechatch secret put AUTHOR <handle>`) and have `spechatch new` and `spechatch_new_spec` auto-populate `authors:` automatically.

## 2. Scope & Non-Goals

### In Scope
- Add `author: str | None = None` to `SpechatchSettings` and `_OptionalSettingsFields` in `src/spechatch/settings.py`, supporting both shared `SPECHATCH_AUTHOR` and project-prefixed `SPECHATCH_<SECRET_PREFIX>_AUTHOR` under existing strict layer precedence (`env > .spechatch/.env > .env > ~/.config/spechatch/.env`).
- Wire default author resolution into `spechatch new` (`src/spechatch/cli.py`) and `SpechatchMCPToolset.new_spec` (`src/spechatch/mcp_server.py`) with strict precedence:
  1. Explicit `--author` flag / `author` argument
  2. `SPECHATCH_AUTHOR` (from `load_settings(...)`)
  3. Unset (no `authors:` key written to frontmatter)
- Add `author` description to `_ENV_DESCRIPTIONS` in `src/spechatch/manpage.py`.
- Document `SPECHATCH_AUTHOR` in `.env.example` and `README.md`.
- Add unit and integration tests in `tests/test_default_author.py`.

### Out of Scope
- Auto-detecting author from `git config user.name` / `user.email` (explicit opt-in via `SPECHATCH_AUTHOR` keeps behavior deterministic across CI, containers, and multi-identity setups).
- Supporting comma-separated multi-author lists in `SPECHATCH_AUTHOR` (single handle per user machine; frontmatter `authors:` remains a list for manual additions).

## 3. Acceptance Criteria (EARS)

- [x] **AC-1:** WHEN `SPECHATCH_AUTHOR` (or `SPECHATCH_<PREFIX>_AUTHOR`) is configured in process env, `.spechatch/.env`, `.env`, or `~/.config/spechatch/.env`, THE SYSTEM SHALL load it via `SpechatchSettings` respecting standard layer precedence.
- [x] **AC-2:** WHEN `spechatch new <kind> "<title>"` is run without `--author` and `SPECHATCH_AUTHOR` is non-empty, THE SYSTEM SHALL auto-populate `authors: [<handle>]` in the generated spec's YAML frontmatter (and use that handle when computing remote `Idempotency-Key`s).
- [x] **AC-3:** WHEN `spechatch new` is run with an explicit `--author <override>`, THE SYSTEM SHALL use `<override>` instead of `SPECHATCH_AUTHOR`.
- [x] **AC-4:** WHEN `SpechatchMCPToolset.new_spec(...)` is called without `author` and `SPECHATCH_AUTHOR` is set, THE SYSTEM SHALL auto-populate `authors: [<handle>]` (and allow explicit `author` to override it).
- [x] **AC-5:** WHEN `SPECHATCH_AUTHOR` is unset or whitespace-only and `--author` is omitted, THE SYSTEM SHALL omit `authors:` from frontmatter (preserving existing behavior).
- [x] **AC-6:** WHEN the automated test suite runs, THE SYSTEM SHALL verify `SPECHATCH_AUTHOR` is documented in `.env.example`, `README.md`, and `spechatch man --raw`.

## 4. Edge Cases, Empty States & Error Handling

- **Whitespace-only `SPECHATCH_AUTHOR` (e.g., `"   "`):** Strip and treat as unset so empty strings are never written into `authors:`.
- **Per-project override:** Setting `SPECHATCH_<PREFIX>_AUTHOR` in `~/.config/spechatch/.env` or `SPECHATCH_AUTHOR` in `.spechatch/.env` overrides a global shared `SPECHATCH_AUTHOR` cleanly via existing `load_settings()` layer precedence.

## 5. Clarifications / Open Questions

- None — requirements are unambiguous and align directly with `SpechatchSettings` conventions.
