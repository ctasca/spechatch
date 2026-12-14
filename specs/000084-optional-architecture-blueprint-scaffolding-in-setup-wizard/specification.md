---
id: '000084'
kind: spec
title: Optional Architecture Blueprint Scaffolding in Setup Wizard
status: done
version: 0.77.0
depends_on:
  - '000081'
authors:
  - ctasca
created: '2026-12-14 09:58'
updated: '2026-12-14 10:17'
files:
  - src/spechatch/wizard.py
  - src/spechatch/manpage.py
  - docs/cli-reference.md
tests:
  required: true
  files:
    - tests/test_setup_wizard.py
    - tests/test_readme_docs.py
---

# 000084 — Optional Architecture Blueprint Scaffolding in Setup Wizard

## 1. Intent & Problem

New users onboarding a repository via `spechatch setup wizard` currently get `spechatch.project.yml` and `specs/constitution.md`, but still have to discover and invoke `spechatch create blueprint` separately to scaffold an Architecture Blueprint document. Offering an opt-in Architecture Blueprint prompt inside Step 2 of `spechatch setup wizard` lets developers scaffold a localized (or `.spechatch/templates/blueprint.md`-overridden) blueprint right alongside their constitution while keeping `--yes` non-intrusive and `--dry-run` strictly read-only.

## 2. Scope & Non-Goals

### In Scope
- Extend Step 2 (`Project Constitution & Architecture Blueprint`) in `src/spechatch/wizard.py`:
  - Ask `Scaffold an Architecture Blueprint Markdown document?` via `prompter.confirm(..., default=False)`.
  - When confirmed (`True`), prompt for:
    - Blueprint name (`prompter.text("Blueprint name", default=config.project)`),
    - Output path (`prompter.text("Blueprint output path", default=f"{slugify(bp_name)}-blueprint.md")`).
  - Idempotency: if the target blueprint file already exists, ask `Overwrite existing <path>?` (`default=False`); skip cleanly when `No`.
  - Delegate actual rendering and file creation exclusively to `create_blueprint(...)` in `src/spechatch/blueprint.py`, honoring `config.locale` and `config.paths.templates_dir` (`.spechatch/templates/blueprint.md` override).
  - Respect `--dry-run`: record `WizardAction(step=2, action="create_blueprint", detail=..., applied=False)` without writing any file to disk.
- Update `"setup"` description in `src/spechatch/manpage.py` and regenerate `docs/cli-reference.md`.
- Add unit tests in `tests/test_setup_wizard.py` covering blueprint creation, custom output path, idempotent skip on existing file, and `--dry-run` safety.

### Out of Scope
- Changing `spechatch create blueprint` CLI flags or built-in blueprint templates.
- Creating a blueprint automatically when `--yes` is passed (the blueprint prompt defaults to `False` so `--yes` remains minimal and predictable).

## 3. Acceptance Criteria

- [x] **AC-1:** **GIVEN** a wizard run where the user opts in to scaffolding a blueprint and provides a name and output path, **WHEN** `run_setup_wizard(...)` executes with `dry_run=False`, **THEN** `create_blueprint(...)` writes the rendered Markdown blueprint at the chosen path honoring `config.locale` and `.spechatch/templates/blueprint.md`, and `WizardResult.actions` contains an applied `create_blueprint` action.
- [x] **AC-2:** **GIVEN** a wizard run where the user opts in to scaffolding a blueprint with `dry_run=True`, **WHEN** `run_setup_wizard(...)` executes, **THEN** `WizardResult.actions` records a planned `create_blueprint` action (`applied=False`) and zero blueprint files are created on disk.
- [x] **AC-3:** **GIVEN** the target blueprint file already exists on disk and the user answers `No` to overwriting, **WHEN** `run_setup_wizard(...)` executes, **THEN** the existing blueprint file is preserved untouched without raising `BlueprintError`.
- [x] **AC-4:** **GIVEN** `spechatch setup --yes` is executed, **WHEN** the wizard runs non-interactively with defaults, **THEN** no blueprint file is created automatically and existing wizard tests continue passing cleanly.

## 4. Edge Cases, Empty States & Error Handling

- **Empty blueprint name input:** Falls back to `config.project` cleanly so `create_blueprint` never receives an empty name.
- **Custom template override:** Passing `templates_dir=config.paths.templates_dir` ensures `.spechatch/templates/blueprint.md` is honored automatically.
- **Nested output path (e.g. `docs/architecture-blueprint.md`):** Parent directories are created automatically by `create_blueprint` (or not created in `--dry-run`).
- **Existing scripted tests in `tests/test_setup_wizard.py`:** Update scripted `confirms` lists for the new Step 2 blueprint prompt (`default=False`).

## 5. Clarifications / Open Questions

- None — `create_blueprint()` in `src/spechatch/blueprint.py` already provides all rendering, locale, and template-override semantics.
