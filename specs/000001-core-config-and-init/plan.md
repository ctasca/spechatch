# 000001 — Technical Plan

## 1. Architecture & Modules

```text
src/spechatch/
├── __init__.py          # package version + re-export CLI main()
├── settings.py          # SpechatchSettings (pydantic-settings) + cached get_settings()
├── config.py            # Pydantic v2 models for spechatch.project.yml, defaults, load/dump
├── scanner.py           # Deterministic brownfield RepoScanResult + scan_repository()
├── constitution.py      # Renders starter constitution.md from ProjectConfig + optional RepoScanResult
└── cli.py               # argparse CLI (`spechatch init`, `spechatch constitute`, `--version`)
```

## 2. Data Contracts

### `settings.py`
- `class SpechatchSettings(BaseSettings)`:
  - `model_config = SettingsConfigDict(env_prefix="SPECHATCH_", env_file=".env", extra="ignore")`
  - `url: str = "http://127.0.0.1:8787"`
  - `config: Path = Path("spechatch.project.yml")`
  - `api_token: str | None = None`
  - `database_url: str | None = None`
- `@lru_cache(maxsize=1) def get_settings() -> SpechatchSettings` (with `.cache_clear()` helper for tests).

### `config.py`
- `StatusCategory = Literal["open", "active", "complete", "closed"]`
- `EnforcementMode = Literal["advisory", "strict"]`
- `ProjectConfig(BaseModel)`:
  - `schema_version: Literal[1] = 1`
  - `project: str`
  - `mode: EnforcementMode = "strict"`
  - `paths: PathsConfig` (`specs_dir`, `constitution_file`, `roadmap_file`, `templates_dir`, `kinds: dict[str, str]`)
  - `artifacts: dict[str, list[str]]`
  - `counters: dict[str, CounterConfig]` (validates that every kind's `counter` reference resolves to a defined counter)
  - `tests: TestsConfig` (`required`, `optional`, `runners`)
  - `statuses: StatusesConfig` (`default`, `definitions: dict[str, StatusDefinition]`, optional `transitions`, optional `by_kind`; validates `default` exists in `definitions`)
  - `hooks: HooksConfig`
  - `agents: AgentsConfig`
  - `commands: CommandsConfig`
- `ConfigError(Exception)` raised on missing file, invalid YAML, or Pydantic `ValidationError`.
- `load_project_config(path: Path) -> ProjectConfig`
- `render_project_config_yaml(config: ProjectConfig) -> str` (clean, commented, human-editable YAML).

### `scanner.py`
- `RepoScanResult(BaseModel)`:
  - `project_name: str`
  - `languages: list[str]`
  - `frameworks: list[str]`
  - `package_managers: list[str]`
  - `detected_runners: dict[str, TestRunnerConfig]`
  - `detected_entrypoints: list[CommandEntrypointConfig]`
  - `existing_specs_dir: str | None`
  - `existing_roadmap_file: str | None`
- Pure read-only static inspection (`pyproject.toml` via stdlib `tomllib`, `package.json` via stdlib `json`, `Makefile` regex target parsing, `go.mod`, `Cargo.toml`, directory checks). Zero subprocess execution.

### `cli.py`
- `spechatch [--version] [--config PATH] <command>`
  - `init [--scan] [--force] [--project NAME]`
  - `constitute [--scan] [--force]`
- Wired to `[project.scripts] spechatch = "spechatch.cli:main"` in `pyproject.toml`.

## 3. Dependencies
- Runtime: `pyyaml` (for safe YAML parsing/dumping via `yaml.safe_load` / `yaml.safe_dump`).
- Dev: `types-pyyaml` (for strict `mypy` type checking).
- All other parsing (`tomllib`, `json`, `argparse`, `pathlib`, `re`) uses Python 3.11+ stdlib.

## 4. Test Strategy
- `tests/test_settings.py`: defaults, `SPECHATCH_*` env overrides, no direct `os.getenv` usage.
- `tests/test_config.py`: minimal & full config round-trip, default kinds (`bugfix`/`hotfix` included), invalid counter reference, invalid status category, missing file, bad YAML.
- `tests/test_scanner.py`: empty dir, Python+uv+Makefile repo, Node+Vitest repo, non-UTF8 resilience.
- `tests/test_cli_init_constitute.py`: `init`, `init --scan`, overwrite protection & `--force`, `constitute`, `constitute --scan`, custom `paths.constitution_file`, missing config error.
