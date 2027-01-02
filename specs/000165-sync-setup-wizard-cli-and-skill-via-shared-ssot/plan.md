# Plan — 000165: Sync Setup Wizard CLI and Skill via Shared SSOT

## 1. Architecture & Modules

Create a focused, strongly typed SSOT module `src/spechatch/wizard_steps.py` imported by both `src/spechatch/wizard.py` and `src/spechatch/agents.py` (using lazy imports or leaf constants from `i18n`, `agent_compiler`, `config`, and `agents` to avoid circular imports):

- **`src/spechatch/wizard_steps.py` (NEW):** Shared Single Source of Truth for wizard locales, modes, IDE targets, dynamic default vs optional skills & rule packs, and `wizard_skill_template_vars()`.
- **`src/spechatch/wizard.py`:** Replace hardcoded `_LOCALE_OPTIONS`, `_MODE_OPTIONS`, `_IDE_OPTIONS`, `_OPTIONAL_PACK_OPTIONS`, `_OPTIONAL_SKILL_NAMES`, and `_OPTIONAL_RULE_PACK_NAMES` with imports from `wizard_steps.py`. Add opt-in `verify.coverage` (Step 5) and GitHub Actions CI scaffolding (`spechatch.ci.render_github_actions_workflow`, Step 6, dry-run & overwrite safe), and mention `/spechatch-checkpoint` in Step 7 Next Steps.
- **`src/spechatch/agents.py` & `src/spechatch/locales/*.json`:** In `render_skill`, merge `wizard_skill_template_vars()` when rendering `spechatch-setup-wizard`. Rewrite `skill.spechatch-setup-wizard.body` across all 5 locales (`en-US`, `it-IT`, `es-ES`, `fr-FR`, `de-DE`) with a deterministic 4-phase contract (Silent Pre-flight → Fixed Single-Turn Q1–Q6 Interview with exact labels/defaults and chat secret-hygiene guardrail → Exact 1-to-1 Step 3 CLI Command Mapping → Fixed Verification & Handoff).

## 2. Data Contracts & Dependencies

- **Type Aliases & Constants (`src/spechatch/wizard_steps.py`):**
  - `WizardOption = tuple[str, str]`
  - `WIZARD_MODES: tuple[WizardOption, ...]` (`strict`, `advisory`)
  - `WIZARD_LOCALES: tuple[WizardOption, ...]` (derived from `SUPPORTED_LOCALES`)
  - `WIZARD_IDE_TARGETS: tuple[WizardOption, ...]` (derived from `ADAPTER_REGISTRY`)
- **Dynamic Catalog Functions (computed from `default_project_config()`, `SKILL_CATALOG`, `RULE_PACK_CATALOG`):**
  - `wizard_default_skills() -> tuple[str, ...]`
  - `wizard_default_rule_packs() -> tuple[str, ...]`
  - `wizard_optional_skills() -> tuple[CatalogEntry, ...]` — all `SKILL_CATALOG` entries not in `default_project_config().agents.skills` and excluding `spechatch-setup-wizard`.
  - `wizard_optional_rule_packs() -> tuple[CatalogEntry, ...]` — all `RULE_PACK_CATALOG` entries not in `default_project_config().agents.rule_packs`.
  - `wizard_optional_pack_options() -> tuple[WizardOption, ...]` — combined `(name, label)` tuple for `wizard.py` Step 4.
  - `wizard_optional_skill_names() -> frozenset[str]` & `wizard_optional_rule_pack_names() -> frozenset[str]`.
  - `wizard_skill_template_vars() -> dict[str, str | int]` — returns `wizard_locales`, `wizard_ide_targets`, `wizard_default_skills_count`, `wizard_optional_skills`, `wizard_optional_rule_packs`.
- **Dependencies:** Zero new third-party dependencies; reuses existing `spechatch.ci.render_github_actions_workflow`, `spechatch.i18n.SUPPORTED_LOCALES`, `spechatch.agent_compiler.ADAPTER_REGISTRY`, and `spechatch.agents` catalogs.

## 3. Test Strategy

- `tests/test_setup_wizard_skill.py`:
  - Assert all 5 locales render cleanly with zero `{{...}}` leftovers.
  - Assert zero default skills appear in `wizard_optional_skills` / rendered optional section, and `spechatch-retro`, `spechatch-incubator-ops`, `typed-config` DO appear.
  - Assert deterministic Q1–Q6 markers, `--lang`, `spechatch config set`, `spechatch agents sync`, `spechatch install-hooks`, `spechatch ci init`, and secret-hygiene warning appear.
- `tests/test_setup_wizard.py`:
  - Verify existing scripted tests pass (updating `confirms` sequences where Step 5 `verify.coverage` shifts indices).
  - Add tests for `wizard_optional_pack_options()` including non-default core packs (`spechatch-retro`, `spechatch-incubator-ops`, `gitflow`).
  - Add tests for `verify.coverage` and `ci init` opt-in, overwrite protection, and `--dry-run`.
- Run `make lint`, `make typecheck`, `make test`, `spechatch verify`, `spechatch roadmap sync`, update `README.md` badge (`DEC-0002`), and refresh `~/.gemini/config/skills/spechatch-setup-wizard/SKILL.md` via `uv run spechatch agents add spechatch-setup-wizard --global`.
