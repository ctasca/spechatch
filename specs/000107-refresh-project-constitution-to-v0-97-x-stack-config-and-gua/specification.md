---
id: '000107'
kind: spec
title: Refresh Project Constitution and Default Starter Template to v0.97.x
status: done
version: 0.97.1
created: 2026-12-19 10:00
updated: '2026-12-19 10:10'
tests:
  required: true
  paths:
    - tests/test_constitution_sync.py
---

# 000107 — Refresh Project Constitution and Default Starter Template to v0.97.x

## 1. Intent & Problem

Both SpecHatch's own `specs/constitution.md` and the default starter template rendered by `spechatch constitute` (`src/spechatch/constitution.py` + `src/spechatch/locales/*.json`) still reflect the pre-`E-0004` v0.2.0 layout:
- **Default starter template drift (affects all SpecHatch users):**
  - `constitution.governance` across all 5 locales (`en-US`, `it-IT`, `es-ES`, `fr-FR`, `de-DE`) and custom template `replacements` in `src/spechatch/constitution.py` omit `{{decisions_dir}}`.
  - `constitution.header` omits Architectural Decision Memory (`DEC-*` + rejected alternatives) and testable BDD (`GIVEN / WHEN / THEN`) Acceptance Criteria in Section 1.
- **SpecHatch's own `specs/constitution.md` drift:**
  - The configured pytest runner command omits `--all-extras` (`uv run pytest ...` vs. `uv run --all-extras pytest ...` in `spechatch.project.yml`).
  - `specs/decisions` is omitted from Section 6.
  - Section 2 omits Python `>=3.11`, core/optional extras (`[incubator]`, `[mcp]`, `[mysql]`), and quality tooling (`ruff`, `mypy`, `pytest`, `uv_build`).
  - Key repository-wide guardrails established across specs `000002`–`000106` (Gitflow branching off `develop`, SemVer bump & commit suffix rules, `SpechatchSettings` / `get_settings()` discipline, BDD `GIVEN / WHEN / THEN` ACs, offline-first zero-LLM core CLI, cross-platform POSIX path normalization, secret redaction, and the `000094` MCP 11/5 tool & schema token budget guard) are not captured.

Updating both the default starter template (for all users) and SpecHatch's own `specs/constitution.md` — backed by a lightweight drift test — ensures human contributors and AI agents always load accurate Phase 0 guardrails.

## 2. Scope & Non-Goals

### In Scope
- **Default starter constitution template (`src/spechatch/constitution.py` + all 5 locales: `en-US`, `it-IT`, `es-ES`, `fr-FR`, `de-DE`):**
  - Support `{{decisions_dir}}` in custom `.spechatch/templates/constitution.md` `replacements` and pass `decisions_dir=config.paths.decisions_dir` to `constitution.governance`.
  - Include `Decisions Directory` (`{{decisions_dir}}`) in `constitution.governance` across all 5 locales.
  - Update `constitution.header` Section 1 across all 5 locales to mention Architectural Decisions (`DEC-*`) and testable BDD (`GIVEN / WHEN / THEN`) Acceptance Criteria while staying generic and language-agnostic.
- **SpecHatch's own `specs/constitution.md`:**
  - Replace the starter-template banner and update all 6 sections to reflect v0.97.x:
    1. Purpose & SDD Principles (spec-first `strict`, BDD `GIVEN / WHEN / THEN` ACs, human approval checkpoints, `DEC-*` decisions, living specs).
    2. Technology Stack & Tooling (Python `>=3.11` / 3.11–3.13 cross-platform, core deps `pydantic-settings` + `pyyaml`, optional extras `[incubator]`, `[mcp]`, `[mysql]`, `uv` / `uv_build`, `ruff` line-length 100, `mypy`, `pytest`).
    3. Architecture, Offline-First & Cross-Platform Standards (focused strongly typed modules, Pydantic contracts, offline-first zero-LLM core CLI, POSIX path normalization `as_posix()`, MCP 11/5 tool & `000094` schema token budget guard `<= 18,500` / `<= 8,500` chars + `>= 20`-char Glama TDQS descriptions).
    4. Security & Configuration Guardrails (zero hardcoded secrets, `SpechatchSettings` via `get_settings()`/`load_settings()` with `.env.example` + `README.md` sync, boundary validation, secret redaction/masking, read-only SQLite pings).
    5. Canonical Commands & Quality Gates (exact `make` targets with confirmation required for `make check`, and exact pytest runner `uv run --all-extras pytest {targets} --junitxml={report}`).
    6. Spec, Decision & Branching Governance (`strict`, `specs`, `specs/decisions`, `specs/ROADMAP.md`, `specs/constitution.md`, test-required kinds, Gitflow off `develop`, SemVer bump + `(spec <id>, v<version>)` / `(v<version>)` commit/merge messages).
- **Automated Tests (`tests/test_constitution_sync.py`):**
  - Verify `render_constitution_markdown` renders `decisions_dir`, Architectural Decisions, and BDD ACs across all 5 locales (`en-US`, `it-IT`, `es-ES`, `fr-FR`, `de-DE`) and expands `{{decisions_dir}}` in custom templates.
  - Verify SpecHatch's own `specs/constitution.md` stays synchronized with `spechatch.project.yml` (mode, paths, `decisions_dir`, test-required kinds, declared `make` targets, and configured pytest runner command).

### Out of Scope
- Modifying `spechatch.project.yml`, `pyproject.toml`, or `.agents/rules/`.
- Introducing new CLI commands, flags, or MCP tools.

## 3. Acceptance Criteria

- [x] **AC-1:** **GIVEN** `render_constitution_markdown` invoked for each supported locale (`en-US`, `it-IT`, `es-ES`, `fr-FR`, `de-DE`) with a project config declaring `paths.decisions_dir`, **WHEN** the starter constitution is rendered, **THEN** Section 6 includes the configured `decisions_dir` path and Section 1 references Architectural Decisions (`DEC-*`) and testable `GIVEN / WHEN / THEN` Acceptance Criteria with zero unresolved `{{...}}` placeholders.
- [x] **AC-2:** **GIVEN** a custom `.spechatch/templates/constitution.md` containing `{{decisions_dir}}`, **WHEN** `render_constitution_markdown` renders it, **THEN** `{{decisions_dir}}` is substituted with `config.paths.decisions_dir`.
- [x] **AC-3:** **GIVEN** SpecHatch's updated `specs/constitution.md` and `spechatch.project.yml`, **WHEN** `tests/test_constitution_sync.py` runs, **THEN** `specs/constitution.md` matches `spechatch.project.yml` for `mode` (`strict`), `specs_dir`, `decisions_dir`, `roadmap_file`, `constitution_file`, all test-required kinds, all declared `make` targets, and the exact configured pytest runner command (`uv run --all-extras pytest {targets} --junitxml={report}`), and documents the v0.97.x stack and repository guardrails.
- [x] **AC-4:** **GIVEN** the updated constitution, starter template, and test suite, **WHEN** `spechatch_verify` and `make check` run, **THEN** verification, lint, typecheck, and all tests (including `tests/test_constitution_sync.py` and existing `tests/test_i18n.py` / `tests/test_cli_init_constitute.py`) pass with zero issues.

## 4. Edge Cases, Empty States & Error Handling

- **Backward compatibility for custom templates:** Existing custom `.spechatch/templates/constitution.md` files that do not reference `{{decisions_dir}}` continue rendering unchanged.
- **Locale parity:** All 5 locale JSON files (`en-US`, `it-IT`, `es-ES`, `fr-FR`, `de-DE`) must keep identical key sets and `{{decisions_dir}}` placeholders so `tests/test_i18n.py` parity checks pass.
- **Token budget awareness:** Keep both the starter template and SpecHatch's own `specs/constitution.md` concise (~90–115 lines) so session-start token overhead (`spechatch doctor --tokens`) stays minimal.

## 5. Clarifications / Open Questions

- None. All template gaps and project drift items were verified directly against `src/spechatch/constitution.py`, `src/spechatch/locales/*.json`, `spechatch.project.yml`, `pyproject.toml`, and `.agents/rules/`.
