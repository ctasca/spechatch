---
id: '000014'
kind: spec
title: Unified Safe Markdown Template Overrides for Specs and Constitution
status: done
version: 0.14.0
authors:
- carlo.tasca
created: 2026-11-28 13:51
updated: 2026-11-28 13:51
tests:
  required: true
  pytest:
  - tests/test_templates_and_new.py
  - tests/test_cli_init_constitute.py
---

# 000014 — Unified Safe Markdown Template Overrides for Specs and Constitution

## 1. Intent & Problem

Auditing `spechatch`'s Markdown generators revealed two inconsistencies:
1. Custom spec template overrides in `src/spechatch/templates.py` used Python `str.format_map()` with single `{id}` braces, which crashes with `KeyError`/`ValueError` whenever a custom Markdown template contains JSON or code blocks with `{...}`, and differed from `blueprint.py`'s `{{double}}` placeholder syntax.
2. `spechatch constitute` had no `--template` flag and did not check `.spechatch/templates/constitution.md` for a project-level override.

## 2. Scope & Non-Goals

### In Scope
- **Safe Spec Template Substitution (`src/spechatch/templates.py`):**
  - Replace `str.format_map()` with safe literal token substitution supporting canonical `{{id}}`, `{{kind}}`, `{{title}}`, `{{status}}`, `{{created}}`, `{{updated}}`, `{{epic_id}}`, `{{version}}` (plus backward-compatible single-brace `{id}` etc.), leaving unknown `{...}` or `{{...}}` braces untouched.
- **Constitution Template Override (`src/spechatch/constitution.py` & `src/spechatch/cli.py`):**
  - Add `--template <path>` to `spechatch constitute`.
  - Resolve templates in order: explicit `--template` > `<paths.templates_dir>/constitution.md` > built-in constitution renderer.
  - Safely substitute `{{project}}`, `{{languages}}`, `{{frameworks}}`, `{{package_managers}}`, `{{mode}}`, `{{specs_dir}}`, `{{roadmap_file}}`, `{{constitution_file}}`, `{{test_required_kinds}}`, and `{{date}}`.
- **README Sync:** Document `--template` on `spechatch constitute`.

### Out of Scope
- Templating `specs/ROADMAP.md` (intentionally deterministic).

## 3. Acceptance Criteria (EARS)

- [x] **AC-1:** WHEN a custom spec template in `.spechatch/templates/` uses `{{id}}` / `{{title}}` (or legacy `{id}`) alongside JSON `{ "key": "val" }` code blocks, THE SYSTEM SHALL substitute known tokens cleanly without raising `KeyError` or `ValueError`.
- [x] **AC-2:** WHEN `spechatch constitute --template <path>` is run, THE SYSTEM SHALL render `constitution.md` from `<path>` with safe `{{...}}` placeholder substitution; WHEN `<path>` is missing, THE SYSTEM SHALL exit `1` with a clear error.
- [x] **AC-3:** WHEN `--template` is omitted and `.spechatch/templates/constitution.md` exists, THE SYSTEM SHALL automatically use that project template override.

## 4. Edge Cases, Empty States & Error Handling

- **Missing `--template` file on `constitute`:** Raise `ConstitutionError` and exit `1`.
- **Unknown placeholders in custom templates:** Leave untouched.

## 5. Clarifications / Open Questions

- None.
