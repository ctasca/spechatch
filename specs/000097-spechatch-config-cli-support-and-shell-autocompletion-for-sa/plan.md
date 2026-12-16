# 000097 — Technical Plan

## 1. Architecture & Modules

- **`src/spechatch/config_ops.py`:**
  - Add `list_config_schema_keys(model_cls: type[BaseModel] = ProjectConfig, *, prefix: str = "") -> list[str]` to recursively walk `BaseModel` fields (unwrapping `Optional`) and return sorted canonical dot-path keys (including `sandbox.*` and `sandbox.network.*`).
  - Verify `unset_config_value()` properly resets nested `BaseModel` leaf fields (such as `sandbox.network.mode` and `sandbox.enabled`) to their schema defaults when deleted from the candidate dict and re-validated via `ProjectConfig.model_validate()`.
- **`src/spechatch/completion.py`:**
  - Import `list_config_schema_keys` from `spechatch.config_ops` and `SANDBOX_ADAPTERS` from `spechatch.sandbox`.
  - In `_extract_options(parser, *, command_name="", subcommand_name="")`: when inspecting `sandbox` (`compile` / `sync`) option `--target`, populate `value_kind="choices"` and `choices=tuple(SANDBOX_ADAPTERS.keys())` so all 4 shells complete valid sandbox targets while keeping CLI validation in `compile_sandbox_policies()`.
  - In `_extract_subcommands()`: when `parent_name == "config"` and `name in ("get", "set", "add", "remove", "unset")`, set `positional_kind = "config_key"` and `positional_choices = tuple(list_config_schema_keys())`.
  - Render `positional_kind == "config_key"` across all 4 shell renderers (`_render_zsh`, `_render_bash`, `_render_fish`, `_render_powershell`).

## 2. Data Contracts & Dependencies

- **Schema keys exposed by `list_config_schema_keys()`:**
  - Includes `sandbox.enabled`, `sandbox.fail_if_unavailable`, `sandbox.writable_paths`, `sandbox.deny_read`, `sandbox.deny_write`, `sandbox.network.mode`, `sandbox.network.allowed_domains`, `sandbox.deny_env_vars`, `sandbox.allowed_executables`, `sandbox.targets` alongside all existing `ProjectConfig` dot-paths.
- **Sandbox target completion choices:** `("claude-code", "cursor", "codex", "jetbrains", "vscode")` derived directly from `SANDBOX_ADAPTERS` (single source of truth).
- **Dependencies:** Zero new dependencies.

## 3. Test Strategy

- **`tests/test_config_cli.py`:**
  - Add tests covering `AC-1`, `AC-2`, `AC-3`, `AC-4`:
    - `spechatch config set|add|remove|get|show --section sandbox|unset|validate` across scalar, enum, and list `sandbox.*` fields.
    - Rejection of invalid `sandbox.targets`, invalid `sandbox.network.mode`, unknown `sandbox.*` keys, and non-list `add` without mutating `spechatch.project.yml`.
    - `list_config_schema_keys()` coverage of all `sandbox.*` and `sandbox.network.*` keys.
- **`tests/test_completion.py`:**
  - Add tests covering `AC-5`:
    - Assert `zsh`, `bash`, `fish`, and `powershell` completion scripts include `sandbox.enabled`, `sandbox.targets`, `sandbox.network.mode` for `config` subcommands and `claude-code`, `cursor`, `codex`, `jetbrains`, `vscode` for `sandbox compile|sync --target`.
- **Quality Gate:** Run `make lint`, `make typecheck`, `make test`, `spechatch_verify`, and `make check` (after user confirmation).
