# 000013 — Technical Plan

## 1. Architecture & Modules

- **`src/spechatch/blueprint.py`** *(new)*:
  - `BlueprintError(Exception)`
  - `BUILTIN_BLUEPRINT_TEMPLATE: str`
  - `render_blueprint(name, *, project, template_path=None, cwd=None, today=None) -> str`
  - `create_blueprint(cwd, *, name, template_path=None, output_path=None, project_name=None, templates_dir=".spechatch/templates", force=False) -> Path`
- **`src/spechatch/cli.py`**:
  - Add `create` subcommand group with `blueprint` subcommand (`--name` required, `--template` optional, `--output` optional, `--force` flag) and `_cmd_create()` handler.
- **`README.md`**:
  - Document `spechatch create blueprint` under Project & Agent Setup / CLI Reference.

## 2. Data Contracts & Dependencies

- Zero new third-party dependencies.
- Supported template placeholders: `{{name}}`, `{{slug}}`, `{{project}}`, `{{date}}`.

## 3. Test Strategy

- `tests/test_create_blueprint.py`:
  - Built-in template creation in both initialized and uninitialized directories.
  - Custom `--template` file rendering and missing `--template` error handling.
  - Automatic `.spechatch/templates/blueprint.md` override when `--template` is omitted.
  - `--output` nested directory creation, overwrite refusal without `--force`, and overwrite with `--force`.
- `tests/test_readme_docs.py`: verifies `create` is documented in `README.md`.
