# 000161 — Implementation Plan

## 1. Architecture & Modules

- **`src/spechatch/agents.py`**:
  - Register `CatalogEntry(name="typed-config", kind="rule_pack", tier="methodology", summary=...)` in `RULE_PACK_CATALOG` (`19 → 20` packs, `50 → 51` total catalog entries).
  - Wire `"typed-config": ("spechatch-typed-config.md", "rule.typed-config.body")` in the localized rule-pack renderer table.
  - Update `_render_rule_spec_first` to mention `lessons_dir` / `LL-*` alongside `decisions_dir` / `DEC-*`.
  - Update `_render_rule_release` to use `spechatch_version(action="bump", changelog=True)` and note skipping redundant full test re-runs after manifest/docs-only version bumps.
- **Locale Bundles (`src/spechatch/locales/{en-US,it-IT,es-ES,fr-FR,de-DE}.json`)**:
  - Add `rule.typed-config.body` with identical `{{project}}` placeholder across all 5 locales.
  - Update `rule.python-uv.body`, `rule.always-bump-semver.body`, and `rule.tdd-first.body` across all 5 locales.
- **Repository Dogfooding (`spechatch.project.yml`, `.agents/`)**:
  - Enable `gitflow`, `python-uv`, `always-bump-semver`, and `typed-config` in `spechatch.project.yml` and run `uv run spechatch agents sync`.
  - Delete `.agents/rules/never-work-on-main-branch.md`, `.agents/rules/always-use-uv-command.md`, `.agents/rules/always-uv-add.md`, and `.agents/skills/git-workflow/`.
  - Convert `.agents/rules/always-bump-version-before-commit.md` (slimmed to repo-specific commit/merge suffix + manifest list) and `.agents/rules/always-use-pydantic-settings.md` to `trigger: model_decision`.

## 2. Data Contracts & Dependencies

- No new external dependencies or schema version bumps.
- `RULE_PACK_CATALOG` adds one backward-compatible entry (`typed-config`, `tier="methodology"`).
- All 5 locale JSON catalogs maintain 100% key and `{{placeholder}}` parity (`120 → 121` keys).

## 3. Test Strategy

- Update `tests/test_agent_catalog.py` catalog count assertions (`len(RULE_PACK_CATALOG) == 20`, `len(list_catalog(kind_filter="all")) == 51`) and add `test_typed_config_and_enhanced_rule_packs_across_locales()` covering all 5 locales.
- Run `tests/test_i18n.py` (key & placeholder parity), `tests/test_agents_sync.py`, `make lint`, `make typecheck`, `spechatch_test_run`, `spechatch_verify`, and `spechatch doctor --tokens --skip-remote`.
