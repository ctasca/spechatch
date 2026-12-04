---
id: '000055'
kind: spec
title: Spec Template Conformance Inspector Command and MCP Tool (spechatch inspect)
status: done
version: 0.54.0
authors:
- ctasca
created: '2026-12-04 10:00'
updated: '2026-12-04 10:20'
files:
  - src/spechatch/inspect_specs.py
  - src/spechatch/cli.py
  - src/spechatch/completion.py
  - src/spechatch/manpage.py
  - src/spechatch/mcp_server.py
  - README.md
  - docs/ai-agents-and-mcp.md
  - docs/cli-reference.md
tests:
  required: true
  files:
    - tests/test_inspect.py
    - tests/test_mcp_server.py
---

# 000055 — Spec Template Conformance Inspector Command and MCP Tool (`spechatch inspect`)

## 1. Intent & Problem

While `spechatch verify` checks spec lifecycle/drift and `spechatch clarify` audits ambiguities, nothing currently checks whether specifications on disk actually conform to the project's configured templates (either the built-in localized templates or custom overrides in `paths.templates_dir`). When humans or AI coding agents draft or edit specs by hand, they frequently omit required template sections (such as `## Acceptance Criteria`, `## Root Cause & Fix`, or custom org-required headings), skip required sibling artifacts (`plan.md`, `tasks.md`), miss required frontmatter fields, or leave unfilled template boilerplate behind.

`spechatch inspect [spec_id]` (and native MCP tool `spechatch_inspect`) inspects one or all specs against the resolved template for each spec's `kind` and `locale`, reporting structured template conformance findings without brittle exact-text diffing.

## 2. Scope & Non-Goals

### In Scope
- New module `src/spechatch/inspect_specs.py`:
  - Pydantic models:
    - `InspectFinding(spec_id, kind, code, severity: Literal["error", "warning"], message, file, expected, found)`
    - `SpecInspectResult(spec_id, kind, title, status, conforms, findings)`
    - `InspectReport(project, locale, passed, strict, specs_inspected, non_conforming_count, results)`
  - `inspect_specs(config, cwd, *, spec_id=None, kind=None, active_only=False, strict=False, locale=None) -> InspectReport`:
    1. Resolves the expected template artifacts via `render_spec_artifacts(config, cwd, dummy_ctx, locale=effective_locale)` (honoring custom project overrides in `paths.templates_dir` first, then built-in localized templates).
    2. **Required sibling artifacts (`missing_artifact`, severity `error`):** Verifies every file listed in `config.artifacts[kind]` (e.g. `specification.md`, `plan.md`, `tasks.md`, `EPIC.md`) exists for directory-based kinds.
    3. **Frontmatter completeness (`missing_frontmatter_key`, severity `error`):** Verifies required frontmatter keys present in the template (`id`, `kind`, `title`, `status`, `created`, `updated`) exist in the spec's primary file frontmatter.
    4. **Required H2 sections (`missing_section`, severity `error`):** Extracts H2 (`## ...`) headings from the rendered template (stripping optional leading numbering like `## 1. ` / `## 2. `, stripping trailing parenthetical hints like `(EARS)` / `(BDD)` / `(Ops)`, and normalizing case/whitespace) and flags any missing template H2 sections in the spec file(s).
    5. **Unfilled template boilerplate (`unfilled_placeholder`, severity `warning`):** Detects leftover template placeholder lines verbatim from the rendered template (e.g. `<incident trigger>`, `<behavior>`, `<action>`, `Describe the problem...`, `Minimal safe fix to restore service.`) outside fenced code blocks.
  - Supports filtering by `spec_id` (single spec), `kind`, and `active_only=True` (skips terminal statuses `done` / `archived` / `rejected` / `deprecated` so mature repos can enforce conformance on active specs without rewriting historical specs).
  - Exit status / `passed`: fails when any `error` finding exists (or any `warning` when `strict=True`).
- CLI command `spechatch inspect [spec_id] [--kind KIND] [--active-only] [--strict] [--lang LOCALE] [--json]` wired in `src/spechatch/cli.py` (added to `LOCAL_COMMANDS`), `src/spechatch/completion.py` (added to `_SPEC_ID_COMMANDS`), and `src/spechatch/manpage.py` (`COMMAND_DOCS["inspect"]`).
- Native 19th MCP tool `spechatch_inspect` in `src/spechatch/mcp_server.py`.
- Documentation updates in `README.md`, `docs/ai-agents-and-mcp.md`, and regenerated `docs/cli-reference.md`.
- Unit tests in `tests/test_inspect.py` and updated `tests/test_mcp_server.py`.

### Out of Scope
- Auto-rewriting or auto-injecting missing sections into spec files (`spechatch inspect` is strictly read-only).
- Exact line-by-line prose diffing against templates (only structural conformance: artifacts, frontmatter keys, H2 sections, and unfilled boilerplate).

## 3. Acceptance Criteria (EARS)

- [x] **AC-1:** **GIVEN** a spec missing a required H2 section from its built-in or custom `paths.templates_dir` template (or missing a required sibling artifact like `plan.md` / `tasks.md`), **WHEN** `spechatch inspect <spec_id>` (or `--json`) runs, **THEN** it reports `missing_section` / `missing_artifact` findings, sets `passed: false`, and exits `1`.
- [x] **AC-2:** **GIVEN** a spec that conforms to its configured template (including custom project template overrides in `.spechatch/templates/`, numbered vs unnumbered H2 headings, and omitted or alternate trailing parenthetical hints such as `## Acceptance Criteria` matching `## 3. Acceptance Criteria (EARS)`), **WHEN** `spechatch inspect <spec_id>` runs, **THEN** it reports `conforms: true`, `passed: true`, and exits `0`.
- [x] **AC-3:** **GIVEN** a repo containing both a `done` historical spec with non-conforming headings and a conforming `in_progress` spec, **WHEN** `spechatch inspect --active-only` runs, **THEN** it skips the terminal `done` spec and exits `0`; and when an active spec contains leftover template boilerplate, `--strict` promotes the `unfilled_placeholder` warning to a failure (`exit 1`).
- [x] **AC-4:** **GIVEN** the native MCP server, **WHEN** `spechatch_inspect` is invoked, **THEN** it returns the structured JSON conformance report (honoring `spec_id`, `kind`, `active_only`, `strict`, and `locale`), and `make check` + `spechatch verify` pass with 0 issues.

## 4. Edge Cases, Empty States & Error Handling

- **Unknown `spec_id`:** Raises `InspectError` (CLI exits `1` with error on `stderr`; MCP returns `{"error": ...}`).
- **Empty `specs/` directory or no matching `--kind` / `--active-only`:** Returns `passed: true`, `specs_inspected: 0`.
- **Localized templates:** Resolves `--lang` / `SPECHATCH_LOCALE` / `config.locale` before comparing H2 headings.

## 5. Clarifications / Open Questions

None — all requirements clarified before implementation.
