---
id: 000086
kind: spec
title: Modernize bundled skills and rule packs across core and all locales
status: done
version: 0.78.0
created: 2026-12-14 13:59
updated: 2026-12-14 14:00
tests:
  required: true
  paths:
    - tests/test_agents_sync.py
    - tests/test_agent_catalog.py
    - tests/test_i18n.py
---

# 000086 — Modernize bundled skills and rule packs across core and all locales

## 1. Intent & Problem

Several bundled SpecHatch skills and rule packs predate newer SpecHatch capabilities
(Architectural Decision Registry, built-in `spechatch security audit` / `spechatch security scan`,
Universal Agent Compiler, and MCP tools such as `spechatch_version`, `spechatch_new_spec`,
`spechatch_test_run`, and `spechatch_context`) or contain Python-specific assumptions
(`uv run spechatch rules sync`, hardcoded `pyproject.toml`/`uv.lock` manifests) that mislead
AI agents in TypeScript, Go, Rust, or globally installed `uv tool` repositories.

Updating both the core renderers in `src/spechatch/agents.py` and the 5 localized methodology
skills across all 5 supported locales (`en-US`, `de-DE`, `es-ES`, `fr-FR`, `it-IT`) ensures
every generated agent pack accurately reflects SpecHatch's full toolchain and works seamlessly
across multi-language repos and existing projects (via `spechatch skills sync` / `spechatch rules sync`).

## 2. Scope & Non-Goals

### In Scope
1. **`spechatch-sync-cursor` core skill (`src/spechatch/agents.py`)**:
   - Replace `uv run spechatch rules sync` with `spechatch rules sync`.
   - Document `spechatch agents compile` when `agents.compiler.enabled` is `true` (so agents edit `config.agents.compiler.source_dir` rather than generated targets).
2. **`release` core rule pack (`src/spechatch/agents.py`)**:
   - Replace Python-only manifest list (`pyproject.toml`, `uv.lock`, `README.md`) with language-agnostic phrasing (`pyproject.toml`, `package.json`, `Cargo.toml`, lockfiles, `README.md`) and mention preferring `spechatch_version` MCP tool when available.
3. **`spechatch-spec-first` core rule (`src/spechatch/agents.py`)**:
   - Reference active Architectural Decisions (`config.resolved_decisions_dir()` / `spechatch decisions list`) alongside `constitution.md`.
   - Normalize `subdir == "."` formatting so it renders `specs/` instead of `specs/.`.
4. **Five localized methodology skills across all 5 locales (`en-US`, `de-DE`, `es-ES`, `fr-FR`, `it-IT`)**:
   - `spechatch-architecture-design`: integrate SpecHatch's Architectural Decision Registry (`spechatch decisions add` / `DEC-XXXX`).
   - `spechatch-security-review`: instruct agents to run `spechatch security audit` / `spechatch_security_audit` and `spechatch security scan` / `spechatch_security_scan`.
   - `spechatch-code-review`: check governed-file Architectural Decisions (`spechatch_context(touched_files=...)`), run `spechatch verify` / `spechatch inspect`, and optionally record formal reviews via `spechatch new code-review`.
   - `spechatch-bug-triage`: allocate defects with `spechatch new bugfix` / `spechatch new hotfix` (or `spechatch_new_spec`), link regression tests in `tests.paths`, and run `spechatch test run` / `spechatch_test_run`.
   - `spechatch-semver`: prefer `spechatch_version(action="bump")` MCP tool when available alongside `{{bump_cmd}}`.
5. Re-sync this repository's managed `.agents/` packs and add regression tests verifying all 8 updates across locales.

### Out of Scope
- Adding brand-new skill or rule pack names to `SKILL_CATALOG` / `RULE_PACK_CATALOG`.
- Changing `spechatch-context`, `spechatch-driven-development`, `spechatch-roadmap`, or `spechatch-incubator-lifecycle` (already modernized in `000080` and `000081`).
- Modifying non-managed user-customized rules or skills.

## 3. Acceptance Criteria (GIVEN / WHEN / THEN)

- [x] **AC-1:** **GIVEN** a `ProjectConfig` with `agents.compiler.enabled=False`, **WHEN** `render_skill("spechatch-sync-cursor", config)` is called, **THEN** the rendered skill invokes `spechatch rules sync` (without `uv run`) and includes the manual `.cursor/rules/*.mdc` fallback.
- [x] **AC-2:** **GIVEN** a `ProjectConfig` with `agents.compiler.enabled=True`, **WHEN** `render_skill("spechatch-sync-cursor", config)` is called, **THEN** the rendered skill instructs agents to edit `config.agents.compiler.source_dir` and run `spechatch agents compile`.
- [x] **AC-3:** **GIVEN** any `ProjectConfig`, **WHEN** `render_rule_pack("release", config)` is called, **THEN** the rendered rule uses language-agnostic manifest wording (not Python-only `pyproject.toml`/`uv.lock`) and mentions `spechatch_version` MCP tool alongside the configured bump command.
- [x] **AC-4:** **GIVEN** a `ProjectConfig` where `paths.kinds["spec"] == "."`, **WHEN** `render_rule_pack("spechatch-core", config)` is called, **THEN** `spechatch-spec-first.md` renders `specs/` (not `specs/.`) and instructs agents to review active Architectural Decisions (`config.resolved_decisions_dir()`) alongside `constitution.md`.
- [x] **AC-5:** **GIVEN** each of the 5 supported locales (`en-US`, `de-DE`, `es-ES`, `fr-FR`, `it-IT`), **WHEN** rendering `spechatch-architecture-design`, `spechatch-security-review`, `spechatch-code-review`, `spechatch-bug-triage`, and `spechatch-semver`, **THEN** each skill includes its upgraded SpecHatch command/MCP guidance (`spechatch decisions add`, `spechatch security audit`/`scan`, `spechatch verify`/`spechatch_context`, `spechatch new bugfix`/`hotfix` + `spechatch test run`, and `spechatch_version`).
- [x] **AC-6:** **GIVEN** all 5 locale JSON files in `src/spechatch/locales/`, **WHEN** `tests/test_i18n.py` executes, **THEN** key parity, placeholder parity (`{{project}}`, `{{bump_cmd}}`, `{{check_cmd}}`), and valid JSON formatting pass with zero errors.
- [x] **AC-7:** **GIVEN** this repository's `.agents/` directory, **WHEN** running `spechatch skills sync` and `spechatch rules sync`, **THEN** managed core packs update cleanly with zero drift on subsequent `spechatch doctor` / `spechatch verify`.
- [x] **AC-8:** **GIVEN** the updated codebase and test suite, **WHEN** `make check` and `spechatch verify` execute, **THEN** linting, formatting, type checking, all tests, and strict spec verification pass with zero issues.

## 4. Edge Cases, Empty States & Error Handling

- **Custom `decisions_dir` or `specs_dir`:** `spechatch-spec-first.md` must read `config.resolved_decisions_dir()` and `config.paths.specs_dir` dynamically rather than hardcoding `specs/decisions`.
- **Non-`.` kind subdirs:** Only normalize `.` (or empty string) to `{specs_dir}/`; preserve non-empty subdirs like `{specs_dir}/epics`, `{specs_dir}/bugfixes`.
- **Unmanaged local overrides:** Existing user files without `<!-- managed-by: spechatch -->` must remain untouched during `skills sync` / `rules sync` (existing non-destructive contract preserved).

## 5. Clarifications / Open Questions

- None. All 8 upgrades are deterministic text/template improvements with full backward compatibility.
