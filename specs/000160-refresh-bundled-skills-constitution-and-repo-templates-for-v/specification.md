---
id: '000160'
kind: spec
title: Refresh Bundled Skills, Constitution, and Repo Templates for v0.143.0
status: done
version: 0.143.1
created: 2027-01-02 09:43
updated: '2027-01-02 10:19'
scope:
- .env.example
- AGENTS.md
- specs/constitution.md
- .agents/rules/always-bump-version-before-commit.md
- .agents/rules/spechatch-incubator-lifecycle.md
- .agents/skills/**
- src/spechatch/agents.py
- src/spechatch/locales/en-US.json
- src/spechatch/locales/it-IT.json
- src/spechatch/locales/es-ES.json
- src/spechatch/locales/fr-FR.json
- src/spechatch/locales/de-DE.json
- tests/test_agent_catalog.py
tests:
  required: true
  paths:
  - tests/test_agent_catalog.py
  - tests/test_i18n.py
  - tests/test_readme_docs.py
  - tests/test_constitution_sync.py
estimate: 5
---
# 000160 — Refresh Bundled Skills, Constitution, and Repo Templates for `v0.143.0`

## 1. Intent & Problem

A comprehensive audit of every Markdown template, bundled skill (31), rule pack (19), locale bundle (5), constitution generator, and repo-local rule file against `spechatch v0.143.0` (`000143`–`000159`) surfaced 4 concrete drift/inaccuracy items (P1), 8 feature-freshness gaps (P2), and 2 repo-local `.md` polish items (P3):

- `.env.example` still documents `SPECHATCH_MCP_PROFILE=full` as `all 19 tools` (stale since `000094`/`HF-0016` compacted MCP to `11` tools).
- `specs/constitution.md` is missing `- **Lessons Directory:** specs/lessons` in Section 6, omits `LL-*` lessons and newer offline CLI commands (`lessons`, `retro`, `estimate`, `git pr`, `ci pr-comment`), and references `README.md` instead of `docs/project-config-reference.md` for `SPECHATCH_*` env var parity.
- Core bundled skills (`spechatch-driven-development`, `spechatch-review`, `spechatch-release`, `spechatch-onboard`, `spechatch-triage`, `spechatch-pull-request`, `spechatch-setup-wizard`), `spechatch-incubator-lifecycle`, `constitution.header`, and `blueprint.body` pre-date recent flagship capabilities (`000145`/`000146` Planning Poker & Fibonacci estimates, `000148` `spechatch_version(changelog=True)`, `000152`–`000154` Live Board Reports Hub & Spec Brief drawer, `000156` `spechatch ci pr-comment`, `000158` `--global` skill install, and `000159` `spechatch verify --coverage`).
- Repo-local `AGENTS.md` and `.agents/rules/always-bump-version-before-commit.md` do not yet reference `LL-*` lessons or `spechatch_version(action="bump", changelog=True)`.

Refreshing all of these templates across all 5 locales and resyncing `.agents/` ensures both `spechatch` itself and every newly initialized user project stay aligned with `v0.143.0`.

## 2. Scope & Non-Goals

### In Scope
- **P1 Concrete Drift Fixes:**
  1. `.env.example`: Update `all 19 tools` → `all 11 tools`.
  2. `skill.spechatch-review.body` (all 5 locales): Update Step 1 to include `--coverage`, Step 2 to check `LL-*` lessons alongside `DEC-*`, and Step 3 to recommend `spechatch ci pr-comment --diff <base> --lint-tests --include-security --coverage`.
  3. `specs/constitution.md`: Add `LL-*` lessons in Section 1 & `- **Lessons Directory:** specs/lessons` in Section 6, add newer offline CLI commands in Section 3, align Section 4 to `.env.example` + `docs/project-config-reference.md`, and note `spechatch_version(action="bump", changelog=True)` in Section 6.
  4. `_render_rule_incubator_lifecycle` (`src/spechatch/agents.py`): Note checking lazy-loaded MCP servers before falling back to CLI and `spechatch_version(action="bump", changelog=True)`.
- **P2 Feature Freshness Updates (`src/spechatch/agents.py` + all 5 locales):**
  5. `_render_skill_sdd` (`spechatch-driven-development`): Add `/spechatch-planning-poker` / `spechatch estimate` to Phases 3–4 and `--coverage` / `verify.coverage` + `spechatch ci pr-comment` to Phases 5–6.
  6. `skill.spechatch-release.body`: Mention `spechatch_version(action="bump", changelog=True)` (`000148`) and `--coverage` on `spechatch verify --lint-tests`.
  7. `skill.spechatch-onboard.body`: Mention Live Spec Board Reports Hub & Spec Brief drawer (`000152`–`000154`), plus `/spechatch-planning-poker`, `/spechatch-retro`, and `/spechatch-setup-wizard`.
  8. `skill.spechatch-triage.body`: Mention `LL-*` lessons (`spechatch lessons list` / auto-matched `error_signature` on `spechatch test run`) and walking the full `clarified -> approved -> in_progress` lifecycle (`LL-0003`).
  9. `skill.spechatch-pull-request.body`: Mention `--coverage` on `spechatch verify --diff <base> --lint-tests` and `spechatch ci pr-comment` as the CI sticky-comment companion.
  10. `constitution.header` (all 5 locales): Mention `LL-*` lessons alongside `DEC-*`, Fibonacci estimation (`spechatch estimate`), and `--coverage` / `spechatch ci pr-comment`.
  11. `blueprint.body` (all 5 locales): Add `lessons/` to the Section 5 repo tree and reference `--coverage` / `spechatch ci pr-comment` in Section 7.
  12. `skill.spechatch-setup-wizard.body` (all 5 locales): Include `spechatch-hatch` and `spechatch-ask` in Step 2's suggested optional skills list.
- **P3 Repo-Local `.md` Polish & Sync:**
  13. `.agents/rules/always-bump-version-before-commit.md`: Note that `spechatch_version(action="bump", target=..., changelog=True)` regenerates `CHANGELOG.md` automatically in one call.
  14. `AGENTS.md`: Mention `LL-*` lessons in Required Orientation #2 and `spechatch_version(changelog=True)` in Core Guardrails.
  15. Run `uv run spechatch agents sync` so all `.agents/skills/` and `.agents/rules/` managed files in this repo stay 100% synced.
  16. Re-install global `~/.gemini/config/skills/spechatch-setup-wizard/SKILL.md` after updating `skill.spechatch-setup-wizard.body`.

### Out of Scope
- `.github/PULL_REQUEST_TEMPLATE.md` branch-aware checkbox changes (tracked separately in `BS-0013`).
- Any Python runtime behavior changes or new CLI flags.
- Changes to the 12 already-clean configurable artifact templates in `src/spechatch/templates.py`.

## 3. Acceptance Criteria

- [x] **AC-1:** **GIVEN** `.env.example`, `specs/constitution.md`, `AGENTS.md`, and `.agents/rules/always-bump-version-before-commit.md`, **WHEN** inspected and verified by `tests/test_readme_docs.py` and `tests/test_constitution_sync.py`, **THEN** `.env.example` accurately reports `11 tools`, `specs/constitution.md` includes `specs/lessons` + `docs/project-config-reference.md` + `v0.143.0` offline commands, and `AGENTS.md` / `always-bump-version-before-commit.md` reflect `LL-*` lessons and `spechatch_version(changelog=True)`.
- [x] **AC-2:** **GIVEN** `src/spechatch/agents.py` and all 5 locale bundles (`en-US`, `it-IT`, `es-ES`, `fr-FR`, `de-DE`), **WHEN** `render_skill()`, `render_rule_pack()`, `render_constitution_markdown()`, and `render_builtin_blueprint()` run across all 5 locales, **THEN** updated skills (`spechatch-driven-development`, `spechatch-review`, `spechatch-release`, `spechatch-onboard`, `spechatch-triage`, `spechatch-pull-request`, `spechatch-setup-wizard`), `spechatch-incubator-lifecycle`, `constitution.header`, and `blueprint.body` include the `v0.143.0` capabilities while preserving 100% placeholder parity (`test_i18n.py`) and zero hardcoded branch/path regressions (`BUG-0019` / `test_agent_catalog.py`).
- [x] **AC-3:** **GIVEN** `uv run spechatch agents sync` executed on this repository, **WHEN** `spechatch agents list`, `spechatch verify`, `make lint`, `make typecheck`, and `spechatch_test_run` run, **THEN** all 23 managed `.agents/` files are `synced` with zero drift and the full test suite passes with 0 regressions.

## 4. Edge Cases, Empty States & Error Handling

- **Locale placeholder parity (`tests/test_i18n.py`):** Every `{{token}}` used in `en-US.json` MUST appear identically in `it-IT.json`, `es-ES.json`, `fr-FR.json`, and `de-DE.json`.
- **No hardcoded branch/path names (`BUG-0019`):** Bundled skills must never hardcode `` `main` ``, `` `develop` ``, `specs/ROADMAP.md`, or `specs/constitution.md` — always use `{{roadmap_file}}`, `{{constitution_file}}`, `{{specs_dir}}`, `{{decisions_dir}}`, `{{lessons_dir}}`.
- **YAML frontmatter validity (`HF-0014`):** All rendered `SKILL.md` and rule `.md` files must parse cleanly via `yaml.safe_load()`.

## 5. Clarifications / Open Questions

- None — all items come directly from the completed `v0.143.0` template audit report.
