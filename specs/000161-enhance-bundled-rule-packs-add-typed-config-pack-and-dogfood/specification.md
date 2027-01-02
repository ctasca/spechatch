---
id: '000161'
kind: spec
title: Enhance Bundled Rule Packs, Add typed-config Pack, and Dogfood Clean .agents/
  Rules
status: done
version: 0.144.0
created: 2027-01-02 10:49
updated: '2027-01-02 11:00'
scope:
  - src/spechatch/agents.py
  - src/spechatch/locales/en-US.json
  - src/spechatch/locales/it-IT.json
  - src/spechatch/locales/es-ES.json
  - src/spechatch/locales/fr-FR.json
  - src/spechatch/locales/de-DE.json
  - spechatch.project.yml
  - .agents/rules/**
  - .agents/skills/**
  - tests/test_agent_catalog.py
  - tests/test_agents_sync.py
  - tests/test_i18n.py
tests:
  required: true
  paths:
    - tests/test_agent_catalog.py
    - tests/test_i18n.py
    - tests/test_agents_sync.py
---

# 000161 — Enhance Bundled Rule Packs, Add `typed-config` Pack, and Dogfood Clean `.agents/` Rules

## 1. Intent & Problem

An audit of `.agents/rules/` and `.agents/skills/` in `spechatch` against all 19 bundled rule packs in `RULE_PACK_CATALOG` revealed three high-impact cleanup and catalog-improvement opportunities:

1. **Redundant custom rules & unused 730 KB third-party skill:**
   - `.agents/rules/never-work-on-main-branch.md`, `always-use-uv-command.md`, and `always-uv-add.md` duplicate the built-in `gitflow` and `python-uv` catalog rule packs (and `always-use-uv-command.md` lists `uv run pytest`, slightly conflicting with `spechatch-command-entrypoints.md`).
   - `.agents/skills/git-workflow/` (~730 KB, 22 files) is completely unused — its only reference in the repo is `never-work-on-main-branch.md` — yet its verbose YAML description consumes ~230 tokens in every session's system prompt.
   - `.agents/rules/always-bump-version-before-commit.md` (3,046 B / ~762 tokens) accounts for 38% of the repo's always-on rule budget while overlapping heavily with `always-bump-semver`.
2. **Small high-value gaps in existing catalog rule packs:**
   - `python-uv` does not yet remind agents to ask before installing new packages or avoid hand-editing `pyproject.toml` dependencies.
   - `always-bump-semver` and `release` still cite `spechatch_version(action="bump")` without `changelog=True` and lack the no-double-test-run optimization after manifest/docs-only version bumps.
   - `tdd-first` does not yet warn against relying on gitignored/untracked local files in tests (which break CI).
   - `spechatch-spec-first.md` (`spechatch-core`) mentions `DEC-*` decisions but not `LL-*` lessons.
3. **Missing general-purpose `typed-config` catalog rule pack:**
   - Centralizing runtime environment variables in a typed configuration module (rather than scattering `os.getenv` / `process.env` reads) is a universal engineering guardrail currently maintained only as a repo-local rule (`always-use-pydantic-settings.md`).

Upgrading the catalog, adding `typed-config` across all 5 locales, and dogfooding `gitflow`, `python-uv`, `always-bump-semver`, and `typed-config` in `spechatch.project.yml` improves the catalog for all SpecHatch users while substantially cutting per-session AI context overhead in this repository.

## 2. Scope & Non-Goals

### In Scope
1. **Enhance existing catalog rule packs (`src/spechatch/agents.py` + all 5 locales):**
   - `python-uv`: add *"Ask for confirmation before installing new dependencies, and never hand-edit `pyproject.toml` dependencies directly."*
   - `always-bump-semver` and `release`: update `spechatch_version(action="bump")` → `spechatch_version(action="bump", changelog=True)` and note not re-running full test suites after a manifest/docs-only version bump if tests already passed after the final code/test edit (run `spechatch verify` instead).
   - `tdd-first`: add *"Never depend on gitignored or untracked local files in tests (CI pipelines will fail)."*
   - `spechatch-core` (`_render_rule_spec_first`): mention `{{lessons_dir}}` / `LL-*` lessons alongside `{{decisions_dir}}` / `DEC-*` decisions.
2. **Add new `typed-config` methodology rule pack (`RULE_PACK_CATALOG` 19 → 20, total catalog 50 → 51):**
   - Renders `spechatch-typed-config.md` (`trigger: always_on`) across all 5 locales (`en-US`, `it-IT`, `es-ES`, `fr-FR`, `de-DE`) with 100% key/placeholder parity.
   - Guardrails: centralize runtime env vars in a typed settings/config module (`pydantic-settings`, `zod`/`t3-env`, `envconfig`, etc.), never scatter raw `os.getenv` / `os.environ` / `process.env` reads, and keep `.env.example` and config docs in sync.
3. **Dogfood & clean up `.agents/` in this repository:**
   - Enable `gitflow`, `python-uv`, `always-bump-semver`, and `typed-config` in `spechatch.project.yml` and run `uv run spechatch agents sync`.
   - Delete redundant `.agents/rules/never-work-on-main-branch.md`, `.agents/rules/always-use-uv-command.md`, `.agents/rules/always-uv-add.md`, and unused `.agents/skills/git-workflow/`.
   - Slim `.agents/rules/always-bump-version-before-commit.md` to a concise `trigger: model_decision` rule containing only `spechatch`-specific commit/merge suffix conventions (`(spec <id>, vX.Y.Z)` / `(vX.Y.Z)`) and manifest specifics.
   - Switch `.agents/rules/always-use-pydantic-settings.md` to `trigger: model_decision` (keeping repo-specific `SpechatchSettings` / `get_settings()` / `docs/project-config-reference.md` pointers while `typed-config` and `AGENTS.md` remain `always_on`).
4. **Tests:**
   - Update catalog count assertions (`RULE_PACK_CATALOG == 20`, `list_catalog("all") == 51`) and add 5-locale assertions for `typed-config` and enhanced packs (`python-uv`, `always-bump-semver`, `release`, `tdd-first`, `spechatch-core`) in `tests/test_agent_catalog.py`.

### Out of Scope
- Deleting `.agents/rules/remind-spechatch-site-sync.md` or `.agents/rules/never-use-gitignore-files-in-tests.md` (both are tiny `model_decision` rules with 0 always-on token cost).
- Changing `spechatch doctor --tokens` budget thresholds or MCP tool count.
- Modifying external `spechatch-site` docs.

## 3. Acceptance Criteria

- [x] **AC-1:** **GIVEN** `RULE_PACK_CATALOG` and all 5 locale bundles (`en-US`, `it-IT`, `es-ES`, `fr-FR`, `de-DE`), **WHEN** `render_rule_pack()` renders `typed-config`, `python-uv`, `always-bump-semver`, `release`, `tdd-first`, and `spechatch-core`, **THEN** `typed-config` is registered (`len(RULE_PACK_CATALOG) == 20`, `len(list_catalog("all")) == 51`) with valid YAML frontmatter and 100% placeholder parity (`tests/test_i18n.py`), `python-uv` requires asking before installing packages, `always-bump-semver`/`release` cite `changelog=True` and skip redundant test re-runs after manifest-only bumps, `tdd-first` bans gitignored files in tests, and `spechatch-spec-first.md` cites `LL-*` lessons.
- [x] **AC-2:** **GIVEN** `spechatch.project.yml` and `.agents/` in this repository, **WHEN** `gitflow`, `python-uv`, `always-bump-semver`, and `typed-config` are enabled and `uv run spechatch agents sync` runs, **THEN** `.agents/rules/never-work-on-main-branch.md`, `always-use-uv-command.md`, `always-uv-add.md`, and `.agents/skills/git-workflow/` are removed, `always-bump-version-before-commit.md` and `always-use-pydantic-settings.md` use `trigger: model_decision`, and all managed `.agents/` files report `synced`.
- [x] **AC-3:** **GIVEN** the updated catalog, locales, `.agents/` directory, and regression tests in `tests/test_agent_catalog.py`, **WHEN** `make lint`, `make typecheck`, `spechatch_test_run`, `spechatch_verify`, and `spechatch doctor --tokens --skip-remote` run, **THEN** all checks pass with 0 regressions and the always-on workspace token footprint is lower than the pre-change baseline (`~3,295` tokens).

## 4. Edge Cases, Empty States & Error Handling

- **Locale parity (`tests/test_i18n.py`):** Every new or updated key (`rule.typed-config.body`, `rule.python-uv.body`, `rule.always-bump-semver.body`, `rule.tdd-first.body`) must exist in all 5 locales with identical `{{placeholder}}` tokens.
- **YAML frontmatter validity (`HF-0014`):** `spechatch-typed-config.md` and every modified `.agents/rules/*.md` file must parse cleanly with `yaml.safe_load()`.
- **No dangling references:** Zero references to `git-workflow` remain anywhere in `.agents/` after deletion.

## 5. Clarifications / Open Questions

- None — directly grounded in the completed `.agents/rules/` audit report.
