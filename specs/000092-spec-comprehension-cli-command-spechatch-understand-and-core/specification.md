---
id: "000092"
kind: spec
title: Spec comprehension CLI command (spechatch understand) and core spechatch-understand skill
status: done
version: 0.84.0
created: 2026-12-15 11:16
updated: 2026-12-15 11:37
completed: 2026-12-15
tests:
  required: true
  paths:
    - tests/test_understand.py
    - tests/test_agents_sync.py
files:
  - src/spechatch/understand.py
  - src/spechatch/agents.py
  - src/spechatch/config.py
  - src/spechatch/cli.py
  - src/spechatch/completion.py
  - src/spechatch/manpage.py
contracts:
  - understand_spec
  - render_understanding_report
  - UnderstandingReport
---

# 000092 — Spec comprehension CLI command (`spechatch understand`) and core `spechatch-understand` skill

## 1. Intent & Problem

While `spechatch inspect` audits pre-implementation spec quality and readiness, teams and AI agents currently lack a deterministic, zero-LLM way to answer **"What was actually implemented for `<ID>`?"** — whether `<ID>` is a feature spec (`000090`), an entire Epic (`E-0006`), a bugfix (`BUG-0015`), or a hotfix (`HF-0012`).

This specification introduces:
1. A CLI-only `spechatch understand <ID>` command (keeping the MCP server at 19 tools with zero HOL Guard policy impact) that gathers grounded evidence from spec artifacts, epic child specs, Git commits/diff stats, code surface extractors (`hatch.py`), and linked tests, and renders either a **technical** or **non-technical** explanation in `text`, `markdown`, or `json` format.
2. A bundled **core** agent skill `spechatch-understand` (registered in `SKILL_CATALOG` with `tier="core"` and included in `AgentsConfig.skills` defaults across all 5 supported locales) so `spechatch agents sync` automatically installs it and enables AI coding agents to ground their explanations in `spechatch understand <ID> --format json`.

## 2. Scope & Non-Goals

### In Scope
- **Evidence gathering (`src/spechatch/understand.py`):**
  - Resolve any valid spec ID across all configured kinds (`spec`, `epic`, `bugfix`, `hotfix`, `brainstorm`, `nice-to-have`, `code-review`).
  - Extract frontmatter metadata, primary summary/intent prose, `plan.md` architecture highlights, `tasks.md` progress, and `AC-*` items (including `THEN` plain-language outcomes).
  - **Epic roll-up:** Automatically aggregate child specs where `child.epic_id == <ID>`.
  - **Git commit forensics:** Read-only `git log --numstat` matching `<ID>` (with `--no-git` flag and graceful degradation outside Git).
  - **Code surface extraction:** Reuse `hatch.py` language extractors on frontmatter `files:` + Git-touched source files to list endpoints, CLI commands, models/classes, and public symbols.
  - **Test coverage summary:** Collect linked test files (`tests.paths` + Git-touched test files) and count test functions deterministically.
- **Audience modes & formats:**
  - `--audience technical` (default) and `--audience non-technical`.
  - `--format text` (default), `--format markdown`, and `--format json`.
- **Core agent skill (`spechatch-understand`):**
  - Registered in `SKILL_CATALOG` with `tier="core"` and included in `AgentsConfig.skills` defaults.
  - Localized `SKILL.md` for `en-US`, `it-IT`, `es-ES`, `fr-FR`, and `de-DE`.
  - Dogfooded in this repository's `spechatch.project.yml` via `spechatch agents sync`.
- **Documentation:** Update `src/spechatch/manpage.py`, `docs/cli-reference.md`, and `README.md`.

### Non-Goals
- Adding a new MCP tool (the MCP server remains at 19 tools so HOL Guard profiles remain unaffected).
- Calling external LLM APIs from the SpecHatch CLI (remains 100% deterministic and offline-capable).

## 3. Acceptance Criteria

- [x] **AC-1:** **GIVEN** a completed or in-progress spec, bugfix, or hotfix ID (e.g. `BUG-0015` or `000090`), **WHEN** the user runs `spechatch understand <ID>` (default `--audience technical`), **THEN** the command exits `0` and outputs the spec's status, version, summary, AC progress, touched/owned files, extracted code surfaces (endpoints/commands/models/symbols), linked tests, and matching Git commits.
- [x] **AC-2:** **GIVEN** a spec ID with BDD Acceptance Criteria, **WHEN** the user runs `spechatch understand <ID> --audience non-technical`, **THEN** the command exits `0` and outputs a plain-English stakeholder brief focused on goals, user-facing outcomes (`THEN` clauses), and verification summary without raw file paths, diff stats, or code symbol dumps.
- [x] **AC-3:** **GIVEN** an Epic ID with linked child specs (`epic_id: <EPIC_ID>`), **WHEN** the user runs `spechatch understand <EPIC_ID>`, **THEN** the report rolls up all child specs, aggregating child summaries, AC counts, files, commits, and tests across the epic.
- [x] **AC-4:** **GIVEN** a valid spec ID, **WHEN** the user runs `spechatch understand <ID> --format json` or `--format markdown`, **THEN** `--format json` emits valid JSON conforming to `UnderstandingReport` and `--format markdown` emits clean Markdown headings and bullet lists.
- [x] **AC-5:** **GIVEN** a non-existent spec ID or a workspace without Git history, **WHEN** `spechatch understand` runs, **THEN** an unknown ID exits `1` with a clear error message, while a valid ID in a non-Git directory (or with `--no-git`) exits `0` cleanly with `commits: []`.
- [x] **AC-6:** **GIVEN** a freshly initialized project or a project running `spechatch agents sync` with default core skills, **WHEN** `spechatch agents sync` executes, **THEN** `spechatch-understand` is synced as a core skill (`tier="core"`) into `.agents/skills/spechatch-understand/SKILL.md` (and configured agent targets) across all supported locales (`en-US`, `it-IT`, `es-ES`, `fr-FR`, `de-DE`).
- [x] **AC-7:** **GIVEN** the SpecHatch MCP server, **WHEN** tool definitions are inspected after this change, **THEN** the MCP server remains at 19 tools (no new MCP tool added).

## 4. Edge Cases, Empty States & Error Handling

- **Unknown spec ID:** `understand_spec()` raises `UnderstandError` and the CLI prints a concise error to stderr and exits `1`.
- **Non-Git directory or no matching commits:** Git log errors or empty results degrade cleanly to `commits=[]`, `files_changed=0`, `insertions=0`, `deletions=0`.
- **Deleted or moved files in Git history:** Code surface extraction skips files that no longer exist on disk without failing.
- **Draft specs with no implementation yet:** Renders cleanly with empty code surfaces/commits and an explicit note that no implementation commits were found yet.
- **Non-BDD acceptance criteria:** When an AC does not contain a `THEN` clause, falls back to the full cleaned AC text in non-technical mode.

## 5. Clarifications / Open Questions

- None — all requirements (CLI-only, zero MCP impact, core skill synced via `agents sync` across all locales, technical & non-technical audiences) are resolved.
