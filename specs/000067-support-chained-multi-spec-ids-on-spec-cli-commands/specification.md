---
id: '000067'
kind: spec
title: Support chained multi-spec IDs on spec CLI commands
status: done
version: 0.63.0
authors:
- ctasca
created: '2026-12-07 12:38'
updated: '2026-12-07 13:06'
files:
  - src/spechatch/cli.py
  - src/spechatch/inspect_specs.py
  - src/spechatch/completion.py
  - src/spechatch/manpage.py
  - docs/cli-reference.md
tests:
  required: true
  files:
    - tests/test_multi_spec_cli.py
    - tests/test_completion.py
---

# 000067 — Support Chained Multi-Spec IDs on Spec CLI Commands

## 1. Problem Statement

Today, spec-targeted CLI commands (`step`, `clarify`, `inspect`, `claim`, `approve`) accept only a single `spec_id`. When working across multiple specs in an epic or batch-checking several specs before a release, both humans and AI agents must loop commands one spec at a time.

## 2. Scope & Behavior

Extend the following spec-targeted CLI commands to accept **multiple chained spec IDs** — supporting both **space-separated** (`000001 000002 BUG-0001`) and **comma-separated** (`000001,000002`) notation (deduplicated while preserving order):

| Command | New Signature | Notes |
| :--- | :--- | :--- |
| `spechatch step` | `spec_id [spec_id ...]` (`nargs="+"`) | Reports `tasks.md` progress (and optional remote sync) for each spec in order. |
| `spechatch clarify` | `spec_id [spec_id ...]` (`nargs="+"`) | Audits (and optionally `--mark-clarified`) each spec in order. Rejects `--interactive` or `--answer` when > 1 spec ID is passed. |
| `spechatch inspect` | `[spec_id ...]` (`nargs="*"`) | Inspects all specs when omitted, or filters strictly to the requested spec ID(s). Errors if any requested spec ID is not found. |
| `spechatch claim` | `spec_id [spec_id ...]` (`nargs="+"`) | Acquires, renews, or `--release`s leases for each spec in order. |
| `spechatch approve` | `spec_id [spec_id ...]` (`nargs="+"`) | Records the human checkpoint approval (`--phase`) for each spec in order. |

### Design Invariants & Backwards Compatibility

1. **Zero breaking changes for single-ID calls:** When exactly 1 spec ID is passed, stdout/stderr and `--json` output remain 100% identical to existing behavior.
2. **Space + comma expansion (`_expand_spec_ids`):** `["000001,000002", "000002", "000003"]` normalizes to `["000001", "000002", "000003"]`.
3. **Continue-on-error with aggregate exit code:** When > 1 spec ID is passed, every spec is evaluated so the user sees all results in one pass, and the command exits `1` if any spec failed (e.g., missing ID, blocking ambiguities, or remote error) or `0` if all succeeded.
4. **Multi-spec JSON output:**
   - `inspect` returns the standard `InspectReport` JSON aggregated across the requested spec IDs (`specs_inspected == len(spec_ids)`).
   - `clarify --json` with > 1 spec ID returns `{"count": N, "passed": bool, "specs": [<single-spec report>, ...]}`.
5. **Interactive guard on `clarify`:** Passing `--interactive` or `--answer` with > 1 spec ID exits `1` with a clear error message on `stderr` rather than mixing marker numbers across specs.

## 3. Acceptance Criteria

- [x] **AC-1:** **GIVEN** two or more specs in a repository, **WHEN** the user runs `spechatch step 000001 000002` or `spechatch step 000001,000002`, **THEN** `tasks.md` progress is reported for each spec in order and the command exits `0` (or `1` if any ID is missing while still reporting valid IDs).
- [x] **AC-2:** **GIVEN** multiple specs, **WHEN** the user runs `spechatch clarify 000001 000002 --mark-clarified` (and `--json`), **THEN** each spec is audited/transitioned cleanly, `--json` returns the aggregate `{"count", "passed", "specs"}` envelope for > 1 spec (while preserving the single-spec JSON object for 1 spec), and passing `--interactive` or `--answer` with > 1 spec exits `1`.
- [x] **AC-3:** **GIVEN** multiple specs, **WHEN** the user runs `spechatch inspect 000001 000002 --json`, **THEN** `specs_inspected` equals `2` and only those two specs are inspected; passing an unknown ID exits `1`.
- [x] **AC-4:** **GIVEN** a running/bridged Incubator, **WHEN** the user runs `spechatch claim 000001 000002`, `spechatch claim 000001 000002 --release`, and `spechatch approve 000001 000002 --phase clarify`, **THEN** all chained specs are claimed, released, and approved in order with exit code `0`.
- [x] **AC-5:** **GIVEN** updated manpage docs and `docs/cli-reference.md`, **WHEN** `make check` and `spechatch verify` run, **THEN** all checks and existing single-spec tests pass with 0 issues.
- [x] **AC-6:** **GIVEN** generated shell completion scripts (`zsh`, `bash`, `fish`, `powershell`), **WHEN** completing arguments for chained multi-spec commands (`step`, `clarify`, `inspect`, `claim`, `approve`), **THEN** Tab-completion continues suggesting spec IDs for subsequent positional arguments unless the current word starts with `-` (in which case flags are suggested), while single-ID commands (`promote`, `revise`) keep single-positional completion.

## 4. Out of Scope

- Multi-spec `revise` (revision summaries and Change Deltas are inherently specific to one spec) or `promote` (each promotion specifies a target `--title` / `--epic` / `--version`).
- Wildcard/glob spec ID matching (e.g. `0000*`).
