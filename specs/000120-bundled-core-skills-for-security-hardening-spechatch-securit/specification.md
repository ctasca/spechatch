---
id: '000120'
kind: spec
title: Bundled Core Skills for Security Hardening (spechatch-security), Bug/Incident
  Triage (spechatch-triage), and Repo Onboarding (spechatch-onboard)
status: done
version: '0.109.0'
depends_on:
- '000119'
created: 2026-12-22 10:06
updated: 2026-12-22 10:06
tests:
  required: true
  paths:
  - tests/test_agents_sync.py
  - tests/test_agent_catalog.py
  - tests/test_i18n.py
  - tests/test_readme_docs.py
---

# 000120 — Bundled Core Skills for Security Hardening (`spechatch-security`), Bug/Incident Triage (`spechatch-triage`), and Repo Onboarding (`spechatch-onboard`)

## 1. Intent & Problem

Following `000119` (`spechatch-release` and `spechatch-review`), three remaining first-class SpecHatch CLI/MCP workflows still require users to remember multi-command recipes by hand:
1. **Security & Sandbox Hardening (`spechatch-security`):** Combining Layer 1 static prompt-injection & secret checks (`spechatch security audit`), Layer 2 SARIF scanners (`spechatch security scan`), cross-IDE Sandbox Policy compilation (`spechatch sandbox compile --dry-run`), and token hygiene (`spechatch doctor --tokens`).
2. **Bugfix / Hotfix Triage & Regression Workflow (`spechatch-triage`):** Searching prior specs/decisions (`spechatch search`), resolving linked external tracker tickets (`spechatch link list`), choosing `bugfix` vs `hotfix` (`spechatch_new_spec`), enforcing a real failing regression test first (verified with `spechatch verify --staged --lint-tests`), and attributing JUnit health (`spechatch test run`).
3. **5-Minute Teammate & Brownfield Onboarding (`spechatch-onboard`):** Combining `spechatch setup summarize`, `spechatch status --board`, `spechatch doctor`, `spechatch decisions list`, and `spechatch hatch --dry-run` so any new teammate cloning a repository gets an immediate, accurate, zero-LLM tour of project governance and codebase structure.

Adding all three as **bundled Core Skills** (`tier="core"`, lazy-loaded across all 5 locales, zero MCP tool budget impact) completes SpecHatch's 14-skill core suite while keeping existing `tier="methodology"` checklists (`spechatch-security-review`, `spechatch-bug-triage`, etc.) intact for backward compatibility.

## 2. Scope & Non-Goals

### In Scope
- **Catalog & Default Core Registration:**
  - Register `spechatch-security`, `spechatch-triage`, and `spechatch-onboard` as `tier="core"` `CatalogEntry` items in `SKILL_CATALOG` (`src/spechatch/agents.py`).
  - Include all 3 in `AgentsConfig.skills` default factory (`src/spechatch/config.py`, bringing default core skills from `11` → `14`) and in `_render_skill()` localized core-skill dispatch (`src/spechatch/agents.py`).
  - Preserve existing `tier="methodology"` skills (`spechatch-security-review`, `spechatch-bug-triage`, `spechatch-code-review`, etc.) untouched.
- **5-Locale Localized Skill Bodies (`src/spechatch/locales/*.json`):**
  - Add `skill.spechatch-security.body`, `skill.spechatch-triage.body`, and `skill.spechatch-onboard.body` across all 5 locales (`en-US`, `it-IT`, `es-ES`, `fr-FR`, `de-DE`) with identical `{{project}}` placeholder parity.
- **Repository Sync & Docs:**
  - Add all 3 skills to `spechatch.project.yml` (`agents.skills`), allowlist `!.agents/skills/spechatch-security/`, `!.agents/skills/spechatch-triage/`, and `!.agents/skills/spechatch-onboard/` in `.gitignore`, and run `uv run spechatch agents sync`.
  - Update `docs/ai-agents-and-mcp.md` (`43 bundled packs`: `24` skills + `19` rule packs), `docs/getting-started.md`, `docs/methodology-and-philosophy.md`, and `docs/agent-security-and-prompt-injection.md`.
- **Automated Tests:**
  - Update `tests/test_agent_catalog.py` (`24` skills, `19` rule packs, `43` total), `tests/test_agents_sync.py` (`14` default skills + dedicated 5-locale test for all 3 new skills), `tests/test_i18n.py` (automatic parity), and `tests/test_readme_docs.py` (`43 bundled packs`).

### Out of Scope
- Adding new MCP tools or modifying MCP tool schemas (must remain `11` full / `5` core).
- Removing or renaming existing `tier="methodology"` skills.
- Automatically syncing `../spechatch-site` (remind user per workspace rule).

## 3. Acceptance Criteria (BDD)

- [x] **AC-1:** **GIVEN** `AgentsConfig()` and `SKILL_CATALOG` in `src/spechatch/agents.py`, **WHEN** inspecting default skills and catalog entries, **THEN** `spechatch-security`, `spechatch-triage`, and `spechatch-onboard` are all registered with `tier="core"` and included in `AgentsConfig().skills` by default (14 core skills, 24 total skills, 43 total bundled packs), while `spechatch-security-review` and `spechatch-bug-triage` remain `tier="methodology"`.
- [x] **AC-2:** **GIVEN** all 5 bundled locale catalogs (`en-US`, `it-IT`, `es-ES`, `fr-FR`, `de-DE`), **WHEN** rendering `spechatch-security`, `spechatch-triage`, and `spechatch-onboard` via `render_skill()` / `sync_skills()`, **THEN** every skill renders valid frontmatter (`name`, `description`), `<!-- managed-by: spechatch -->`, and localized workflow steps referencing their respective SpecHatch CLI/MCP commands.
- [x] **AC-3:** **GIVEN** the `spechatch` repository, **WHEN** running `uv run spechatch agents sync`, **THEN** `.agents/skills/spechatch-security/SKILL.md`, `.agents/skills/spechatch-triage/SKILL.md`, and `.agents/skills/spechatch-onboard/SKILL.md` are created, allowlisted in `.gitignore`, and reported as `synced` by `spechatch doctor`.
- [x] **AC-4:** **GIVEN** updated docs and tests, **WHEN** running `make format && make typecheck && uv run spechatch verify` and `spechatch_test_run`, **THEN** all linters, mypy checks, strict spec verifications, i18n parity checks, catalog/sync tests, and MCP tool budget checks (`11` full / `5` core) pass with zero errors.

## 4. Edge Cases, Empty States & Error Handling

- **Local-only repos without Incubator or external scanners:** `spechatch-security`, `spechatch-triage`, and `spechatch-onboard` must degrade gracefully when `security.scanners` is empty or Incubator is unconfigured (skipping remote calls rather than failing).
- **Read-only onboarding by default:** `spechatch-onboard` must run read-only discovery (`spechatch hatch --dry-run --json`, `spechatch setup summarize`, `spechatch status --board`, `spechatch doctor`) without mutating files unless the user explicitly asks to scaffold specs.
- **No secret leakage:** `spechatch-security` must rely on masked outputs (`spechatch doctor --tokens`, `spechatch security audit`) and never print raw API keys or `.env` values.

## 5. Clarifications / Open Questions

- None. All 3 skills are scoped as `tier="core"` across all 5 locales with zero MCP surface changes.
