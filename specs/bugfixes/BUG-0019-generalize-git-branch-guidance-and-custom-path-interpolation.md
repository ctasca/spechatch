---
id: BUG-0019
kind: bugfix
title: Generalize Git Branch Guidance and Custom Path Interpolation in Bundled Skills
status: done
version: 0.131.1
created: 2026-12-25 11:24
updated: '2026-12-25 11:28'
tests:
  required: true
  paths:
    - tests/test_agent_catalog.py
---

# BUG-0019 — Generalize Git Branch Guidance and Custom Path Interpolation in Bundled Skills

## 1. Bug Summary & Reproduction Steps

1. Configure a `ProjectConfig` for a repository using non-GitFlow branches (e.g. `master` or trunk-based development) and custom paths (`paths.roadmap_file: docs/ROADMAP.md`, `paths.constitution_file: docs/CONSTITUTION.md`).
2. Render all bundled skills via `render_skill(name, cfg, locale=loc)` across all 5 locales.
3. Observe two generalization defects:
   - `spechatch-context` hardcodes `(not main or develop)`, assuming GitFlow and `main`.
   - Seven localized skills (`spechatch-decisions`, `spechatch-search`, `spechatch-release`, `spechatch-triage`, `spechatch-hatch`, `spechatch-blueprint`, `spechatch-domain-driven-design`) hardcode literal `specs/ROADMAP.md` and/or `specs/constitution.md` instead of interpolating `{{roadmap_file}}` and `{{constitution_file}}`.

## 2. Root Cause

- `_render_skill_context()` in `src/spechatch/agents.py` was written before `spechatch-checkpoint` generalized Git branch guidance.
- The 7 localized skill templates in `src/spechatch/locales/{en-US,es-ES,it-IT,fr-FR,de-DE}.json` were authored before `render_skill()` passed `roadmap_file` and `constitution_file` interpolation variables to `t(...)`.

## 3. Proposed Fix

1. Update `_render_skill_context()` in `src/spechatch/agents.py` to check `git status` and `git branch` against the repository's own branching convention (avoiding direct edits on protected/default branches unless allowed by repository rules), removing hardcoded `main` and `develop`.
2. Replace literal `specs/ROADMAP.md` with `{{roadmap_file}}` and literal `specs/constitution.md` with `{{constitution_file}}` across all 5 locale files (`en-US`, `es-ES`, `it-IT`, `fr-FR`, `de-DE`) for all `skill.*.body` entries.
3. Re-sync `.agents/skills/spechatch-context/SKILL.md` (and any updated managed skills) via `uv run spechatch agents sync`.
4. Add a regression test in `tests/test_agent_catalog.py` verifying that across all 28 bundled skills and all 5 locales:
   - No skill hardcodes `` `main` `` or `` `develop` ``.
   - When `paths.roadmap_file` and `paths.constitution_file` are customized, no skill emits hardcoded `specs/ROADMAP.md` or `specs/constitution.md`.

## 4. Regression Test & Acceptance Criteria

- [x] **AC-1:** **GIVEN** `render_skill("spechatch-context", cfg)` for any project, **WHEN** rendered, **THEN** step 4 instructs checking `git status` and `git branch` against the repository's branching convention without hardcoding `` `main` `` or `` `develop` ``.
- [x] **AC-2:** **GIVEN** a `ProjectConfig` with custom `paths.roadmap_file` (`docs/ROADMAP.md`) and `paths.constitution_file` (`docs/CONSTITUTION.md`), **WHEN** rendering every skill in `AVAILABLE_SKILLS` across all 5 `SUPPORTED_LOCALES`, **THEN** zero skills contain hardcoded `specs/ROADMAP.md` or `specs/constitution.md` and skills referencing them interpolate the configured paths instead.
- [x] **AC-3:** **GIVEN** the `spechatch` repository itself, **WHEN** running `uv run spechatch agents sync`, `make lint`, `make typecheck`, and `spechatch_test_run`, **THEN** `.agents/skills/` is in sync and all tests and checks pass.
