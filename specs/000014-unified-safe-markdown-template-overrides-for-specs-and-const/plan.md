# 000014 — Technical Plan

## 1. Architecture & Modules

- **`src/spechatch/templates.py`**: Replace `raw.format_map(format_values)` in `_load_override_template()` with safe double-brace (`{{key}}`) then single-brace (`{key}`) string replacement so arbitrary `{...}` JSON/code snippets never raise `KeyError`/`ValueError`.
- **`src/spechatch/constitution.py`**: Add `ConstitutionError` and optional `cwd` + `template_path` arguments to `render_constitution_markdown()` with `--template` > `<templates_dir>/constitution.md` > built-in resolution and safe `{{token}}` substitution.
- **`src/spechatch/cli.py` & `README.md`**: Add `--template` flag to `spechatch constitute` and document it in `README.md`.

## 2. Data Contracts & Dependencies

- Zero new dependencies; 100% backward compatible with existing `{id}` templates.

## 3. Test Strategy

- `tests/test_templates_and_new.py`: test `{{id}}`/`{{title}}` + JSON `{...}` block in `.spechatch/templates/bugfix.md`.
- `tests/test_cli_init_constitute.py`: test `.spechatch/templates/constitution.md` override, explicit `--template`, and missing `--template` error.
