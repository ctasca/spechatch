---
id: '000013'
kind: spec
title: Create Blueprint Scaffolding Command
status: done
version: 0.13.0
authors:
- carlo.tasca
created: 2026-11-28 13:33
updated: 2026-11-28 13:36
tests:
  required: true
  pytest:
  - tests/test_create_blueprint.py
  - tests/test_readme_docs.py
---

# 000013 — Create Blueprint Scaffolding Command

## 1. Intent & Problem

Before breaking a new platform or major initiative into Epics and Specs, teams start with a high-level architecture **Blueprint** (vision, goals/non-goals, architecture trade-offs, data contracts, repository layout, security guardrails, and phased roadmap). Today users have to author blueprint Markdown files from scratch. Providing `spechatch create blueprint --name <name> [--template <path>] [--output <path>] [--force]` gives teams an instant, consistent starting point using either a built-in template or their own Markdown template file.

## 2. Scope & Non-Goals

### In Scope
- **Blueprint Renderer (`src/spechatch/blueprint.py`):**
  - Built-in Markdown blueprint template covering Executive Summary, Goals & Non-Goals, System Architecture & Trade-Offs, Data Model & Contracts, Proposed Repository Layout, Security & Operations Guardrails, Phased Roadmap, and Open Questions.
  - Template resolution priority:
    1. Explicit `--template <path>` (raises `BlueprintError` if file does not exist or is unreadable).
    2. Project override `<templates_dir>/blueprint.md` (default `.spechatch/templates/blueprint.md`) if present.
    3. Built-in blueprint template.
  - Placeholder substitution for `{{name}}`, `{{slug}}`, `{{project}}`, and `{{date}}` (leaving unknown placeholders untouched).
  - Default output path `<slug>-blueprint.md` in `cwd` (overridable via `--output <path>`), creating parent directories if needed and refusing to overwrite an existing file unless `--force` is passed.
- **CLI Subcommand (`src/spechatch/cli.py`):**
  - `spechatch create blueprint --name <name> [--template <path>] [--output <path>] [--force]`.
  - Works even in a brand-new directory before `spechatch init` has been run (falling back to directory name for `{{project}}` and `.spechatch/templates/blueprint.md` for local override).
- **Documentation (`README.md`):**
  - Document `spechatch create blueprint` and all flags so `tests/test_readme_docs.py` passes.

### Out of Scope
- Registering blueprints as numbered spec rows in `specs/ROADMAP.md` (blueprints are pre-Epic architecture docs).
- Additional `spechatch create <other>` scaffolders (the `create` subcommand group makes future additions straightforward).

## 3. Acceptance Criteria (EARS)

- [x] **AC-1:** WHEN a user runs `spechatch create blueprint --name "Payment Engine"`, THE SYSTEM SHALL create `payment-engine-blueprint.md` using the built-in blueprint template with `{{name}}`, `{{slug}}`, `{{project}}`, and `{{date}}` substituted.
- [x] **AC-2:** WHEN a user passes `--template path/to/custom.md`, THE SYSTEM SHALL render the blueprint from that file with placeholder substitution; WHEN the template path does not exist, THE SYSTEM SHALL exit `1` with a clear error.
- [x] **AC-3:** WHEN `--template` is omitted and `.spechatch/templates/blueprint.md` exists, THE SYSTEM SHALL automatically use that project template override.
- [x] **AC-4:** WHEN the target output file already exists and `--force` is not passed, THE SYSTEM SHALL exit `1` without overwriting; WHEN `--force` is passed, THE SYSTEM SHALL overwrite it.
- [x] **AC-5:** WHEN `--output docs/arch/platform.md` is provided, THE SYSTEM SHALL create missing parent directories and write the rendered blueprint to that exact path.
- [x] **AC-6:** WHEN `spechatch create blueprint --name "Demo"` is run in a directory without `spechatch.project.yml`, THE SYSTEM SHALL still succeed cleanly using the directory name as `{{project}}`.

## 4. Edge Cases, Empty States & Error Handling

- **Empty or whitespace-only `--name`:** Exit `1` with `Error: Blueprint --name must not be empty.`
- **Template path is a directory or missing:** Exit `1` with `Error: Blueprint template not found: <path>`.
- **Relative `--template` / `--output` paths:** Resolve relative to `cwd`; absolute paths used directly.

## 5. Clarifications / Open Questions

- None. Matches the confirmed CLI shape and template resolution design.
