---
id: '000155'
kind: spec
title: Structured Expected vs Current Drift Output with Commit SHA and Historical
  Version vs Live Invariants
status: done
version: 0.139.0
created: 2026-12-30 10:33
updated: '2026-12-30 10:46'
tests:
  required: true
  files:
  - tests/test_structured_drift_and_invariants.py
scope:
- src/spechatch/verify.py
- src/spechatch/cli/quality.py
- src/spechatch/specs.py
- src/spechatch/roadmap.py
- src/spechatch/understand.py
promoted_from: BS-0011
---
# 000155 — Structured Expected vs Current Drift Output with Commit SHA and Historical Version vs Live Invariants

## 1. Intent & Problem

Independent external audit feedback on spec `000112` identified two auditability and semantic gaps in SpecHatch:

1. **Unstructured Drift Output:** `spechatch verify` drift findings (`roadmap_drift`, `changelog_drift`, `upstream_needs_revalidation`, `spec_drift`, `living_spec_drift`, `agent_compiler_drift`) emit prose messages without structured `expected`, `current`, or Git `commit` SHA fields. Reviewers and CI logs must inspect files manually to determine what differed and at which exact commit the check ran.
2. **Historical `version:` vs. Live Invariants:** Every shipped spec records `version: <semver>` in frontmatter (the historical release when it was first implemented), yet many shipped specs represent continuously enforced **live invariants** (e.g., MCP surface budgets, `README.md` constraints, security policies). Without an explicit marker and clear labeling, auditors can mistake older `version:` values for point-in-time historical snapshots rather than active contracts.

## 2. Scope & Non-Goals

### In Scope
- Extend `VerifyReport` in `src/spechatch/verify.py` with `commit: str | None = None` recording the evaluated repository `HEAD` short SHA (or `None` outside a Git repo).
- Extend `VerifyFinding` in `src/spechatch/verify.py` with optional typed fields: `expected: str | None = None`, `current: str | None = None`, and `commit: str | None = None`.
- Populate `expected`, `current`, and (where a specific source file caused the drift) `commit` for drift findings:
  - `roadmap_drift`: `expected` = short SHA-256 of rendered roadmap, `current` = short SHA-256 of on-disk `specs/ROADMAP.md` (plus diff line count), `commit` = `None` (omission drift; report-level `HEAD` applies).
  - `changelog_drift`: `expected` = short SHA-256 of rendered changelog, `current` = short SHA-256 of on-disk `CHANGELOG.md`, `commit` = `None`.
  - `upstream_needs_revalidation`: `expected` = recorded upstream hash(es), `current` = current upstream hash(es), `commit` = last commit touching the changed upstream spec file (or `"uncommitted"` if dirty, `None` outside Git).
  - `spec_drift` / `living_spec_drift`: `expected` = `"spec revision or new spec in diff"`, `current` = `"changed '<path>' without spec update"`, `commit` = `None`.
  - `agent_compiler_drift`: `expected` = short SHA-256 of compiled target, `current` = short SHA-256 of on-disk target (or `"missing"`), `commit` = `None`.
- Update `spechatch verify` terminal output (`src/spechatch/cli/quality.py`) to include the evaluated `commit` in the summary line (when in a Git repo) and render a compact indented detail line (`expected=... | current=... | commit=...`) beneath findings that carry structured drift metadata. JSON output (`--json`) and MCP `spechatch_verify` automatically expose the new fields.
- Add optional, backward-compatible `invariant: bool = False` to `SpecFrontmatter` and `SpecRecord` (`src/spechatch/specs.py`).
- Surface `invariant` in `specs/ROADMAP.md` (`src/spechatch/roadmap.py`) via a subtle `· live invariant` badge on specs with `invariant: true` and a concise legend note clarifying that `version` is the historical release when a spec was shipped.
- Surface `invariant` and clearly label `version` as the historical release (`shipped_in=v<ver>` / `Shipped in v<ver> · Live Invariant`) in `spechatch understand` (`src/spechatch/understand.py`, across `text`, `markdown`, and `json` outputs).

### Out of Scope
- Renaming the `version:` frontmatter key (breaking change across existing specs and Incubator DB).
- Adding a manifest/README badge consistency check to `spechatch verify` (tracked separately under `CR-0002` / `DEC-0002`).
- Changing the MCP tool count or tool parameter schemas (zero impact on MCP surface budget).
- Incubator database schema migrations or Live Spec Board UI changes.

## 3. Acceptance Criteria

- [x] **AC-1:** **GIVEN** a Git repository where `specs/ROADMAP.md` is out of sync with specs on disk, **WHEN** `spechatch verify` (and `spechatch verify --json`) runs, **THEN** `VerifyReport.commit` equals the short `HEAD` SHA, the `roadmap_drift` finding populates non-empty `expected` and `current` hashes with `commit=None`, and terminal output prints the evaluated `commit` in the summary plus an indented `expected=... | current=...` detail line.
- [x] **AC-2:** **GIVEN** a Git repository where a downstream spec has a stale `upstream_hashes` entry relative to an upstream spec, **WHEN** `spechatch verify` runs, **THEN** the `upstream_needs_revalidation` finding populates `expected` (recorded hash), `current` (live upstream hash), and `commit` (last commit touching the changed upstream spec file, or `"uncommitted"` if modified in the working tree).
- [x] **AC-3:** **GIVEN** a repository with `spec_drift` or `living_spec_drift` on a staged/changed file, **WHEN** `spechatch verify` runs, **THEN** the finding populates structured `expected` and `current` values with `commit=None` (relying on report-level `HEAD` commit).
- [x] **AC-4:** **GIVEN** a non-Git directory (no `.git`), **WHEN** `spechatch verify` runs, **THEN** verification succeeds cleanly without raising `VerifyError`, setting `VerifyReport.commit` and finding `commit` to `None`.
- [x] **AC-5:** **GIVEN** a spec with `invariant: true` in YAML frontmatter alongside `version: 0.101.1`, **WHEN** `discover_specs()` parses it, **THEN** `SpecRecord.invariant` is `True` (while existing specs omitting `invariant` default to `False` with zero validation errors).
- [x] **AC-6:** **GIVEN** a repo containing a spec with `invariant: true` and `version: 0.101.1`, **WHEN** `spechatch roadmap sync` and `spechatch understand <id>` (in `technical`, `non-technical`, and `json` modes) run, **THEN** `specs/ROADMAP.md` renders a `live invariant` badge and clarifies `version` as the historical release, and `spechatch understand` exposes `invariant: true` in JSON and distinguishes the historical shipped version from the live invariant in text/markdown output.

## 4. Edge Cases, Empty States & Error Handling

- **Non-Git directories or detached HEAD / unborn branch (no commits yet):** `git rev-parse --short HEAD` returns non-zero; helper MUST fail-open and return `None` without crashing `verify_repository()`.
- **Dirty working tree on a drifted upstream file:** If `git status --porcelain -- <path>` reports uncommitted modifications on the upstream spec file, finding `commit` reports `"uncommitted"` rather than blaming the prior commit.
- **Missing on-disk roadmap/changelog/compiled agent file:** `current` reports `"missing"` while `expected` reports the short SHA-256 of the expected generated content.
- **Non-boolean `invariant:` value in frontmatter:** `SpecFrontmatter` rejects non-boolean values (e.g., strings/dicts) via strict Pydantic validation so typos fail fast.
- **Backward compatibility:** Existing specs without `invariant:` continue to parse with `invariant=False`; existing `VerifyFinding` callers constructing findings without `expected`/`current`/`commit` continue to work unchanged.

## 5. Clarifications / Open Questions

- Resolved (human approved):
  1. Separate commit roles — `VerifyReport.commit` reports `HEAD` SHA; `VerifyFinding.commit` reports the last-touching commit only for source-file drift (`upstream_needs_revalidation`), remaining `None` for omission drift (`roadmap_drift`, `changelog_drift`, `spec_drift`, `living_spec_drift`, `agent_compiler_drift`).
  2. Terminal detail line uses a compact indented line (`       expected=... | current=...`).
  3. Frontmatter marker uses optional boolean `invariant: bool = False` (omitted by default).
  4. Manifest/README badge drift check remains out of scope for `000155` (covered by `CR-0002` / `DEC-0002`).

## Origin

> Promoted from `BS-0011` ([specs/brainstorms/BS-0011-structured-expected-vs-current-drift-output-with-commit-sha.md](specs/brainstorms/BS-0011-structured-expected-vs-current-drift-output-with-commit-sha.md)) on 2026-12-30 10:33.
