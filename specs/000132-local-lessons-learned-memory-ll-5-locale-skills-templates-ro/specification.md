---
id: '000132'
kind: spec
title: Local Lessons Learned Memory (LL-*), 5-Locale Skills/Templates, ROADMAP and
  Local Board
status: done
epic_id: E-0010
version: 0.121.0
created: 2026-12-24 08:43
updated: '2026-12-24 09:08'
tests:
  required: true
  files:
    - tests/test_lessons.py
    - tests/test_agent_catalog.py
    - tests/test_mcp_server.py
    - tests/test_readme_docs.py
---

# 000132 — Local Lessons Learned Memory (`LL-*`), 5-Locale Skills/Templates, ROADMAP and Local Board

## 1. Intent & Problem

When developers or AI agents debug subtle gotchas or regressions (such as MySQL index length limits, `REPEATABLE READ` stale reads, or SSE publish-before-commit races), the resulting operational knowledge either disappears after the session or bloats always-on `.agents/rules/`.

Child Spec `000132` delivers Phase 1 of Epic `E-0010`: a lean, offline-first, Git-tracked **`specs/lessons/LL-*.md`** registry with CLI lifecycle management, deterministic surfacing in `spechatch_context`, `spechatch search`, `spechatch verify`, `specs/ROADMAP.md`, and the Live Spec Board **Lessons** tab — plus full 5-locale bundled skills and generated Markdown template integration, without adding a 12th MCP tool.

## 2. Scope & Non-Goals

### In Scope
- **Config & Data Model (`src/spechatch/config.py`, `src/spechatch/lessons.py`):**
  - Optional `paths.lessons_dir` in `spechatch.project.yml` (default `specs/lessons`, helper `config.resolved_lessons_dir()`).
  - Strict Pydantic `LessonRecord` / `LessonEntry` models supporting `id`, `title`, `status` (`active|promoted|retired`), `severity` (`low|medium|high|critical`), `source_spec`, `scope`, `tags`, optional `error_signature`, `promoted_to`, `version`, `created`, `updated`, `authors`.
  - Deterministic sequential ID allocator (`LL-0001`, `LL-0002`, ...) and parser/collector with POSIX glob matching (`scope:`).
- **CLI Lifecycle (`src/spechatch/cli.py`):**
  - `spechatch lessons add` (supports `--title`, `--severity`, `--source-spec`, `--scope`, `--tag`, `--error-signature`, `--what-happened`, `--root-cause`, `--prevention`, `--verification`, `--author`, `--json`).
  - `spechatch lessons list` (`--status`, `--severity`, `--tag`, `--path`, `--json`).
  - `spechatch lessons show <id>` (`--json`).
  - `spechatch lessons retire <id>` (`--reason`, `--json`).
  - `spechatch lessons promote <id> --to rule|decision` (requires explicit interactive confirmation or `--yes` flag before writing `.agents/rules/<slug>.md` or `specs/decisions/DEC-*.md`, updates `status: promoted` and `promoted_to`).
- **Surfacing & Verification (`mcp_server.py`, `search.py`, `verify.py`, `roadmap.py`):**
  - `spechatch_context`: include bounded top-N `active_lessons` (default max 5, ranked by `touched_files` scope match + severity) with **zero new MCP tools** (11 `full` / 5 `core` preserved within schema char budgets).
  - `spechatch search` & `spechatch_context(query=...)`: index `specs/lessons/LL-*.md` documents (`kind="lesson"` filter supported) in BM25 search.
  - `spechatch verify --staged`/`--diff`: surface active scoped `LL-*` reminders for touched files (info/advisory) and detect dead/empty `scope:` globs on active `LL-*` files (`dead_lesson_scope` warning, mirroring `dead_decision_scope`).
  - `specs/ROADMAP.md`: add a compact **Lessons Learned (`LL-*`)** summary table for active lessons (mirroring the `DEC-*` section).
- **Local Live Spec Board (`src/spechatch/board_local.py`, `src/spechatch/incubator/static/board.js`, `board.css`, `routes_board.py`):**
  - Include `lessons: [...]` in `build_local_board_data()` (and stat-fingerprint `lessons_dir` in `compute_local_board_fingerprint()`).
  - Add a **Lessons** navigation tab alongside `Board | Graph | Decisions` in the shared board UI rendering active/promoted/retired `LL-*` cards with severity badges, `scope:` globs, `source_spec`, `tags`, and client-side search/status filter (gracefully showing empty state when `lessons` is absent/empty on older servers).
- **5-Locale Skills, Rules & Templates (`templates.py`, `agents_market.py`, `constitution.py`, `agent_compiler.py`):**
  - Localized `LL-*` Markdown template (`render_lesson_document`) across all 5 locales (`en-US`, `it-IT`, `es-ES`, `fr-FR`, `de-DE`).
  - New bundled `spechatch-lessons` skill across all 5 locales + updates to `spechatch-context`, `spechatch-triage`, `spechatch-review`, and `spechatch-driven-development` across all 5 locales (and synced into this repo's `.agents/skills/`).
  - Add `Lessons Directory` (`specs/lessons`) to `specs/constitution.md` generator (`constitution.py`) and consolidated agent instructions (`agent_compiler.py`).

### Out of Scope
- Automatic `error_signature` JUnit XML matching in `spechatch test run` (Child Spec `000133`).
- Incubator database table, REST API, SSE `lesson.*` events, and multi-dev concurrency simulation (Child Spec `000134`).
- Adding any new MCP tool beyond the existing 11 (`full`) / 5 (`core`).

## 3. Acceptance Criteria

- [x] **AC-1:** **GIVEN** a project with `spechatch.project.yml`, **WHEN** `spechatch lessons add`, `list`, `show`, and `retire` are executed, **THEN** `specs/lessons/LL-0001-<slug>.md` is created with valid Pydantic frontmatter and localized sections, listed/filtered accurately, and retired cleanly without corrupting other files.
- [x] **AC-2:** **GIVEN** an active `LL-*` lesson, **WHEN** `spechatch lessons promote <id> --to rule` or `--to decision` is invoked without `--yes` in non-interactive mode, **THEN** it refuses to write without confirmation; **WHEN** confirmed (or `--yes` is passed), **THEN** it creates the target `.agents/rules/` file (or `DEC-*` decision) and transitions the lesson to `status: promoted` with `promoted_to` set.
- [x] **AC-3:** **GIVEN** active scoped `LL-*` lessons on disk, **WHEN** `spechatch_context(touched_files=...)`, `spechatch search`, `spechatch verify --diff`, and `spechatch roadmap sync` are executed, **THEN** matching lessons are surfaced (bounded top-N in `spechatch_context`), dead `scope:` globs are flagged by `verify`, `specs/ROADMAP.md` includes the compact active Lessons section, and the MCP tool count/schema budgets remain strictly within limits (`11` full / `5` core).
- [x] **AC-4:** **GIVEN** local `LL-*` files in `specs/lessons/`, **WHEN** `build_local_board_data()` and the shared Live Spec Board UI render, **THEN** the **Lessons** tab displays the lessons with severity, status, `scope`, `source_spec`, and `tags` while gracefully handling empty/missing `lessons` payloads.
- [x] **AC-5:** **GIVEN** all 5 locales (`en-US`, `it-IT`, `es-ES`, `fr-FR`, `de-DE`), **WHEN** `render_lesson_document`, bundled skill packs (`spechatch-lessons` + updated workflow skills), `constitution.py`, and `agent_compiler.py` are rendered, **THEN** all 5 locales are complete and consistent, and `make lint`, `make typecheck`, `spechatch_security(mode="audit")`, and `spechatch_test_run(remote=True)` pass with zero issues.

## 4. Edge Cases, Empty States & Error Handling

- **Missing `specs/lessons/` directory:** All read commands (`lessons list`, `spechatch_context`, `search`, `verify`, `roadmap sync`, `board --local`) treat a missing `specs/lessons/` directory as an empty collection without erroring or creating the directory unexpectedly.
- **Malformed frontmatter in an `LL-*.md` file:** Surface a structured `parse_errors` / `LessonError` entry rather than crashing discovery.
- **Invalid regex in `error_signature`:** Validate `re:<pattern>` syntax on `lessons add` and frontmatter validation so malformed regexes fail early with a clear message.
- **Non-interactive `promote` without `--yes`:** Fail with exit code `1` and an actionable hint (`Pass --yes to confirm writing ...`) instead of hanging on `input()`.
- **Dead `scope:` globs:** Emit a warning (`dead_lesson_scope`) only for `active` lessons (skip `retired` and `promoted` lessons so historical records don't create false positives).

## 5. Clarifications / Open Questions

- None. All design choices were resolved in `BS-0006` (`E-0010`).
