# Plan — 000065: CLI for Managing `spechatch.project.yml` (`spechatch config`)

## 1. Architecture & Module Layout

1. **New Pure-Logic Module — `src/spechatch/config_ops.py`**
   - `parse_dot_path(key: str) -> list[str]`: Validates non-empty dot-separated path segments.
   - `find_unknown_keys(raw_data: dict[str, Any], model_cls: type[BaseModel] = ProjectConfig) -> list[str]`: Recursively walks a raw YAML mapping against Pydantic `BaseModel` field schemas (respecting field aliases like `before-spec` / `after-spec` and allowing dynamic keys in `dict[str, V]` fields) to detect typo keys.
   - `validate_target_path(segments: list[str], model_cls: type[BaseModel] = ProjectConfig) -> Any`: Resolves a dotted path against `ProjectConfig`'s field annotations and returns the expected leaf type (or raises `ConfigError` with valid sibling field names on unknown segments).
   - `coerce_cli_value(raw_value: str, expected_annotation: Any) -> Any`: Coerces CLI string input (`true`/`false`, ints, `null`, YAML/JSON lists, comma-separated lists for `list[str]`, or raw string for `str`).
   - `get_config_value(config: ProjectConfig, key: str) -> Any`
   - `set_config_value(path: Path, key: str, raw_value: str, *, dry_run: bool = False) -> ConfigMutationResult`
   - `add_config_list_values(path: Path, key: str, values: list[str], *, dry_run: bool = False) -> ConfigMutationResult`
   - `remove_config_list_values(path: Path, key: str, values: list[str], *, dry_run: bool = False) -> ConfigMutationResult`
   - `unset_config_value(path: Path, key: str, *, dry_run: bool = False) -> ConfigMutationResult`
   - `validate_config_file(path: Path) -> ConfigValidationResult` (runs `load_project_config` + `find_unknown_keys`).

2. **CLI Integration — `src/spechatch/cli.py`**
   - Register `config` subparser with subcommands: `show`, `get`, `set`, `add`, `remove`, `unset`, `validate`, `path`.
   - Implement `_cmd_config(args)` dispatching cleanly to `config_ops.py` with consistent YAML/JSON/plain formatting and exit codes (`0` / `1`).

3. **Docs & Manpage Sync**
   - Add `"config"` `CommandDoc` entry in `src/spechatch/manpage.py`.
   - Regenerate `docs/cli-reference.md` (`uv run --all-extras spechatch man --markdown > docs/cli-reference.md`).
   - Document `spechatch config` in `README.md` (so `tests/test_readme_docs.py` verifies it).

4. **Tests — `tests/test_config_cli.py`**
   - Comprehensive tests covering every subcommand (`show`, `get`, `set`, `add`, `remove`, `unset`, `validate`, `path`), `--section`, `--json`, `--dry-run`, unknown-key detection, invalid-value rollback, dynamic dict entry set/unset (`tests.runners.*`, `security.scanners.*`), and `--config` override.
