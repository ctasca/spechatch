# 000056 — Architectural Plan

## 1. Architecture & Modules

- **`docs/project-config-reference.md`**: New standalone Markdown reference guide organized by top-level key in `spechatch.project.yml`, with a full annotated example, per-section option tables, and cross-links to related guides (`getting-started.md`, `ai-agents-and-mcp.md`, `cli-reference.md`).
- **`README.md` & `docs/getting-started.md`**: Add `Project Config Reference` (`docs/project-config-reference.md`) to the Documentation Guides table in `README.md` (absolute GitHub URL) and link it from `docs/getting-started.md`.
- **`tests/test_readme_docs.py`**: Add `test_project_config_reference_covers_all_schema_fields()` introspecting `ProjectConfig` and all nested Pydantic config models via `model_fields` (using `field.alias or name`).

## 2. Data Contracts & Dependencies

- Source of truth: `src/spechatch/config.py` (`ProjectConfig`, `PathsConfig`, `CounterConfig`, `TestsConfig`, `TestRunnerConfig`, `StatusesConfig`, `StatusDefinition`, `HooksConfig`, `AgentsConfig`, `CommandsConfig`, `CommandEntrypointConfig`, `CommandTargetConfig`, `SecurityConfig`, `SecurityScannerConfig`).
- Zero new dependencies or runtime code changes.

## 3. Test Strategy

- `tests/test_readme_docs.py`: Automated schema-to-docs drift test ensuring every `ProjectConfig` and nested model field (by YAML alias) is documented in `docs/project-config-reference.md` and that `README.md` links to it with a PyPI-safe URL.
