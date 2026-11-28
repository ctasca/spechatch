---
id: '000009'
kind: spec
title: Staged Verification and Spec-Implementation Drift Guard
status: done
epic_id: E-0002
depends_on:
- '000008'
version: 0.10.0
authors:
- carlo.tasca
created: 2026-11-28 10:30
updated: 2026-11-28 10:33
tests:
  required: true
  pytest:
  - tests/test_verify_and_drift.py
---

# 000009 — Staged Verification and Spec-Implementation Drift Guard

## 1. Intent & Problem

Spec `000008` installed a `.git/hooks/pre-commit` shim that invokes `spechatch verify --staged`, yet `spechatch verify` does not exist yet. Without a unified pre-commit and CI verification gate, teams cannot catch silent spec-to-implementation drift (editing code owned by a shipped `done` spec without revising the spec), roadmap drift, dead test links, or zero-test runner executions automatically at commit time — nor adopt SDD gradually via `mode: advisory | strict`.

## 2. Scope & Non-Goals

### In Scope
- **Spec Ownership Declarations (`src/spechatch/specs.py`):**
  - Parse optional `files:` and `contracts:` string lists from spec frontmatter into `SpecRecord` (supporting exact repo-relative paths and glob patterns via `fnmatch`).
- **Non-Empty JUnit Execution Gate (`src/spechatch/runner.py`):**
  - When `run_linked=True` executes a runner that writes `{report}` JUnit XML, parse the XML report and fail with `zero_tests_executed` if `executed_count == 0`.
- **Staged Verification & Drift Engine (`src/spechatch/verify.py`):**
  - Validate specs (`validate_specs`), check roadmap drift (`diff_roadmap`, optional `--no-roadmap`), and inspect staged files (`git diff --cached --name-only --diff-filter=ACMRD` when `--staged` is passed).
  - **Spec-Implementation Drift Guard:** Flag any staged non-spec file matching `files:` or `contracts:` of a `complete` spec when the staged changeset does not also modify that spec or any other spec under `paths.specs_dir`.
  - **Graduated Strictness (`mode: advisory | strict`):** Fail with exit code `1` in `strict` mode when findings exist; emit warnings and exit `0` in `advisory` mode.
- **CLI Subcommand (`src/spechatch/cli.py`):**
  - `spechatch verify [--staged] [--run-linked] [--no-roadmap] [--json]`.

### Out of Scope
- CI JUnit ingestion endpoint & live `health: regressed` tracking in the incubator DB (Spec `000010`).
- Remote approval/content_hash verification against the incubator (handled via `spechatch approve` / Phase 4 CI integration).

## 3. Acceptance Criteria (EARS)

- [x] **AC-1:** WHEN a user runs `spechatch verify` on a valid repository in `strict` mode, THE SYSTEM SHALL validate all specs and check `specs/ROADMAP.md` drift and exit `0` when zero issues exist.
- [x] **AC-2:** WHEN a `complete` spec declares `files:` or `contracts:` patterns and `spechatch verify --staged` detects staged edits to a matching file without any staged spec update, THE SYSTEM SHALL report a `spec_drift` finding naming the owning spec ID and file path.
- [x] **AC-3:** WHEN a `spec_drift` or validation finding occurs while `mode: advisory` is configured in `spechatch.project.yml`, THE SYSTEM SHALL print warnings and exit `0`; WHEN `mode: strict` is configured, THE SYSTEM SHALL exit `1`.
- [x] **AC-4:** WHEN a staged changeset modifies both a file owned by a `complete` spec AND a spec file under `paths.specs_dir` (e.g. a revised or new spec), THE SYSTEM SHALL NOT report `spec_drift` for that file.
- [x] **AC-5:** WHEN `spechatch verify --run-linked` (or `spechatch test --run-linked`) runs a configured runner whose JUnit XML report records `0` executed tests, THE SYSTEM SHALL report a `zero_tests_executed` failure.
- [x] **AC-6:** WHEN `--json` is passed to `spechatch verify`, THE SYSTEM SHALL output a machine-readable JSON report containing `passed`, `mode`, `staged_files`, and `findings`.

## 4. Edge Cases, Empty States & Error Handling

- **No staged files (`--staged` on clean index):** Skip drift check cleanly; still validate specs and roadmap.
- **Not a Git repository with `--staged`:** Exit `1` with a clear error (`Failed to inspect staged Git files`).
- **Missing `files:` / `contracts:` in frontmatter:** Default to empty lists (no drift false positives).
- **Windows/POSIX path separators:** Normalize staged paths and patterns to forward slashes (`/`) before `fnmatch` matching.
- **Runner without `{report}` JUnit file:** Fall back cleanly to process exit code without crashing.

## 5. Clarifications / Open Questions

- None. All contracts align with `specs/constitution.md`, `specs/epics/E-0002-.../EPIC.md`, and `spechatch install-hooks` (`spechatch verify --staged`).
