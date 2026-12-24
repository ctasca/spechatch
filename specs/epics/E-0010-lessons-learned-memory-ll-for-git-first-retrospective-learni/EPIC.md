---
id: E-0010
kind: epic
title: Lessons Learned Memory (LL-*) for Git-First Retrospective Learning
status: done
created: 2026-12-24 08:43
updated: '2026-12-24 09:47'
tests:
  required: true
  files:
    - tests/test_lessons.py
    - tests/test_lessons_junit_matching.py
    - tests/test_incubator_lessons.py
    - tests/test_concurrent_mcp_incubator_simulation.py
promoted_from: BS-0006
---

# E-0010 — Lessons Learned Memory (`LL-*`) for Git-First Retrospective Learning

## 1. Goal

Introduce a Git-first, deterministic, file-scoped **Lessons Learned (`LL-*`)** memory layer in SpecHatch so human developers and AI coding agents capture retrospective gotchas, root causes, and error signatures when things break — surfacing them automatically at the right moment (`spechatch_context`, `spechatch search`, `spechatch verify`, `spechatch test run`, Live Spec Board) and promoting recurring patterns into durable `.agents/rules/` or `DEC-*` decisions.

## 2. Scope & Non-Goals

### In Scope
- **Child Spec `000132` (Phase 1 — Local Core, 5-Locale Skills/Templates, ROADMAP & Local Board):**
  - `specs/lessons/LL-*.md` Pydantic data model, counter allocation, and CLI (`spechatch lessons add|list|show|retire|promote`).
  - Surfacing in `spechatch_context(touched_files=...)`, `spechatch search`, `spechatch verify --staged`/`--diff` (reminders + dead-scope anti-rot checks), `specs/ROADMAP.md` compact summary, and Live Spec Board **Lessons** tab (`--local` & shared UI assets).
  - Bundled `spechatch-lessons` skill + updates to `spechatch-context`, `spechatch-triage`, `spechatch-review`, `spechatch-driven-development`, and localized `LL-*` template across all 5 locales (`en-US`, `it-IT`, `es-ES`, `fr-FR`, `de-DE`), plus `constitution.md`, `AGENTS.md`, and `spechatch.project.yml` (`lessons_dir`).
- **Child Spec `000133` (Phase 2 — Automatic `error_signature` JUnit Matching):**
  - Deterministic matching of JUnit XML `<failure>`/`<error>` tracebacks in `spechatch test run` / `spechatch_test_run` against active `LL-*` `error_signature` substring/regex patterns, printing matched lessons under failing tests.
- **Child Spec `000134` (Phase 3 — Incubator Sync, Live Board SSE & Multi-Dev Concurrency):**
  - Incubator `lessons` SQLModel table + Alembic migration (project-scoped with optional org-wide flag/scope column for forward compatibility), RBAC REST API, post-commit `lesson.*` SSE events on the Live Spec Board, and multi-developer concurrency tests in `tests/test_concurrent_mcp_incubator_simulation.py` across SQLite, PostgreSQL, MySQL, and MariaDB.

### Out of Scope
- Adding a 12th MCP tool (must preserve **11 tools `full` / 5 tools `core`** and `<= 18,500` / `<= 8,500` char budgets).
- LLM-based auto-extraction or auto-dumping of trivial typos into `specs/lessons/`.
- Automatic unconfirmed writes to `.agents/rules/` during `spechatch lessons promote --to rule` (requires explicit confirmation or `--yes`).

## 3. Shared Architecture & Contracts

- **Directory & ID Convention:** `specs/lessons/LL-0001-<slug>.md` (configurable via `paths.lessons_dir`, default `specs/lessons`; `LL-0001` zero-padded 4-digit counter mirroring `DEC-0001`).
- **Frontmatter Schema (`LessonRecord`):**
  - `id: str` (`LL-0001`)
  - `title: str`
  - `status: Literal["active", "promoted", "retired"]` (default `"active"`)
  - `severity: Literal["low", "medium", "high", "critical"]` (default `"medium"`)
  - `source_spec: str | None` (e.g., `HF-0027`, `BUG-0014`, `000127`)
  - `scope: list[str]` (POSIX repo-relative glob patterns, e.g. `src/spechatch/incubator/**`)
  - `tags: list[str]`
  - `error_signature: str | None` (optional plain substring or `re:<pattern>` matched in `000133`)
  - `promoted_to: str | None` (rule path or `DEC-*` ID when `status == "promoted"`)
  - `version: str | None`, `created: str`, `updated: str`, `authors: list[str]`
- **Body Sections:** `## 1. What Happened`, `## 2. Root Cause`, `## 3. Prevention`, `## 4. Verification`.
- **Zero-LLM & Offline-First:** All discovery, BM25 indexing, `scope:` matching, and `error_signature` matching run deterministically offline with zero optional extras.

## 4. Integration Acceptance Criteria

- [x] **AC-1:** **GIVEN** Child Specs `000132`, `000133`, and `000134` are implemented, **WHEN** a developer records a scoped `LL-*` lesson with an `error_signature`, **THEN** `spechatch_context(touched_files=...)`, `spechatch search`, `spechatch verify --diff`, `spechatch test run`, `specs/ROADMAP.md`, and the Live Spec Board **Lessons** tab all surface it deterministically without exceeding the 11-tool MCP budget.
- [x] **AC-2:** **GIVEN** a recurring `LL-*` lesson, **WHEN** promoted via `spechatch lessons promote <id> --to rule|decision`, **THEN** it requires explicit confirmation (or `--yes`), transitions the lesson to `promoted` with `promoted_to`, and creates the corresponding rule/decision artifact cleanly.
- [x] **AC-3:** **GIVEN** 5 concurrent developers creating, updating, and promoting `LL-*` lessons against Incubator across SQLite, PostgreSQL, MySQL, and MariaDB, **WHEN** `tests/test_concurrent_mcp_incubator_simulation.py` executes, **THEN** all operations succeed with zero duplicate IDs, zero lost updates, and consistent post-commit SSE updates on the Live Spec Board.

## Origin

> Promoted from `BS-0006` ([specs/brainstorms/BS-0006-lessons-learned-memory-ll-for-git-first-retrospective-learni.md](specs/brainstorms/BS-0006-lessons-learned-memory-ll-for-git-first-retrospective-learni.md)) on 2026-12-24 08:43.
