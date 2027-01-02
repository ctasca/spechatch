---
id: '000162'
kind: spec
title: Zero-CLI Workspace and Spec-Ops Skills with Core Rule Reflexes
status: done
epic_id: E-0015
version: 0.145.0
created: 2027-01-02 11:15
updated: '2027-01-02 11:41'
scope:
- src/spechatch/agents.py
- src/spechatch/locales/en-US.json
- src/spechatch/locales/it-IT.json
- src/spechatch/locales/es-ES.json
- src/spechatch/locales/fr-FR.json
- src/spechatch/locales/de-DE.json
- .agents/rules/spechatch-incubator-lifecycle.md
- tests/test_agent_catalog.py
- tests/test_agents_sync.py
- tests/test_i18n.py
tests:
  required: true
  paths:
  - tests/test_agent_catalog.py
  - tests/test_agents_sync.py
  - tests/test_i18n.py
estimate: 5
---
# 000162 — Zero-CLI Workspace and Spec-Ops Skills with Core Rule Reflexes

## 1. Intent & Problem

Today, IDE-first developers still have to drop into a terminal for two major everyday command clusters that lack counterpart skills:

1. **Workspace configuration & agent pack management:** `spechatch config (show/get/set/add/remove/unset/validate)`, `spechatch agents (catalog/add/remove/list/sync/import/check/market */push/pull/registry)`, `spechatch board (--local)`, `spechatch create (makefile/justfile)`, `spechatch install-hooks`, and `spechatch setup self-update`.
2. **Spec maintenance & recovery edge-cases:** `spechatch promote` (`BS-*`/`NTH-*` → `spec`/`epic`), `spechatch revise` (post-merge living revisions), `spechatch revalidate` (`needs_revalidation` upstream checks), `spechatch resolve` (duplicate ID & `ROADMAP.md` merge conflicts), and `spechatch sync` / `spechatch bootstrap` (offline `DRAFT-*` reconciliation).

Adding **`spechatch-workspace`** and **`spechatch-spec-ops`** across all 5 locales — plus 1-line automatic reflexes for `spechatch resolve` and `spechatch revalidate` inside `spechatch-core` — eliminates the highest-friction terminal tasks for non-CLI users.

## 2. Scope & Non-Goals

### In Scope
- Add **`spechatch-workspace`** (`tier="core"`) to `SKILL_CATALOG` and all 5 locale bundles (`skill.spechatch-workspace.body`):
  - Guides safe edits to `spechatch.project.yml` (`spechatch config show/get/set/add/remove/validate`), browsing/installing/importing/syncing skills & rule packs (`spechatch agents catalog/add/remove/sync/import/check/market/push/pull`), launching the Live Spec Board (`spechatch board` / `--local`), installing Git pre-commit hooks (`spechatch install-hooks`), scaffolding `Makefile`/`justfile` (`spechatch create makefile|justfile`), and upgrading SpecHatch (`spechatch setup self-update`).
- Add **`spechatch-spec-ops`** (`tier="core"`) to `SKILL_CATALOG` and all 5 locale bundles (`skill.spechatch-spec-ops.body`):
  - Guides promoting brainstorms/nice-to-haves (`spechatch promote`), opening post-merge living revisions (`spechatch revise`), reviewing and clearing `needs_revalidation` flags (`spechatch revalidate`), resolving duplicate IDs and `ROADMAP.md` merge conflicts (`spechatch resolve`), and reconciling offline `DRAFT-*` specs (`spechatch sync` / `spechatch bootstrap`).
- Enhance `spechatch-core` (`_render_rule_spec_first` / `_render_rule_incubator_lifecycle` in `src/spechatch/agents.py`) with 1-line automatic reflexes for `spechatch resolve` (merge ID/roadmap conflicts) and `spechatch revalidate` (`needs_revalidation`).
- Update `tests/test_agent_catalog.py` (`SKILL_CATALOG`: `31 → 33`, total: `51 → 53`) with 5-locale assertions.

### Out of Scope
- Changing `AgentsConfig().skills` default list or dogfooding in `spechatch.project.yml` (handled in `000164`).
- Incubator server/RBAC/webhook/secret operations (handled in `000163`).

## 3. Acceptance Criteria

- [x] **AC-1:** **GIVEN** `SKILL_CATALOG` and all 5 locale bundles (`en-US`, `it-IT`, `es-ES`, `fr-FR`, `de-DE`), **WHEN** `render_skill("spechatch-workspace", cfg, locale=loc)` runs for every locale, **THEN** it renders valid YAML frontmatter with `{{project}}` and covers `spechatch config`, `spechatch agents`, `spechatch board`, `spechatch install-hooks`, `spechatch create makefile`, and `spechatch setup self-update` with 100% placeholder parity and zero `BUG-0019` regressions.
- [x] **AC-2:** **GIVEN** `SKILL_CATALOG` and all 5 locale bundles, **WHEN** `render_skill("spechatch-spec-ops", cfg, locale=loc)` runs for every locale, **THEN** it renders valid YAML frontmatter with `{{project}}` and covers `spechatch promote`, `spechatch revise`, `spechatch revalidate`, `spechatch resolve`, `spechatch sync`, and `spechatch bootstrap` with 100% placeholder parity and zero `BUG-0019` regressions.
- [x] **AC-3:** **GIVEN** `render_rule_pack("spechatch-core", cfg)` and `tests/test_agent_catalog.py`, **WHEN** `make lint`, `make typecheck`, `spechatch_test_run`, and `spechatch_verify` run, **THEN** `spechatch-core` includes automatic `spechatch resolve` and `spechatch revalidate` reflexes and all tests pass with 0 regressions.

## 4. Edge Cases, Empty States & Error Handling

- **Placeholder parity (`tests/test_i18n.py`):** Both new keys must share identical `{{placeholder}}` sets across all 5 locales.
- **No hardcoded branches/paths (`BUG-0019`):** Never hardcode `` `main` ``, `` `develop` ``, `specs/ROADMAP.md`, or `specs/constitution.md` in either skill — always use `{{roadmap_file}}`, `{{constitution_file}}`, `{{specs_dir}}`, `{{project}}`.
- **Confirmation before destructive/global changes:** `spechatch-workspace` must confirm with the user before running `spechatch setup self-update` or modifying `spechatch.project.yml` / `.git/hooks/pre-commit`.

## 5. Clarifications / Open Questions

- None — grounded in the completed CLI-to-Skills Zero-CLI coverage report.
