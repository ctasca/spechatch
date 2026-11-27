---
id: "000003"
kind: spec
title: Built-In Spec Templates, `spechatch new`, Validator (`spechatch test`), and Roadmap (`sync` / `diff`)
status: done
version: "0.4.0"
authors:
  - carlo.tasca
created: "2026-11-27 14:31"
updated: "2026-11-27 14:49"
tests:
  required: true
  pytest:
    - tests/test_templates_and_new.py
    - tests/test_runner_and_validator.py
    - tests/test_roadmap.py
    - tests/test_cli_spec_lifecycle.py
---

# 000003 — Built-In Spec Templates, `spechatch new`, Validator (`spechatch test`), and Roadmap (`sync` / `diff`)

## 1. Intent & Problem

With `spechatch init`, `spechatch constitute`, and `spechatch skills|rules|agents` in place, developers and AI agents still need the core local Spec-Driven Development CLI commands to complete `v0.1.0`:

1. **`spechatch new <kind> "<title>"`** — scaffold new specs using configured counters, paths, and multi-artifact vs. single-file templates (plus non-colliding `DRAFT-YYYYMMDD-<slug>` IDs for `--offline` mode).
2. **`spechatch test [SPEC_ID]`** — deterministically validate spec frontmatter, required artifacts, Clarify/ambiguity markers (`[NEEDS CLARIFICATION]`), linked test file existence (dead-link detection), and optionally run linked test runners.
3. **`spechatch roadmap sync|diff`** — deterministically render `paths.roadmap_file` from specs on disk (with Epics roll-up, Milestone grouping, and `tasks.md` progress) and detect drift before syncing.

## 2. Scope & Non-Goals

### In Scope
- Built-in templates for all 7 default kinds (`spec` [`specification.md`, `plan.md`, `tasks.md`], `epic` [`EPIC.md`], `bugfix`, `hotfix`, `brainstorm`, `nice-to-have`, `code-review`), with optional project overrides in `paths.templates_dir`.
- Spec discovery, YAML frontmatter parsing, SHA-256 `content_hash` calculation, and `tasks.md` progress counting (`completed / total`).
- Local counter allocation respecting `counters` in `spechatch.project.yml` (`prefix`, `start`, `pad`, `step`, and `counter: global` aliasing), plus `--offline` `DRAFT-YYYYMMDD-<slug>` IDs.
- `spechatch new <kind> "<title>" [--epic ID] [--depends-on ID,...] [--milestone M] [--author NAME] [--offline] [--id ID]`.
- `spechatch test [SPEC_ID] [--run-linked]` deterministic validator and Clarify/ambiguity linter.
- `spechatch roadmap sync [--dry-run]` and `spechatch roadmap diff`.

### Out of Scope (Deferred to Later Specs)
- FastAPI + PostgreSQL incubator server, atomic remote `POST /ids`, soft leases, human approval ledger, and SSE (`v0.2.0`).
- Git pre-commit hooks (`spechatch install-hooks`, `spechatch verify --staged`) and JUnit CI ingestion (`v0.3.0`).

## 3. Acceptance Criteria (EARS)

- [x] **AC-1 (`spechatch new` & Counters):** WHEN a user runs `spechatch new <kind> "<title>"`, THE SYSTEM SHALL compute the next available ID from the configured counter in `spechatch.project.yml` (honoring `prefix`, `start`, `pad`, `step`, and `counter: global` sharing) and write either a multi-artifact folder (e.g. `specification.md`, `plan.md`, `tasks.md` for `spec`) or a single file (e.g. `BUG-0001-<slug>.md` for `bugfix`) under `<paths.specs_dir>/<paths.kinds[kind]>/`.
- [x] **AC-2 (Offline Draft Mode):** WHEN `--offline` is passed to `spechatch new`, THE SYSTEM SHALL allocate a non-colliding `DRAFT-YYYYMMDD-<slug>` ID instead of advancing a numeric counter.
- [x] **AC-3 (Template Overrides):** WHEN a custom template file exists under `paths.templates_dir`, THE SYSTEM SHALL render that override instead of the built-in template.
- [x] **AC-4 (`spechatch test` Structural & Frontmatter Checks):** WHEN `spechatch test [SPEC_ID]` runs, THE SYSTEM SHALL validate YAML frontmatter (`id`, `kind`, `title`, `status`), confirm `kind` and `status` exist in `spechatch.project.yml`, and verify all configured artifacts for that kind are present on disk.
- [x] **AC-5 (Clarify / Ambiguity Gate):** WHEN a spec has status with `requires_no_ambiguity: true` (or `active`/`complete` category) and contains any `[NEEDS CLARIFICATION]` marker, THE SYSTEM SHALL report a validation failure and return a non-zero exit code.
- [x] **AC-6 (Test-Link & Dead-Link Detection):** WHEN a spec declares linked test paths in frontmatter `tests:`, THE SYSTEM SHALL verify every referenced file exists on disk; AND WHEN a spec of a `tests.required` kind has a status with `requires_test: true` and declares zero linked tests, THE SYSTEM SHALL fail validation.
- [x] **AC-7 (`spechatch roadmap sync` & `diff`):** WHEN `spechatch roadmap sync` runs, THE SYSTEM SHALL deterministically render `paths.roadmap_file` with an Epics summary table (when epics exist) and a Specs table (with `ID`, `Kind`, `Title`, `Status`, `Epic`, `Milestone`, `Tasks`, `Updated`); AND WHEN `spechatch roadmap diff` runs, THE SYSTEM SHALL return exit code `0` when the file matches disk state or exit code `1` with a unified diff when drifted.
- [x] **AC-8 (Dogfooding):** WHEN `uv run spechatch test` and `uv run spechatch roadmap sync` run on this repository, THE SYSTEM SHALL validate Specs `000001`, `000002`, and `000003` cleanly with 0 errors and render a deterministic `specs/ROADMAP.md`.

## 4. Edge Cases, Empty States & Error Handling

- **Unknown kind on `spechatch new`:** Exits with status `1` and lists valid kinds from `spechatch.project.yml`.
- **Empty `specs/` directory:** `spechatch test` reports 0 specs found and exits `0`; `spechatch roadmap sync` writes a valid empty roadmap table.
- **Invalid/missing frontmatter:** `spechatch test` reports a clear error naming the offending file without crashing with a traceback.
- **Linked test path with pytest node ID (`tests/test_x.py::test_fn`):** Dead-link check strips the `::...` suffix before checking file existence on disk.
- **Advisory vs. Strict mode:** In `mode: advisory`, `spechatch test` still prints all warnings/errors clearly; strict/advisory behavior is surfaced in the summary output.

## 5. Clarifications / Open Questions

- None — all local CLI contracts align with `spechatch.project.yml` and the blueprint.
