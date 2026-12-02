---
id: "000001"
kind: spec
title: Core Settings, Project Config Schema, Repo Scanner, and Init/Constitute CLI
status: done
version: "0.2.0"
authors:
  - carlo.tasca
created: "2026-11-27 13:50"
updated: "2026-11-27 14:09"
tests:
  required: true
  pytest:
    - tests/test_settings.py
    - tests/test_config.py
    - tests/test_scanner.py
    - tests/test_cli_init_constitute.py
---

# 000001 — Core Settings, Project Config Schema, Repo Scanner, and Init/Constitute CLI

## 1. Intent & Problem

Before `spechatch` can scaffold specs, run validators, sync agent skills/rules, or talk to an incubator server, every repository needs a validated, strongly-typed configuration contract (`spechatch.project.yml`), typed runtime environment settings (`SPECHATCH_*`), and a frictionless onboarding flow:

1. `spechatch init [--scan]` generates `spechatch.project.yml` (optionally grounded in the repo's detected stack, test runners, and command entrypoints).
2. The developer customizes `spechatch.project.yml` (paths, `constitution_file`, kinds, counters, statuses, commands).
3. `spechatch constitute [--scan]` writes the starter `constitution.md` to the exact `paths.constitution_file` configured in `spechatch.project.yml`.

## 2. Scope & Non-Goals

### In Scope
- `SpechatchSettings` (`pydantic-settings`) reading `SPECHATCH_*` environment variables via `get_settings()`.
- Complete Pydantic v2 schema and YAML loader/serializer for `spechatch.project.yml` (`schema_version`, `project`, `mode`, `paths`, `artifacts`, `counters`, `tests`, `statuses`, `hooks`, `agents`, `commands`).
- Deterministic brownfield repository scanner (`scanner.py`) detecting project name, languages/frameworks, package manifests, test runners, command entrypoints (`Makefile`, `justfile`, `package.json`, `Taskfile.yml`), and existing `specs/` layout.
- CLI entrypoint (`spechatch`) implementing:
  - `spechatch init [--scan] [--force] [--project NAME]`
  - `spechatch constitute [--scan] [--force]`
  - `spechatch --version`
- Bundled starter `constitution.md` template rendered with repo scan metadata and configured commands/paths.

### Out of Scope (Deferred to Later Specs)
- `spechatch new`, spec templates (other than `constitution.md`), `spechatch test`, and `spechatch roadmap` (Spec `000002`).
- `spechatch agents sync|list` and bundled skills/rules (Spec `000003`).
- FastAPI + PostgreSQL incubator server and HTTP client (`v0.2.0`).

## 3. Acceptance Criteria (EARS)

- [x] **AC-1 (Settings):** WHEN `get_settings()` is called, THE SYSTEM SHALL load `SPECHATCH_*` environment variables via `SpechatchSettings` (`pydantic-settings`) without reading `os.environ` or `os.getenv` directly, providing defaults for `SPECHATCH_URL` (`http://127.0.0.1:8787`), `SPECHATCH_CONFIG` (`spechatch.project.yml`), `SPECHATCH_API_TOKEN` (`None`), and `SPECHATCH_DATABASE_URL` (`None`).
- [x] **AC-2 (Config Schema & Validation):** WHEN `load_project_config()` reads a valid `spechatch.project.yml`, THE SYSTEM SHALL parse and validate all sections (`schema_version`, `project`, `mode`, `paths`, `artifacts`, `counters`, `tests`, `statuses`, `hooks`, `agents`, `commands`) with sensible defaults for omitted optional sections (including default kinds `epic`, `spec`, `bugfix`, `hotfix`, `brainstorm`, `nice-to-have`, `code-review` and default statuses mapped to the 4 fixed semantic categories `open | active | complete | closed`).
- [x] **AC-3 (Config Error Handling):** WHEN `spechatch.project.yml` is missing, malformed YAML, has an unsupported `schema_version`, references an unknown counter name, or uses an invalid status category, THE SYSTEM SHALL raise a clear `ConfigError` with an actionable message and non-zero CLI exit code.
- [x] **AC-4 (Repo Scanner):** WHEN `scan_repository(root)` runs on a repository, THE SYSTEM SHALL deterministically detect project name, Python/Node/Go/Rust manifests, test runners (`pytest`, `vitest`, `jest`, `playwright`, `go`, `cargo`), `Makefile` targets, and existing `specs/` folders without executing any repository code.
- [x] **AC-5 (`spechatch init`):** WHEN a user runs `spechatch init [--scan]`, THE SYSTEM SHALL write `spechatch.project.yml` at the configured path (repo root by default) and SHALL NOT write `constitution.md` or overwrite an existing `spechatch.project.yml` unless `--force` is passed.
- [x] **AC-6 (`spechatch constitute`):** WHEN a user runs `spechatch constitute [--scan]`, THE SYSTEM SHALL load `spechatch.project.yml`, create parent directories as needed, and write a starter constitution Markdown file to `paths.constitution_file` (refusing to overwrite an existing file unless `--force` is passed).
- [x] **AC-7 (Dogfooding Check):** WHEN `uv run spechatch init --scan` and `uv run spechatch constitute --scan` are tested against a repository structured like `spechatch` itself (`pyproject.toml` + `Makefile` + `pytest`), THE SYSTEM SHALL detect `project: spechatch`, `pytest` runner, and `make` targets (`check`, `test`, `lint`, `format`, `typecheck`, `bump-version`).

## 4. Edge Cases, Empty States & Error Handling

- **Empty directory:** `spechatch init --scan` in a completely empty folder falls back to directory basename as `project`, built-in default `paths`/`counters`/`statuses`, and empty `commands.entrypoints`.
- **Existing `spechatch.project.yml` without `--force`:** Exits with status code `1` and prints a clear message suggesting `--force` to overwrite.
- **Missing `spechatch.project.yml` on `spechatch constitute`:** Exits with status code `1` and instructs the user to run `spechatch init` first.
- **Custom `SPECHATCH_CONFIG` env var:** Both `init` and `constitute` respect `SPECHATCH_CONFIG` (or `--config <path>` CLI flag overriding the env var).
- **Non-UTF8 or unreadable files during `--scan`:** Scanner ignores binary/unreadable files gracefully without crashing.

## 5. Clarifications / Open Questions

- None — all scope boundaries (`init` writes only `spechatch.project.yml`; `constitute` writes `<paths.constitution_file>`) are resolved.
