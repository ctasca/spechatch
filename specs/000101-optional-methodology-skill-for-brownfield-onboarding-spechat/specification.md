---
id: '000101'
kind: spec
title: Optional Methodology Skill for Brownfield Onboarding (spechatch-hatch)
status: done
created: 2026-12-17 10:31
updated: 2026-12-17 10:39
tests:
  required: true
  links:
    - tests/test_agent_catalog.py
---

# 000101 — Optional Methodology Skill for Brownfield Onboarding (spechatch-hatch)

## 1. Intent & Problem

Epic `E-0006` introduced deterministic brownfield bootstrapping (`spechatch hatch`), which inspects existing Python, TypeScript/JavaScript, Go, Rust, and PHP codebases to discover routes, CLI commands, models, and linked tests, then scaffolds starter `draft` specs with `[NEEDS CLARIFICATION]` markers.

Because brownfield onboarding is primarily a Day-1 / migration workflow rather than a daily recurring task, it belongs as an **optional `methodology` skill** (`spechatch-hatch`) rather than in `tier="core"` defaults. Teams onboarding an existing codebase can install it on demand (`spechatch agents add spechatch-hatch` or via `spechatch setup wizard`) and invoke `/spechatch-hatch` to guide an AI agent through the full grounded workflow:
1. Discover candidates read-only (`spechatch hatch --dry-run --json`),
2. Prioritize the highest-value modules with the human,
3. Scaffold starter draft specs (`spechatch hatch <paths...> --write` / `--all` / `-i`), and
4. Walk through resolving `[NEEDS CLARIFICATION]` markers and verifying template conformance (`spechatch clarify`, `spechatch_clarify`, `spechatch_verify(mode="inspect")`, `spechatch_roadmap_sync`).

## 2. Scope & Non-Goals

### In Scope
- Registering `"spechatch-hatch"` as a `kind="skill"`, `tier="methodology"` entry in `SKILL_CATALOG` (`src/spechatch/agents.py`) — automatically wiring it into `_LOCALIZED_SKILLS`, `AVAILABLE_SKILLS`, `spechatch agents catalog`, `spechatch agents add spechatch-hatch`, and `spechatch setup wizard` optional packs.
- Adding `"skill.spechatch-hatch.body"` across all 5 supported locales (`en-US`, `it-IT`, `de-DE`, `es-ES`, `fr-FR`) in `src/spechatch/locales/*.json` using **only verified real CLI flags** from `spechatch hatch --help` and `spechatch clarify --help`:
  - `spechatch hatch [paths ...] --dry-run --json` (`--limit N`, `--lang-filter python|typescript|go|rust|php`)
  - `spechatch hatch <paths ...> --write` (`--all`, `-i`, `--epic E-XXXX`, `--limit N`, `--force`, `--lang LOCALE`)
  - `spechatch clarify <SPEC_ID> --json` / `--answer N=TEXT` / `--mark-clarified` (or `spechatch_clarify` MCP tool)
  - `spechatch_verify(mode="inspect")` and `spechatch_roadmap_sync`
- Keeping `"spechatch-hatch"` **out** of `AgentsConfig.skills` core defaults so greenfield repos and existing default-skill counts are unaffected.
- Updating `tests/test_agent_catalog.py` (catalog counts `15 → 16` skills / `34 → 35` total + dedicated regression test verifying tier=`methodology`, not in `AgentsConfig().skills`, exact CLI flags across all 5 locales, and `spechatch agents add spechatch-hatch --sync`).

### Out of Scope
- Adding `"spechatch-hatch"` to `tier="core"` or `AgentsConfig.skills` defaults.
- Modifying `src/spechatch/hatch.py` extraction logic or CLI flags.
- Adding `"spechatch-hatch"` to this repository's own `.agents/skills/` (since `spechatch` itself is already fully spec'd).

## 3. Acceptance Criteria (EARS)

- [x] **AC-1:** **GIVEN** `SKILL_CATALOG` and `AVAILABLE_SKILLS` in `src/spechatch/agents.py`, **WHEN** the catalog is inspected, **THEN** `"spechatch-hatch"` is registered with `kind="skill"` and `tier="methodology"` (bringing `SKILL_CATALOG` to `16` entries and `list_catalog("all")` to `35`), and `"spechatch-hatch"` is **not** in `AgentsConfig().skills`.
- [x] **AC-2:** **GIVEN** each of the 5 supported locales (`en-US`, `it-IT`, `de-DE`, `es-ES`, `fr-FR`), **WHEN** `render_skill("spechatch-hatch", cfg, locale=loc)` is called, **THEN** it renders a valid `SKILL.md` containing `name: spechatch-hatch`, `<!-- managed-by: spechatch -->`, `{{project}}` interpolation, and verified CLI commands (`spechatch hatch --dry-run --json`, `--write`, `--lang-filter`, `--epic`, `spechatch clarify`, `--mark-clarified`).
- [x] **AC-3:** **GIVEN** an initialized project, **WHEN** a user runs `spechatch agents add spechatch-hatch` and `spechatch agents sync`, **THEN** `"spechatch-hatch"` is added to `spechatch.project.yml` and `.agents/skills/spechatch-hatch/SKILL.md` is created on disk cleanly.
- [x] **AC-4:** **GIVEN** the updated catalog, locales, and tests, **WHEN** `tests/test_agent_catalog.py`, `tests/test_i18n.py`, and `make test` execute, **THEN** all tests pass with `0` failures and zero locale parity drift.

## 4. Edge Cases, Empty States & Error Handling

- **Zero discovered brownfield candidates:** Skill instructions explicitly direct the agent to report when `spechatch hatch --dry-run --json` returns zero candidates (or all modules are already covered via `hatched_from`) rather than forcing `--force` without human confirmation.
- **Locale key parity:** All 5 `src/spechatch/locales/*.json` files must include `"skill.spechatch-hatch.body"` with `{{project}}` so `tests/test_i18n.py` passes with zero missing keys.
- **No core skill bloat:** Because `tier="methodology"` is opt-in, `default_project_config()` and `tests/test_agents_sync.py` default counts remain unchanged (`6` core skills).

## 5. Clarifications / Open Questions

- None. All CLI flags were verified directly against `spechatch hatch --help` and `spechatch clarify --help`.
