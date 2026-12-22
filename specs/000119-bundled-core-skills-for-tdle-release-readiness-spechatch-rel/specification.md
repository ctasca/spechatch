---
id: '000119'
kind: spec
title: Bundled Core Skills for TDLE Release Readiness (spechatch-release) and Spec-Grounded
  PR Review (spechatch-review)
status: done
version: '0.108.0'
depends_on:
- '000114'
- '000110'
created: 2026-12-22 09:52
updated: '2026-12-22 09:53'
tests:
  required: true
  paths:
  - tests/test_agents_sync.py
  - tests/test_i18n.py
  - tests/test_agent_catalog.py
  - tests/test_readme_docs.py
---

# 000119 — Bundled Core Skills for TDLE Release Readiness (`spechatch-release`) and Spec-Grounded PR Review (`spechatch-review`)

## 1. Intent & Problem

SpecHatch already ships 9 bundled core skills (`driven-development`, `context`, `sync-cursor`, `understand`, `roadmap-summarize`, `decisions`, `ask`, `search`, `link-spec`), as well as full Truth-Driven Lifecycle Engineering (TDLE) commands (`spechatch verify --diff --lint-tests`, `spechatch attest`, `spechatch security audit`, `spechatch ci summary`, `spechatch changelog`, `spechatch_version`).

However, two of the highest-frequency daily workflows for solo developers and teams still lack dedicated core slash-command skills:
1. **TDLE Release Readiness & Truth Bundle (`spechatch-release`):** Users must manually remember the exact multi-step sequence (`verify --lint-tests` → `test run` → `security audit` → version bump → `roadmap sync` → `changelog` → `attest` + `attest --verify` → release summary) and human checkpoints before tagging or pushing.
2. **Spec-Grounded PR & Diff Review (`spechatch-review`):** Generic AI code reviews check code style without grounding findings in `spechatch verify --diff <base> --lint-tests`, active BDD Acceptance Criteria (`AC-*`), active `DEC-*` architectural decisions/rejected alternatives, or `spechatch security audit`.

Adding `spechatch-release` and `spechatch-review` as **bundled Core Skills** (lazy-loaded, localized across all 5 locales, zero MCP tool budget impact) makes both workflows one slash command away out-of-the-box after `spechatch setup` or `spechatch agents sync`.

## 2. Scope & Non-Goals

### In Scope
- **Catalog & Default Core Registration:**
  - Register `spechatch-release` and `spechatch-review` as `tier="core"` `CatalogEntry` items in `SKILL_CATALOG` (`src/spechatch/agents.py`).
  - Include both in `AgentsConfig.skills` default list (`src/spechatch/config.py`) and in `_render_skill` localized core-skill dispatch (`src/spechatch/agents.py`).
  - Keep existing `tier="methodology"` skill `spechatch-code-review` intact (backward compatible) while clearly distinguishing `spechatch-review` as the deterministic SpecHatch CLI/MCP diff-verification review skill.
- **5-Locale Localized Skill Bodies (`src/spechatch/locales/*.json`):**
  - Add `skill.spechatch-release.body` and `skill.spechatch-review.body` across all 5 locales: `en-US`, `it-IT`, `es-ES`, `fr-FR`, and `de-DE`.
  - **`spechatch-release` workflow:** (1) Run `spechatch verify --lint-tests` + `spechatch test run` (and `spechatch security audit`), (2) Check all shipped specs have checked-off ACs and linked tests, (3) Bump SemVer (`spechatch_version` / `{{bump_cmd}}`), sync `specs/ROADMAP.md` (`spechatch_roadmap_sync`), and regenerate `CHANGELOG.md` (`spechatch changelog -o CHANGELOG.md`), (4) Generate & verify the SHA-256 Release Truth Bundle (`spechatch attest --lint-tests -o ...` and `spechatch attest --verify ...`), (5) Draft release notes (`spechatch roadmap summarize --audience release`) and **pause for explicit human confirmation** before tagging, pushing, or publishing.
  - **`spechatch-review` workflow:** (1) Run `spechatch verify --diff <base> --lint-tests` (catches live spec drift, `scope:` creep, dead `tests.paths`, governed `DEC-*` scopes, and diff-scoped fake-green tests), (2) Load governing spec(s), BDD `AC-*` checkboxes, and active `DEC-*` decisions/rejected alternatives via `spechatch_context`, (3) Run `spechatch security audit` (and `spechatch ci summary` when preparing a PR comment), (4) Report a structured spec-grounded review verdict (AC coverage, decision compliance, test integrity, security findings) without mutating files unless asked.
- **Repository Sync & Docs:**
  - Add `spechatch-release` and `spechatch-review` to `spechatch.project.yml` (`agents.skills`), allowlist `!.agents/skills/spechatch-release/` and `!.agents/skills/spechatch-review/` in `.gitignore`, and run `uv run spechatch agents sync` to materialize both `.agents/skills/*/SKILL.md` files.
  - Update `docs/ai-agents-and-mcp.md` (bundled pack count & core skills list), `docs/truth-driven-lifecycle-engineering.md` (mention `/spechatch-release` & `/spechatch-review`), and `README.md` (slash-command quickstart line, staying `<= 320` lines).
- **Automated Tests:**
  - Update `tests/test_agents_sync.py`, `tests/test_agent_catalog.py`, `tests/test_i18n.py`, and `tests/test_readme_docs.py` to verify both skills across all 5 locales, catalog tier (`core`), default `AgentsConfig`, managed-marker rendering, and zero MCP tool count regression (`11` full / `5` core).

### Out of Scope
- Adding new MCP tools or modifying MCP tool schemas (must remain 11 full / 5 core).
- Removing or renaming existing `spechatch-code-review` (`tier="methodology"`).
- Implementing `spechatch-security`, `spechatch-triage`, or `spechatch-onboard` skills (can be separate future specs).
- Syncing `../spechatch-site` automatically (remind user per workspace rule after docs change).

## 3. Acceptance Criteria (BDD)

- [x] **AC-1:** **GIVEN** a fresh `AgentsConfig()` and `SKILL_CATALOG` in `src/spechatch/agents.py`, **WHEN** inspecting default skills and catalog entries, **THEN** both `spechatch-release` and `spechatch-review` are registered with `tier="core"` and included in `AgentsConfig().skills` by default, while `spechatch-code-review` remains intact as `tier="methodology"`.
- [x] **AC-2:** **GIVEN** all 5 bundled locale catalogs (`en-US`, `it-IT`, `es-ES`, `fr-FR`, `de-DE`), **WHEN** rendering `spechatch-release` and `spechatch-review` via `spechatch agents sync` for every locale, **THEN** both skills render valid frontmatter (`name`, `description`), `<!-- managed-by: spechatch -->`, and localized workflow instructions covering `spechatch verify --lint-tests`, `spechatch attest` / `--verify`, `spechatch verify --diff`, `spechatch_context`, `spechatch security audit`, and human release checkpoints.
- [x] **AC-3:** **GIVEN** the `spechatch` repository itself, **WHEN** running `uv run spechatch agents sync`, **THEN** `.agents/skills/spechatch-release/SKILL.md` and `.agents/skills/spechatch-review/SKILL.md` are generated, tracked via `.gitignore` allowlist entries, and reported as `synced` by `spechatch doctor`.
- [x] **AC-4:** **GIVEN** `docs/ai-agents-and-mcp.md`, `docs/truth-driven-lifecycle-engineering.md`, `README.md`, and the test suite, **WHEN** running `make lint && make typecheck && uv run spechatch verify` and `spechatch_test_run`, **THEN** all documentation integrity tests, i18n parity tests, agent catalog/sync tests, and MCP surface budget checks (`11` full / `5` core) pass with zero errors.

## 4. Edge Cases, Empty States & Error Handling

- **Unconfigured `bump-version` / `check` entrypoints:** `_render_skill()` falls back cleanly to `make bump-version` and `make check` when a repository has no custom `commands.entrypoints`.
- **Local-only repos without Incubator:** Both skills must work 100% locally (`spechatch verify`, `spechatch test run`, `spechatch attest`, `spechatch security audit`) without requiring an Incubator server or API key.
- **No accidental auto-push / auto-tag:** `spechatch-release` must explicitly instruct agents to pause for human confirmation before running `git tag`, `git push`, or publishing packages.
- **Pack count consistency:** Adding 2 bundled skills increments the bundled pack count (from `36` → `38`); any hardcoded pack counts in `docs/ai-agents-and-mcp.md` and `tests/test_readme_docs.py` / `tests/test_agent_catalog.py` must be updated consistently.

## 5. Clarifications / Open Questions

- None. Both skills (`spechatch-release`, `spechatch-review`) are scoped as bundled `tier="core"` skills in all 5 locales with zero MCP surface changes.
