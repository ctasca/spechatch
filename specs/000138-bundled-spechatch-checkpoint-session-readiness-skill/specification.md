---
id: 000138
kind: spec
title: Bundled spechatch-checkpoint Session Readiness Skill
status: done
version: 0.126.0
created: 2026-12-25 08:57
updated: '2026-12-25 09:16'
tests:
  required: true
  paths:
    - tests/test_agent_catalog.py
---

# 000138 — Bundled spechatch-checkpoint Session Readiness Skill

## 1. Intent & Problem

At the start of an AI-assisted Spec-Driven Development (SDD) session, developers repeatedly combine three separate orientation requests into one prompt: gathering SDD context (`/spechatch-context`), aligning on the end-to-end workflow (`/spechatch-driven-development`), and verifying that both the native `spechatch` MCP server and the Incubator server are up and reachable (`spechatch_doctor` / `spechatch doctor`).

Shipping a dedicated, bundled core skill `spechatch-checkpoint` turns that recurring session-start ritual into a single deterministic, localized slash command across all supported IDE targets and all 5 locales (`en-US`, `es-ES`, `it-IT`, `fr-FR`, `de-DE`).

## 2. Scope & Non-Goals

### In Scope
- Add `spechatch-checkpoint` as a `core`-tier skill in `SKILL_CATALOG` (`src/spechatch/agents.py`) and include it in `AgentsConfig.skills` defaults (`src/spechatch/config.py`).
- Author localized `skill.spechatch-checkpoint.body` templates across all 5 supported locales (`en-US`, `es-ES`, `it-IT`, `fr-FR`, `de-DE`) covering:
  1. Automated SDD context orientation (`spechatch_context` with `spechatch status` / `spechatch board --local` fallback, constitution, active specs, `DEC-*`, `LL-*`, and repository rules).
  2. SDD workflow alignment (`spechatch-driven-development` phases, human approval checkpoints, and canonical commands).
  3. MCP server and Incubator reachability verification (`spechatch_doctor` with `spechatch doctor` / `spechatch ping` fallback and actionable recovery hints when either service is down).
  4. Git working-tree and branch readiness check (`git status`, `git branch`).
  5. Concise session-readiness summary output.
- Pass configured project paths (`constitution_file`, `specs_dir`, `decisions_dir`, `roadmap_file`) when rendering localized skills in `render_skill()`.
- Dogfood `spechatch-checkpoint` in `spechatch.project.yml` and sync `.agents/skills/spechatch-checkpoint/SKILL.md`.
- Update `docs/ai-agents-and-mcp.md` catalog counts and core skill list.
- Add automated test coverage in `tests/test_agent_catalog.py`.

### Out of Scope
- Adding new MCP tools or modifying the 11-tool (`full`) / 5-tool (`core`) MCP surface budget.
- Adding new CLI subcommands or modifying Incubator HTTP endpoints.
- Auto-starting the Incubator daemon from the skill (the skill diagnoses and reports actionable commands).

## 3. Acceptance Criteria

- [x] **AC-1:** **GIVEN** the bundled agent catalog in `src/spechatch/agents.py` and default `AgentsConfig` in `src/spechatch/config.py`, **WHEN** inspecting `SKILL_CATALOG`, `AVAILABLE_SKILLS`, and `AgentsConfig().skills`, **THEN** `spechatch-checkpoint` is registered with `kind="skill"` and `tier="core"` and is enabled by default for new projects.
- [x] **AC-2:** **GIVEN** any of the 5 supported locales (`en-US`, `es-ES`, `it-IT`, `fr-FR`, `de-DE`) and a valid `ProjectConfig`, **WHEN** calling `render_skill("spechatch-checkpoint", cfg, locale=loc)`, **THEN** the rendered markdown contains valid YAML frontmatter (`name: spechatch-checkpoint` and non-empty `description`), `<!-- managed-by: spechatch -->`, the project name, and instructions covering `spechatch_context`, `spechatch-driven-development`, `spechatch_doctor`, Incubator/MCP health verification, and `git status` / `git branch` checks with zero raw translation keys.
- [x] **AC-3:** **GIVEN** a workspace initialized with `spechatch init`, **WHEN** running `spechatch agents sync`, **THEN** `.agents/skills/spechatch-checkpoint/SKILL.md` is created cleanly with the managed marker and passes `spechatch agents sync --dry-run` with zero drift.
- [x] **AC-4:** **GIVEN** the `spechatch` repository itself, **WHEN** running `spechatch doctor` and `make test`, **THEN** `spechatch-checkpoint` is enabled in `spechatch.project.yml`, synced in `.agents/skills/spechatch-checkpoint/SKILL.md`, documented in `docs/ai-agents-and-mcp.md`, and all agent catalog, lint, and type checks pass.

## 4. Edge Cases, Empty States & Error Handling

- **Offline / MCP unavailable:** The rendered skill explicitly instructs falling back to `spechatch status` / `spechatch board --local` and `spechatch doctor` when the MCP server is unreachable, and clearly reporting MCP or Incubator downtime instead of failing silently.
- **Custom project paths:** Repositories overriding `paths.constitution_file`, `paths.specs_dir`, `paths.decisions_dir`, `paths.lessons_dir`, or `paths.roadmap_file` in `spechatch.project.yml` receive their configured paths interpolated into the rendered `SKILL.md`.
- **YAML frontmatter safety:** Skill description is serialized via `json.dumps(..., ensure_ascii=False)` so colons or punctuation never break `yaml.safe_load()` parsing (consistent with `HF-0014`).

## 5. Clarifications / Open Questions

- None. All requirements are settled and verified against existing core skill conventions.
