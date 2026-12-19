---
id: '000111'
kind: spec
title: Include Parent Epic Reference on Child Specs in Generated CHANGELOG.md
status: done
version: 0.101.0
created: 2026-12-19 12:18
updated: '2026-12-19 12:24'
tests:
  required: true
  paths:
    - tests/test_changelog.py
---

# 000111 — Include Parent Epic Reference on Child Specs in Generated `CHANGELOG.md`

## 1. Intent & Problem

When a multi-spec Epic (such as `E-0007`) is delivered incrementally across several releases (`000096` in `0.88.0`, `000097` in `0.89.0`, `000098` in `0.90.0`, `000099` + `E-0007` in `0.91.0`), `spechatch changelog` currently only mentions `E-0007` under the final release (`0.91.0`) where `EPIC.md` completed. Readers inspecting `0.88.0`, `0.89.0`, or `0.90.0` in `CHANGELOG.md` (or `--json` release notes) cannot see that those specs belonged to `E-0007`.

Adding the parent `epic_id` (and clickable Markdown link to the parent `EPIC.md` when present on disk) to every child spec entry in `spechatch changelog` gives immediate epic traceability across every release without duplicating the epic bullet itself or altering standalone specs.

## 2. Scope & Non-Goals

### In Scope
- Extend `ChangelogEntry` in `src/spechatch/changelog.py` with `epic_id: str | None = None` and `epic_link: str | None = None`, and include `"epic_id"` (and `"epic_link"` when present, or always nullable) in `ChangelogEntry.to_dict()`.
- Resolve `epic_link` as a POSIX relative path from `base_dir` to the parent epic's `primary_file` when the parent epic exists in discovered specs (falling back to plain `epic_id` if the parent epic file is not found on disk).
- Render child spec entries in `_render_entries` with their parent epic reference:
  - When `epic_id` and `epic_link` are present: `- **<spec_id>** ([<epic_id>](<epic_link>)): <title> ([<spec_id>](<link>))`
  - When `epic_id` is present without a resolvable `epic_link`: `- **<spec_id>** (<epic_id>): <title> ([<spec_id>](<link>))`
  - When `epic_id` is `None` (standalone specs, epics, bugfixes, hotfixes): keep exact existing format `- **<spec_id>**: <title> ([<spec_id>](<link>))`.
- Regenerate SpecHatch's own `CHANGELOG.md` so all historical child specs (`E-0001`–`E-0007`) carry their clickable parent epic references.
- Add automated unit and CLI tests in `tests/test_changelog.py`.

### Out of Scope
- Duplicating the `E-xxxx` epic summary bullet under intermediate releases (the epic bullet continues to appear under its own completion `version:`).
- Changing CLI flags, SemVer sorting, or Keep a Changelog section groupings (`Features`, `Bug Fixes`, `Other`).
- Modifying MCP tool schemas.

## 3. Acceptance Criteria

- [x] **AC-1:** **GIVEN** a completed child spec `000096` (`version: 0.88.0`, `epic_id: E-0007`) and parent epic `E-0007` (`specs/epics/E-0007-.../EPIC.md`), **WHEN** `spechatch changelog` renders Markdown, **THEN** the `0.88.0` entry renders `- **000096** ([E-0007](<rel-epic-path>)): <title> ([000096](<rel-spec-path>))`.
- [x] **AC-2:** **GIVEN** a completed child spec whose `epic_id` does not resolve to an epic file on disk, **WHEN** `spechatch changelog` renders Markdown, **THEN** it falls back cleanly to `- **<spec_id>** (<epic_id>): <title> ([<spec_id>](<rel-spec-path>))` without raising an error.
- [x] **AC-3:** **GIVEN** a standalone spec, epic, bugfix, or hotfix with `epic_id: None`, **WHEN** `spechatch changelog` renders Markdown, **THEN** its output format remains `- **<spec_id>**: <title> ([<spec_id>](<rel-spec-path>))` with zero regressions.
- [x] **AC-4:** **GIVEN** `spechatch changelog --json`, **WHEN** serialized via `ChangelogEntry.to_dict()`, **THEN** each entry includes `epic_id` (`"E-0007"` for child specs, `null` for standalone specs) and `epic_link` (relative POSIX path or `null`).
- [x] **AC-5:** **GIVEN** the updated generator and regenerated `CHANGELOG.md`, **WHEN** `make check` and `spechatch verify` run, **THEN** all tests (including `tests/test_changelog.py`) pass with zero issues and `CHANGELOG.md` displays parent epic links for child specs across `E-0001`–`E-0007`.

## 4. Edge Cases, Empty States & Error Handling

- **Relative link computation:** `epic_link` must use the same `_relative_link(epic.primary_file, base_dir)` helper as `entry.link` so paths work cleanly whether writing to repo root `CHANGELOG.md` or a nested `-o docs/CHANGELOG.md` path (and normalize to POSIX `/` on Windows).
- **Epic referencing itself:** If an `epic` spec somehow has `epic_id == spec.id`, suppress the self-badge so an epic never prints `**E-0007** ([E-0007](...))`.
- **Single-version mode (`--version 0.88.0`):** Child specs in single-version release notes also include their parent epic reference.

## 5. Clarifications / Open Questions

- None. Display format (`- **<spec_id>** ([<epic_id>](<epic_link>)): ...`), fallback when epic file is missing, and JSON fields (`epic_id`, `epic_link`) are fully defined.
