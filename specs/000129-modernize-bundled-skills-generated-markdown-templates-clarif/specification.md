---
id: '000129'
kind: spec
title: Modernize Bundled Skills, Generated Markdown Templates, Clarify i18n, and CI Scaffolding
status: done
version: 0.118.0
created: 2026-12-23 13:02
updated: '2026-12-23 13:18'
tests:
  required: true
  files:
    - tests/test_clarify.py
    - tests/test_ci_init_and_summary.py
    - tests/test_agent_catalog.py
    - tests/test_agents_sync.py
    - tests/test_agents_market.py
    - tests/test_create_blueprint.py
    - tests/test_cli_init_constitute.py
    - tests/test_i18n.py
---

# 000129 — Modernize Bundled Skills, Generated Markdown Templates, Clarify i18n, and CI Scaffolding

## 1. Intent & Problem

A comprehensive audit of SpecHatch's bundled rules/skills (`src/spechatch/agents.py`, `src/spechatch/locales/*.json`, `.agents/`), generated Markdown templates (`templates.py`, `blueprint.py`, `constitution.py`), ambiguity checker (`clarify.py`), marketplace scanner (`agents_market.py`), and CI workflow generator (`ci_init.py`) uncovered 9 High and Medium priority defects and drift gaps:

1. **Broken/misleading CLI & MCP flags in 4 bundled skills** across all 5 locales (`spechatch-release` uses invalid `--audience release`; `spechatch-review` uses non-existent `ci summary --diff`; `spechatch-security` misdescribes `doctor --tokens` as auth-token auditing instead of AI context token budgeting; `spechatch-triage` attributes `--link` to `spechatch_new_spec` MCP tool).
2. **EARS vs. BDD contradiction in built-in templates:** `spec`, `epic`, `bugfix`, `hotfix`, and `generic` scaffold EARS (`WHEN ..., THE SYSTEM SHALL ...`) while `clarify.py`, `constitution.md`, and `spechatch-acceptance-criteria` mandate BDD (`GIVEN / WHEN / THEN`), causing `ac_missing_bdd_clauses` warnings on every newly created document.
3. **Out-of-the-box `spechatch clarify` blockers & non-English warnings:** `epic` (`**IAC-1:**`) and `code-review` trigger blocking `missing_acceptance_criteria` errors; `bugfix`/`hotfix` trigger `missing_out_of_scope`; `_OUT_OF_SCOPE_RE` only matches English headings; `fr-FR.json` emits `**AC-1 :**` with a trailing space.
4. **Unpinned CI scaffold (`ci_init.py`):** Generated GitHub Actions workflows use mutable tags (`@v7`, `@v10.4.0`), inline `${{ github.base_ref }}` in `run:`, omit `concurrency:` and `--lint-tests`, and hardcode closed statuses instead of reading `config.statuses.definitions`.
5. **Stale `blueprint.md` and `constitution.md` templates:** Miss modern SpecHatch layout (`spechatch.project.yml`, `specs/constitution.md`, `specs/decisions/`, `specs/ROADMAP.md`), `DEC-*`, `transition`, `board`, `link`, `security audit`/`scan`, `sandbox`, `attest`, and `verify --lint-tests`.
6. **Missing recent CLI & MCP coverage in bundled skills:** Zero mention of `spechatch board` / `board --local`, `spechatch incubator init`, `spechatch_doctor`, `spechatch_epic`, `spechatch config show/validate`, and `verify.lint_tests` / `verify.strict_scope` in `spechatch-driven-development`.
7. **Hardcoded English fallbacks in `templates.py` (`render_decision_document`):** English strings leak into non-English `DEC-*` files.
8. **Security & sync gaps in `agents_market.py`:** `scan_skill_files()` omits `_PROMPT_INJECTION_PATTERNS`, and `sync=True` bypasses `compile_and_sync_agents` when `agents.compiler.enabled` is `true`.

## 2. Scope & Non-Goals

### In Scope
- Fix all 4 bundled skill flag/semantic bugs across all 5 locale JSON catalogs (`en-US`, `de-DE`, `es-ES`, `fr-FR`, `it-IT`), `src/spechatch/agents.py`, and re-sync `.agents/` + `.cursor/rules/`.
- Update all built-in `spec`, `epic`, `bugfix`, `hotfix`, `code-review`, and `generic` template bodies across all 5 locales to use BDD (`GIVEN / WHEN / THEN`) ACs, consistent `**AC-1:**` (and fix `fr-FR` `**AC-1:**` spacing), and add/scope `Out of Scope` cleanly.
- Update `src/spechatch/clarify.py` (and `ci_init.py`) to accept `(?:I)?AC-` checkboxes, recognize localized `Out of Scope` / `Non-Goals` headings across all 5 locales, and avoid false `missing_out_of_scope` warnings on `bugfix`/`hotfix`/`code-review`.
- Harden `src/spechatch/ci_init.py`: pin `actions/checkout`, `astral-sh/setup-uv`, and `actions/github-script` to 40-char commit SHAs, pass `github.base_ref` via `env:`, add `concurrency:`, support `lint_tests` in `build_ci_summary` / workflow generation, and resolve closed statuses from `config.statuses.definitions`.
- Modernize `blueprint.body`, `constitution.header`, `constitution.governance`, and `src/spechatch/constitution.py` across all 5 locales.
- Add missing coverage of `spechatch board` / `board --local`, `spechatch incubator init`, `spechatch_doctor`, `spechatch_epic`, `spechatch config`, and `verify --lint-tests` / `strict_scope` to bundled skills (`agents.py` + locales).
- Localize the 3 hardcoded English fallbacks in `templates.py:render_decision_document()` across all 5 locales.
- Share `_PROMPT_INJECTION_PATTERNS` scanning with `agents_market.scan_skill_files()` and route `agents_market` `sync=True` through `compile_and_sync_agents` when `config.agents.compiler.enabled` is `true`.

### Out of Scope
- Changing the MCP server tool count or schemas (strictly preserves `11 full / 5 core` tools).
- Localizing `CHANGELOG.md` output or renaming `# SPECS-ROADMAP` in `roadmap.py` (deferred low-priority polish).
- Adding new CLI subcommands or breaking existing CLI flags.

## 3. Acceptance Criteria

- [x] **AC-1:** **GIVEN** the 5 locale catalogs (`en-US`, `de-DE`, `es-ES`, `fr-FR`, `it-IT`), `src/spechatch/agents.py`, and synced `.agents/skills/`, **WHEN** inspected, **THEN** `spechatch-release` uses `--audience stakeholders`, `spechatch-review` uses `spechatch ci summary --base <base>`, `spechatch-security` recommends `spechatch doctor` / `spechatch_doctor` for masked auth/env checks (not `doctor --tokens`), and `spechatch-triage` clarifies `--link` belongs on CLI `spechatch new` or `spechatch link add` (not `spechatch_new_spec`).
- [x] **AC-2:** **GIVEN** newly scaffolded `spec`, `epic`, `bugfix`, `hotfix`, and `generic` documents across all 5 supported locales, **WHEN** rendered by `spechatch new`, **THEN** all templates emit BDD `GIVEN / WHEN / THEN` acceptance criteria using `**AC-1:**` (with no space before `:` in `fr-FR`) and trigger zero `ac_missing_bdd_clauses` or `missing_acceptance_criteria` findings in `spechatch clarify`.
- [x] **AC-3:** **GIVEN** `spechatch clarify` run against freshly scaffolded `epic`, `bugfix`, `hotfix`, `code-review`, and non-English (`de-DE`, `es-ES`, `fr-FR`, `it-IT`) `spec` documents, **WHEN** evaluated, **THEN** `clarify.py` recognizes localized `Out of Scope` / `Non-Goals` headings across all 5 locales, recognizes both `**AC-` and legacy `**IAC-` lines, and produces zero false-positive `missing_out_of_scope` or `missing_acceptance_criteria` errors.
- [x] **AC-4:** **GIVEN** `spechatch ci init` generating `.github/workflows/spechatch-verify.yml`, **WHEN** inspected, **THEN** every `uses:` action is pinned to a 40-char lowercase commit SHA, `github.base_ref` is passed via `env:` rather than inline `${{ ... }}` in `run:`, a `concurrency:` block is present, `build_ci_summary` respects `lint_tests` and `config.statuses.definitions` categories for terminal/closed specs.
- [x] **AC-5:** **GIVEN** `spechatch create blueprint` and `spechatch constitute` across all 5 locales, **WHEN** generated, **THEN** `blueprint.md` includes modern SpecHatch layout (`spechatch.project.yml`, `specs/constitution.md`, `specs/decisions/`, `specs/ROADMAP.md`) and SDD/TDLE workflows (`DEC-*`, `security`, `sandbox`, `attest`, `board`, `link`, `transition`, `--lint-tests`), and `constitution.md` includes `clarify`/`inspect`, `transition`, `verify --staged --lint-tests`, and security/sandbox guardrails (rendering active `sandbox` / `security.scanners` config when enabled).
- [x] **AC-6:** **GIVEN** the bundled core skills in `src/spechatch/agents.py` and all 5 locale catalogs, **WHEN** synced via `spechatch agents sync`, **THEN** `spechatch board` / `board --local`, `spechatch incubator init`, `spechatch_doctor`, `spechatch_epic`, `spechatch config show/validate`, and `verify --lint-tests` / `verify.strict_scope` are documented accurately and `.agents/` + `.cursor/rules/` are synced cleanly.
- [x] **AC-7:** **GIVEN** `spechatch decisions add` executed under a non-English locale (e.g. `it-IT`, `es-ES`, `fr-FR`, `de-DE`) with empty rejected/scope/specs fields, **WHEN** `render_decision_document()` renders the `DEC-*` Markdown, **THEN** all fallback labels are localized via locale catalog keys with zero hardcoded English fallback strings.
- [x] **AC-8:** **GIVEN** `src/spechatch/agents_market.py`, **WHEN** `scan_skill_files()` scans a skill containing a prompt-injection payload, **THEN** it flags a security finding using the shared prompt-injection patterns from `agent_compiler.py`; and **WHEN** `install_market_skill` / `update_market_skills` run with `sync=True` while `config.agents.compiler.enabled` is `True`, **THEN** they route sync through `compile_and_sync_agents`.

## 4. Edge Cases, Empty States & Error Handling

- **Backward compatibility with existing `**IAC-` epics:** Existing epics authored before `000129` use `**IAC-1:**`; `clarify.py` and `ci_init.py` must continue matching both `**AC-` and `**IAC-` so no existing repo breaks.
- **Locale placeholder parity:** Every new or edited key across `en-US`, `de-DE`, `es-ES`, `fr-FR`, and `it-IT` must preserve 100% key and `{{placeholder}}` parity (`tests/test_i18n.py`).
- **Existing test expectations:** Existing tests in `tests/test_clarify.py`, `tests/test_ci_init_and_summary.py`, `tests/test_create_blueprint.py`, `tests/test_agents_sync.py`, and `tests/test_agent_catalog.py` must be updated where they previously asserted old EARS/unpinned strings, while keeping all behavioral guarantees green.

## 5. Clarifications / Open Questions

- None. All 9 High and Medium audit findings, target files, locale keys, and backward-compatibility requirements are fully defined.
