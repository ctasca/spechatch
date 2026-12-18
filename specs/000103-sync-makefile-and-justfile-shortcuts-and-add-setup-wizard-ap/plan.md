# 000103 — Technical Plan

## 1. Architecture & Modules

### 1.1 `src/spechatch/makefile_gen.py`
- Expand `local_targets` in `render_makefile_block()` with the synced Local SDD targets:
  - `sh-status` → `$(SPECHATCH) status $(if $(BOARD),--board,) $(if $(GRAPH),--graph,) $(ARGS)`
  - `sh-understand` → `$(SPECHATCH) understand $(ID) $(if $(AUDIENCE),--audience $(AUDIENCE),) $(ARGS)`
  - `sh-ask` → `$(SPECHATCH) ask "$(Q)" $(ARGS)`
  - `sh-hatch` → `$(SPECHATCH) hatch $(if $(DRY_RUN),--dry-run,) $(if $(WRITE),--write,) $(ARGS)`
  - `sh-clarify` → `$(SPECHATCH) clarify $(ID) $(ARGS)`
  - `sh-inspect` → `$(SPECHATCH) inspect $(ID) $(ARGS)`
  - `sh-promote` → `$(SPECHATCH) promote $(ID) $(ARGS)`
  - `sh-decisions` → `$(SPECHATCH) decisions $(or $(ACTION),list) $(ARGS)`
  - `sh-security` → `$(SPECHATCH) security audit $(ARGS)`
  - `sh-security-scan` → `$(SPECHATCH) security scan $(ARGS)`
  - `sh-sandbox` → `$(SPECHATCH) sandbox compile $(if $(CHECK),--check,) $(if $(DRY_RUN),--dry-run,) $(ARGS)`
  - `sh-roadmap-summarize` → `$(SPECHATCH) roadmap summarize $(if $(AUDIENCE),--audience $(AUDIENCE),) $(ARGS)`
  - `sh-changelog` → `$(SPECHATCH) changelog $(ARGS)`
  - `sh-version` → `$(SPECHATCH) version show $(ARGS)`
  - `sh-version-bump` → `$(SPECHATCH) version bump $(or $(PART),patch) $(ARGS)`
  - `sh-ci-summary` → `$(SPECHATCH) ci summary $(ARGS)`
  - `sh-resolve` → `$(SPECHATCH) resolve $(ARGS)`
  - `sh-config` → `$(SPECHATCH) config show $(ARGS)`
  - `sh-setup-summarize` → `$(SPECHATCH) setup summarize $(ARGS)`
- Enhance existing targets with newer flags while staying 100% backward-compatible:
  - `sh-doctor`: add `$(if $(TOKENS),--tokens,)`
  - `sh-epic`: add `$(if $(LOCAL),--local,)`
  - `sh-serve`: add `$(if $(AUTH),--auth,)`
- Keep `MANAGED_BEGIN`, `MANAGED_END`, `.PHONY`, TAB indentation, and `sh-help` aligned with every target.

### 1.2 `src/spechatch/justfile_gen.py`
- Mirror all newly added Local SDD `sh-*` recipes in `render_justfile_block()` (`sh-status`, `sh-understand`, `sh-ask`, `sh-hatch`, `sh-clarify`, `sh-inspect`, `sh-decisions`, `sh-security`, `sh-security-scan`, `sh-sandbox`, `sh-roadmap-summarize`, `sh-changelog`, `sh-version`, `sh-version-bump`, `sh-ci-summary`, `sh-resolve`, `sh-config`, `sh-setup-summarize`) while preserving `windows-shell`, `{{spechatch}}`, and `include_incubator` gating.

### 1.3 `src/spechatch/wizard.py`
- Import `create_makefile`, `MakefileGenError` from `spechatch.makefile_gen` and `create_justfile`, `JustfileGenError` from `spechatch.justfile_gen`.
- Add `_SHORTCUT_FORMAT_OPTIONS` (`makefile`, `justfile`, `both`) and `_EXISTING_FILE_OPTIONS` (`append`, `overwrite`, `skip`).
- At the end of Step 6 (right after the optional `sandbox` policy block, so existing `_ScriptedPrompter` positional `confirms` lists remain unaffected when `default=False`):
  1. Prompt `prompter.confirm("Generate or append managed sh-* Makefile / justfile shortcuts?", default=False)`.
  2. If confirmed, prompt `prompter.select("Shortcut file format:", _SHORTCUT_FORMAT_OPTIONS, default="makefile")`.
  3. For each selected target (`Makefile` and/or `justfile`):
     - Check if `(resolved_cwd / filename).exists()`.
     - If it exists, emit a notice and prompt `prompter.select(f"Existing {filename} detected. How would you like to proceed?", _EXISTING_FILE_OPTIONS, default="append")`.
     - If `skip`, record a skipped action and continue.
     - If `dry_run`, record the planned `WizardAction(step=6, action="create_makefile" | "create_justfile", detail=..., applied=False)` without touching disk.
     - Otherwise invoke `create_makefile(..., append=(mode == "append"), force=(mode == "overwrite"))` (or `create_justfile(...)`), catching `MakefileGenError` / `JustfileGenError` and recording a warning action instead of raising.

## 2. Data Contracts & Dependencies

- No changes to `spechatch.project.yml` schema or `WizardResult` dataclass fields (all new wizard steps emit standard `WizardAction` entries).
- No new external dependencies.
- Backward-compatible with existing `# --- spechatch:begin ---` / `# --- spechatch:end ---` blocks.

## 3. Test Strategy

- `tests/test_create_makefile.py`: Assert all new `sh-*` targets appear in `.PHONY`, `sh-help`, and TAB-indented recipes; assert `--local-only` still excludes Incubator targets; verify `make sh-help` passes when `make` is installed; verify `--append` idempotently upgrades an older managed block to the new targets.
- `tests/test_create_justfile.py`: Assert all new `sh-*` recipes are present, `--local-only` excludes Incubator recipes, and `--append` updates an existing managed block cleanly.
- `tests/test_setup_wizard.py`:
  - Test opting into `Makefile` when no `Makefile` exists (creates file).
  - Test opting into `Makefile` when a `Makefile` already exists and choosing `append` (preserves user targets, appends managed block) and re-running with `append` (idempotently updates).
  - Test choosing `overwrite` vs `skip` on an existing `Makefile`.
  - Test `--dry-run` with existing `Makefile` + `append` writes zero files and records planned action.
  - Test malformed managed markers in existing `Makefile` produce a non-fatal warning action without crashing or modifying the file.
