---
id: '000056'
kind: spec
title: Dedicated spechatch.project.yml Configuration Reference Guide and Drift Check
status: done
version: 0.54.1
authors:
- ctasca
created: '2026-12-04 10:30'
updated: '2026-12-04 10:39'
files:
  - docs/project-config-reference.md
  - README.md
  - docs/getting-started.md
tests:
  required: true
  files:
    - tests/test_readme_docs.py
---

# 000056 — Dedicated `spechatch.project.yml` Configuration Reference Guide and Drift Check

## 1. Intent & Problem

`spechatch.project.yml` is the single source of truth for every repository's paths, spec kinds, artifact layouts, monotonic counters, test runners, status lifecycle, hooks, AI agent targets/packs, canonical command entrypoints, and Layer 2 security scanners. Currently, configuration keys are scattered across guide snippets without a dedicated reference page explaining every option, its type, default value, allowed choices, and runtime behavior.

Adding a dedicated `docs/project-config-reference.md` guide — paired with an automated schema drift check in `tests/test_readme_docs.py` — ensures users have a complete, authoritative reference that stays permanently in sync with `src/spechatch/config.py`.

## 2. Scope & Non-Goals

### In Scope
- New documentation guide `docs/project-config-reference.md` covering:
  - Overview & config path resolution (`spechatch.project.yml`, `--config`, `SPECHATCH_CONFIG`).
  - Complete annotated `spechatch.project.yml` example.
  - Detailed option tables (key, type, default, behavior) for every top-level and nested section in `ProjectConfig`:
    1. Core metadata: `schema_version`, `project`, `secret_prefix`, `locale`, `mode`
    2. `paths`: `specs_dir`, `constitution_file`, `roadmap_file`, `templates_dir`, `kinds`
    3. `artifacts`: directory-based vs `["single"]` layouts
    4. `counters`: `counter`, `prefix`, `start`, `pad`, `step`
    5. `tests`: `required`, `optional`, `runners.<name>.command` (`{targets}`, `{report}` placeholders), including concrete examples for **Python**, **JavaScript**, **React**, **PHP**, **Rust**, and **multiple runners** in a polyglot/monorepo setup
    6. `statuses`: `default`, `definitions.<name>` (`category`, `requires_test`, `requires_no_ambiguity`, `requires_human_approval`), `transitions`, `by_kind`
    7. `hooks`: `before-spec`, `after-spec` (`command`, `kinds`)
    8. `agents`: `targets`, `skills`, `rule_packs`, `pack_dirs`
    9. `commands`: `strict`, `entrypoints[]` (`name`, `file`, `invoke`, `forbid_raw`, `targets.<name>` with `description`, `require_confirmation`)
    10. `security`: `fail_on`, `scanners.<name>` (`command`, `format`, `severity`, `timeout_seconds`)
- Link `docs/project-config-reference.md` from `README.md` (Documentation Guides table, using PyPI-safe absolute GitHub URL) and `docs/getting-started.md`.
- Automated drift check in `tests/test_readme_docs.py` asserting that `docs/project-config-reference.md` exists, is linked from `README.md`, and documents every field of `ProjectConfig` and its nested Pydantic config models (`PathsConfig`, `CounterConfig`, `TestsConfig`, `StatusesConfig`, `StatusDefinition`, `HooksConfig`, `AgentsConfig`, `CommandsConfig`, `CommandEntrypointConfig`, `CommandTargetConfig`, `SecurityConfig`, `SecurityScannerConfig`).

### Out of Scope
- Changing `ProjectConfig` schema fields or adding a CLI config generator command (this spec is documentation + schema-drift testing only).
- Updating the separate `spechatch-site` Astro repository.

## 3. Acceptance Criteria (EARS)

- [x] **AC-1:** **GIVEN** `src/spechatch/config.py`, **WHEN** `docs/project-config-reference.md` is inspected, **THEN** every top-level field of `ProjectConfig` and every nested field of all configuration sub-models is documented with its type, default value, and concrete runtime behavior.
- [x] **AC-2:** **GIVEN** `README.md` and `docs/getting-started.md`, **WHEN** a reader browses the documentation guides, **THEN** `docs/project-config-reference.md` is linked cleanly (using an absolute GitHub URL in `README.md` so PyPI rendering stays valid).
- [x] **AC-3:** **GIVEN** `tests/test_readme_docs.py`, **WHEN** `make check` and `spechatch verify` run, **THEN** the automated drift test verifies every `ProjectConfig` and nested model field appears in `docs/project-config-reference.md` and all checks pass with 0 issues.
- [x] **AC-4:** **GIVEN** `docs/project-config-reference.md`, **WHEN** a developer configures `tests.runners`, **THEN** the guide provides copy-pasteable JUnit XML runner examples for **Python**, **JavaScript**, **React**, **PHP**, and **Rust**, plus a **multiple `tests.runners`** polyglot/monorepo example explaining how `spechatch test` and `--runner <name>` work.

## 4. Edge Cases, Empty States & Error Handling

- **Aliased fields in `HooksConfig`:** `HooksConfig` uses hyphenated YAML aliases (`before-spec`, `after-spec`); the drift test checks the serialized YAML alias names so the docs match what users actually write in `spechatch.project.yml`.
- **PyPI link safety:** `README.md` links to `docs/project-config-reference.md` via `https://github.com/ctasca/spechatch/blob/main/docs/project-config-reference.md` so `test_readme_links_are_pypi_safe` continues to pass.

## 5. Clarifications / Open Questions

None — all requirements are unambiguous and derived directly from `src/spechatch/config.py`.
