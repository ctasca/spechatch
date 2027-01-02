---
id: '000165'
kind: spec
title: Sync Setup Wizard CLI and Skill via Shared SSOT
status: done
version: 0.148.0
created: 2027-01-02 15:39
updated: '2027-01-02 15:50'
scope:
  - src/spechatch/wizard_steps.py
  - src/spechatch/wizard.py
  - src/spechatch/agents.py
  - src/spechatch/locales/*.json
  - tests/test_setup_wizard.py
  - tests/test_setup_wizard_skill.py
tests:
  required: true
  pytest:
    - tests/test_setup_wizard.py
    - tests/test_setup_wizard_skill.py
---

# 000165 — Sync Setup Wizard CLI and Skill via Shared SSOT

## 1. Intent & Problem

SpecHatch exposes two setup wizard experiences:
1. The interactive CLI wizard (`spechatch setup` in `src/spechatch/wizard.py`).
2. The Zero-CLI IDE skill (`spechatch-setup-wizard` in `src/spechatch/locales/*.json`, also installed globally via `spechatch agents add spechatch-setup-wizard --global`).

Recently shipped features (`000159` orphan-code coverage, `000161` `typed-config` pack, `000162`–`000164` 18-skill Zero-CLI default set and chat secret-hygiene guardrail) caused both wizards to drift:
- `spechatch-setup-wizard` still lists 4 now-default skills (`spechatch-checkpoint`, `spechatch-lessons`, `spechatch-pull-request`, `spechatch-ask`) as "optional", omits `--lang`, `config set mode`, `agents.targets`, `agents sync` (when zero optional packs are chosen), `install-hooks`, and the no-secrets-in-chat guardrail.
- Its loose 4-bullet interview gives AI agents no fixed turn structure, exact question numbering, closed option lists, or defaults — causing every invocation (e.g., during IDE tutorial recordings) to prompt users differently.
- `wizard.py` filters optional packs by `entry.tier != "core"`, unintentionally hiding non-default `core`-tier packs (`spechatch-retro`, `spechatch-incubator-ops`, `spechatch-sync-cursor`, `gitflow`, `quality-gate`, `release`), and does not offer `spechatch ci init` or `verify.coverage`.

Extracting a shared Single Source of Truth (`src/spechatch/wizard_steps.py`) consumed by both `wizard.py` and `agents.py` ensures both wizards stay permanently synchronized whenever catalogs, defaults, locales, or IDE targets evolve.

## 2. Scope & Non-Goals

### In Scope
- Create `src/spechatch/wizard_steps.py` as the shared SSOT for setup wizard options, locales, modes, IDE targets, dynamic default/optional skills & rule packs, and template variables for `render_skill("spechatch-setup-wizard", ...)`.
- Refactor `src/spechatch/wizard.py` to consume `wizard_steps.py`, fixing the optional pack filter (based on not-in-default rather than `tier != "core"`), adding opt-in `verify.coverage` and `spechatch ci init` prompts (defaulting to `False` under `--yes` and respecting `--dry-run`), and updating Step 7 next steps to mention `/spechatch-checkpoint`.
- Update `src/spechatch/agents.py` (`render_skill`) to inject SSOT template variables (`wizard_locales`, `wizard_ide_targets`, `wizard_default_skills_count`, `wizard_optional_skills`, `wizard_optional_rule_packs`) into `skill.spechatch-setup-wizard.body`.
- Rewrite `skill.spechatch-setup-wizard.body` across all 5 locales (`en-US`, `it-IT`, `es-ES`, `fr-FR`, `de-DE`) with a deterministic 4-phase contract (Silent Pre-flight → Fixed Single-Turn Q1–Q6 Interview with exact labels/defaults and no-secrets-in-chat guardrail → Exact 1-to-1 Step 3 CLI command mapping → Fixed Verification & Handoff).
- Add automated sync-guard tests in `tests/test_setup_wizard.py` and `tests/test_setup_wizard_skill.py`.

### Out of Scope
- Changing the CLI argument surface of `spechatch setup` or `spechatch init`.
- Modifying `spechatch-site` documentation (to be flagged separately if `docs/` changes).
- Changing the default skill set in `ProjectConfig` or the MCP server tool surface.

## 3. Acceptance Criteria

- [x] **AC-1:** **GIVEN** the shared SSOT module `src/spechatch/wizard_steps.py`, **WHEN** `wizard.py` and `agents.py` load setup wizard options, **THEN** both consume the same SSOT functions for locales, enforcement modes, IDE targets, optional skills, and optional rule packs without duplicating hardcoded lists.
- [x] **AC-2:** **GIVEN** `default_project_config()`, **WHEN** `wizard_optional_pack_options()` and `wizard_skill_template_vars()` are evaluated, **THEN** zero default-enabled skills (such as `spechatch-checkpoint`, `spechatch-lessons`, `spechatch-pull-request`, `spechatch-ask`) appear in the optional lists, `spechatch-setup-wizard` is excluded from project optional packs, and non-default `core`-tier packs (`spechatch-retro`, `spechatch-incubator-ops`, `gitflow`, `quality-gate`, `release`) ARE included.
- [x] **AC-3:** **GIVEN** any of the 5 supported locales (`en-US`, `it-IT`, `es-ES`, `fr-FR`, `de-DE`), **WHEN** `render_skill("spechatch-setup-wizard", cfg, locale=locale)` is called, **THEN** the rendered `SKILL.md` contains zero unresolved `{{...}}` placeholders, defines a fixed numbered Q1–Q6 single-turn interview contract with explicit defaults, wires `--lang`, `spechatch config set`, `spechatch agents sync` fallback, `spechatch install-hooks`, `spechatch ci init`, and includes the chat secret-hygiene guardrail (never ask for API keys/passwords in chat).
- [x] **AC-4:** **GIVEN** a temporary Git repository, **WHEN** `run_setup_wizard(..., prompter=scripted)` runs with the user opting into `verify.coverage` and GitHub Actions CI (`ci init`), **THEN** `verify.coverage: warn` is persisted in `spechatch.project.yml`, `.github/workflows/spechatch-verify.yml` is scaffolded (and skipped cleanly under `--dry-run` or when an existing workflow is not confirmed for overwrite), and `--yes` leaves both opt-in features disabled (`verify.coverage: off`, no workflow) by default.
- [x] **AC-5:** **GIVEN** the updated `spechatch-setup-wizard` template, **WHEN** `make lint`, `make typecheck`, and `make test` are executed, **THEN** all checks pass with 0 errors and the SSOT sync-guard tests verify that `wizard.py` and `spechatch-setup-wizard` cannot silently drift.

## 4. Edge Cases, Empty States & Error Handling

- **Empty optional selection in IDE skill:** When the user selects zero optional skills/packs in Q5, Step 3 explicitly runs `spechatch agents sync` instead of `spechatch agents add  --sync`.
- **Existing CI workflow in `wizard.py`:** If `.github/workflows/spechatch-verify.yml` already exists and the user opts into CI scaffolding, `wizard.py` prompts before overwriting (default `False`) and records a `skip_ci_workflow` action if declined.
- **Dry-run safety:** Opting into `verify.coverage` or `ci init` under `--dry-run` writes zero files and records `applied=False` `WizardAction` entries.
- **Secret hygiene:** In the IDE skill, Team Incubator setup only configures the non-secret `URL` and explicitly instructs the developer to set `SPECHATCH_API_KEY` / `SPECHATCH_DATABASE_URL` directly in their terminal, never in chat.

## 5. Clarifications / Open Questions

- None — all requirements and SSOT boundaries are resolved.
