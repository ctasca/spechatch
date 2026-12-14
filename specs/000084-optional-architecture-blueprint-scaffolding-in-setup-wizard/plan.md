# 000084 — Technical Plan

## 1. Architecture & Modules

- **`src/spechatch/wizard.py`:**
  - Import `create_blueprint` from `spechatch.blueprint` and `slugify` from `spechatch.specs`.
  - In Step 2 (`[2/7] Project Constitution & Architecture Blueprint`), after the constitution prompt, add an opt-in blueprint prompt (`default=False`), optional name/output path prompts, and overwrite check when the target file exists.
  - Execute `create_blueprint(...)` when `not dry_run`, or record a planned `WizardAction(step=2, action="create_blueprint", ..., applied=False)` when `dry_run=True`.
- **`src/spechatch/manpage.py` & `docs/cli-reference.md`:**
  - Mention optional Architecture Blueprint scaffolding in `"setup"` `CommandDoc` and regenerate `docs/cli-reference.md`.
- **`tests/test_setup_wizard.py`:**
  - Update existing scripted confirm lists for the new Step 2 blueprint prompt (`False`).
  - Add `test_setup_wizard_scaffolds_blueprint_and_respects_dry_run_and_overwrite` covering `AC-1`, `AC-2`, `AC-3`, and `AC-4`.

## 2. Data Contracts & Dependencies

- Zero new dependencies; reuses `spechatch.blueprint.create_blueprint` and `spechatch.specs.slugify`.

## 3. Test Strategy

- `tests/test_setup_wizard.py`: Unit & integration tests for blueprint creation, custom output path, localized template rendering, `--dry-run`, existing-file preservation, and `--yes` default skip.
- `tests/test_readme_docs.py`: Verifies `docs/cli-reference.md` stays synchronized.
