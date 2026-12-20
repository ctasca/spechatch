---
id: '000113'
kind: spec
title: Spec-to-Code Scope Guard and Living-Spec Drift Detection
status: done
version: 0.102.0
created: 2026-12-20 12:02
updated: 2026-12-20 13:05
tests:
  required: true
  paths:
    - tests/test_verify_and_drift.py
    - tests/test_spec_frontmatter.py
    - tests/test_config_cli.py
    - tests/test_setup_wizard.py
    - tests/test_mcp_server.py
promoted_from: NTH-0004
---

# 000113 — Spec-to-Code Scope Guard and Living-Spec Drift Detection

## 1. Intent & Problem

Architectural Decisions (`DEC-*`) already support `scope:` path globs to warn contributors when governed files are staged, and `spechatch verify --staged` detects edits to exact `files:`/`contracts:` owned by completed specs. However, specifications still lack two important guardrails for Spec-Driven Development and AI coding agents:

1. **Glob-based Living-Spec Drift & CI PR Diff Mode:** Teams cannot declare directory/glob boundaries (`scope: ["src/payments/**"]`) on a spec or run `spechatch verify --diff <base>` (e.g., `origin/develop`) in CI pull requests to catch edits to code governed by completed specs when no spec revision or new spec/bugfix/hotfix is included in the diff.
2. **AI Agent Scope-Creep Detection:** When an AI coding agent implements an active (`in_progress` / `in_review`) spec with a declared `scope:`, there is no automated check flagging silent edits to unrelated production modules outside that declared scope.

## 2. Scope & Non-Goals

### In Scope
- **Opt-In Project Config (`verify:` in `spechatch.project.yml`):** Add `VerifyConfig` (`live_spec_drift: bool = False`, `strict_scope: bool = False`) to `ProjectConfig` (`src/spechatch/config.py`). Both `living_spec_drift` and `spec_scope_creep` are **disabled by default** (`live_spec_drift: false`) unless enabled in `spechatch.project.yml` or explicitly invoked via `--spec <id>` / `--strict-scope` on the CLI. Manageable via `spechatch config set|get|show|validate verify.live_spec_drift` and `verify.strict_scope`, and configurable during `spechatch setup` wizard with an interactive opt-in prompt defaulting to **`No`** (`default=False`).
- **Optional `scope:` Frontmatter Field on Specs:** Add `scope: list[str] = Field(default_factory=list)` to `SpecFrontmatter` and `SpecRecord` (`src/spechatch/specs.py`), accepting glob patterns matching the exact `DEC-*` scope syntax (via `spechatch.decisions.scope_matches_path`).
- **Git Branch/PR Diff Mode (`--diff <base>`):** Add `get_diff_files(cwd, base)` in `src/spechatch/verify.py` using strictly three-dot merge-base diff (`git diff --name-only --diff-filter=ACMRD <base>...HEAD`, accepting any user-supplied Git ref — branch, tag, or commit SHA — with zero hardcoded branch names and no unsafe two-dot fallback) and `--diff BASE` on `spechatch verify` (plus optional `diff_base` parameter on `spechatch_verify` MCP tool; combinable with `--staged`).
- **Living-Spec Drift Detection (`living_spec_drift`):** When changed files (`--staged` or `--diff <base>`) modify paths matching a completed (`category == "complete"`) implementation-bearing spec (`kind in {"spec", "bugfix", "hotfix"}`) with `scope:` globs and no spec/epic/bugfix/hotfix file (other than `ROADMAP.md` or `constitution.md`) is modified in the same diff, emit a `living_spec_drift` finding (`error` in `strict` mode, `warning` in `advisory` mode). Suppress `living_spec_drift` for any file already covered by an active (`category == "active"`, `kind in {"spec", "bugfix", "hotfix"}`) spec's `scope:` or `files:` (multi-commit feature branch safety), and deduplicate against existing `spec_drift` when both `files:` and `scope:` match the same `(spec_id, path)`. Non-implementation kinds (`epic`, `brainstorm`, `nice-to-have`, `code-review`), standalone `DEC-*` decisions, and `open`/`closed` statuses (`draft`, `clarified`, `approved`, `deferred`, `abandoned`, `wont_fix`) are excluded.
- **Active Spec Scope-Creep Guard (`spec_scope_creep`):** Add `detect_spec_scope_creep(...)`, `--spec <id>` (optional explicit target spec), and `--strict-scope` on `spechatch verify` (and `spec_id` / `strict_scope` on `spechatch_verify` MCP tool). Automatic checks evaluate **only** active (`category == "active"`) implementation-bearing kinds (`{"spec", "bugfix", "hotfix"}`) so an `in_progress` `epic` (or `brainstorm`/`nice-to-have`/`code-review`/`DEC-*`) never causes false positives or disables child-spec checks; an `epic` is checked only when explicitly targeted via `--spec E-XXXX`. Exclude non-production housekeeping files (`specs/`, `tests/`, `docs/`, `.github/`, agent config dirs, `Makefile`, `Justfile`, `Taskfile.yml`, `Dockerfile`, `.dockerignore`, `README.md`, `CHANGELOG.md`, `.gitignore`, `.env.example`, and common lockfiles/manifests). Emit `spec_scope_creep` as a `warning` by default (`error` when `--strict-scope` is passed), with strict team-safety scoping (see Section 4).
- **Backward Compatibility, Core Skill & Docs:** Existing specs without `scope:` and existing projects with default `verify.live_spec_drift: false` continue passing with zero breaking changes; update the bundled `spechatch-driven-development` core skill (`src/spechatch/agents.py` + synced `.agents/skills/spechatch-driven-development/SKILL.md`) to mention optional `scope:` globs, `verify.live_spec_drift`, and `spechatch verify --diff <base>`; document `verify:` in `docs/project-config-reference.md`; add `--diff` / `--spec` / `--strict-scope` examples to `src/spechatch/manpage.py` and regenerate `docs/cli-reference.md`; preserve the 11 (`full`) / 5 (`core`) MCP tool count and schema character budgets.

### Out of Scope
- Modifying Incubator database schema or REST API endpoints.
- Auto-inferring `scope:` globs via LLM calls.
- Changing existing `spec_drift` behavior for `files:` and `contracts:`.

## 3. Acceptance Criteria

- [x] **AC-1:** **GIVEN** a project with `verify.live_spec_drift: true` and a completed (`done`) spec `000042` with frontmatter `scope: ["src/payments/**"]` and a diff modifying `src/payments/refund.py` without touching `000042` or any other spec/bugfix/hotfix/epic, **WHEN** `spechatch verify --diff <base>` or `spechatch verify --staged` runs, **THEN** it reports a `living_spec_drift` finding naming `src/payments/refund.py` and `000042` (`error` in `strict` mode, `warning` in `advisory` mode).
- [x] **AC-2:** **GIVEN** the same diff also revises `000042` or introduces/updates another spec, bugfix, hotfix, or epic in `specs/`, **WHEN** `spechatch verify --diff <base>` or `spechatch verify --staged` runs, **THEN** no `living_spec_drift` finding is emitted.
- [x] **AC-3:** **GIVEN** a project with `verify.live_spec_drift: true` and an active (`in_progress`) spec with `scope: ["src/payments/refund.py"]` and a diff that also edits an unrelated production module `src/auth/tokens.py`, **WHEN** `spechatch verify --diff <base>` (or `--staged`) runs, **THEN** it reports a `spec_scope_creep` `warning` listing `src/auth/tokens.py`, and when `--strict-scope` (or `verify.strict_scope: true`) is enabled, `spec_scope_creep` is elevated to `error` and causes verification to fail.
- [x] **AC-4:** **GIVEN** a project with `verify.live_spec_drift: true` and an active spec with `scope: ["src/payments/**"]` and a diff that modifies `src/payments/refund.py` plus housekeeping files (`tests/test_refund.py`, `specs/...`, `.github/...`, `Makefile`, `pyproject.toml`, `uv.lock`, `CHANGELOG.md`, `README.md`), **WHEN** `spechatch verify --diff <base> --strict-scope` runs, **THEN** no `spec_scope_creep` finding is emitted.
- [x] **AC-5:** **GIVEN** a project with default `verify.live_spec_drift: false` (off), **WHEN** `spechatch verify --staged` or `spechatch verify --diff <base>` runs without `--spec` or `--strict-scope`, **THEN** neither `living_spec_drift` nor `spec_scope_creep` runs; running `spechatch config set verify.live_spec_drift true` toggles it cleanly, and `spechatch setup` offers an opt-in prompt defaulting to `No` (`false`).
- [x] **AC-6:** **GIVEN** a multi-developer repo with `verify.live_spec_drift: true` where Alice has an active spec with `scope: ["src/payments/**"]` and Bob has an active spec without `scope:` (or Bob commits code in Commit 2 after committing his active scoped spec in Commit 1), **WHEN** `spechatch verify --staged` or `spechatch verify --diff <base>` runs without `--spec`, **THEN** neither false-positive `spec_scope_creep` nor false-positive `living_spec_drift` is emitted, and passing `--spec <id>` explicitly scopes the check to that spec.
- [x] **AC-7:** **GIVEN** non-implementation or non-active/non-complete artifacts (`epic`, `brainstorm`, `nice-to-have`, `code-review`, standalone `DEC-*`, or `wont_fix`/`deferred`/`abandoned`/`draft` specs), **WHEN** `spechatch verify --staged` or `spechatch verify --diff <base>` runs without explicit `--spec`, **THEN** they never emit `living_spec_drift` or `spec_scope_creep`, and an `in_progress` `epic` without `scope:` does not disable `spec_scope_creep` for its scoped child specs.
- [x] **AC-8:** **GIVEN** existing specs without a `scope:` field, **WHEN** `spechatch verify` runs (with or without `--staged`, `--diff`, `--spec`, or `--strict-scope`), **THEN** existing verification passes with zero breaking regressions, and `spechatch_verify` MCP tool accepts `diff_base`, `spec_id`, and `strict_scope` while staying within the 11 (`full`) / 5 (`core`) tool count and character budgets.

## 4. Edge Cases, Empty States & Error Handling

- **Invalid `--diff <base>` ref or non-Git directory:** `get_diff_files()` strictly runs three-dot `git diff --name-only --diff-filter=ACMRD <base>...HEAD` (never falling back to two-dot diff that could include unrelated upstream commits) and raises `VerifyError` with a clear stderr message and non-zero exit code (`1`).
- **Team-safe parallel active specs:**
  1. If `--spec <id>` is explicitly passed, evaluate `spec_scope_creep` strictly against that spec's `scope:` (if it has none, emit 0 findings).
  2. Otherwise, if the diff touches one or more active specs under `specs/`, evaluate strictly against those touched active specs (skipping if any touched active spec has no `scope:`).
  3. Otherwise (no spec files in diff and no `--spec`), evaluate against the union of active specs' `scope:` **only** when every active spec on disk declares `scope:`; if any active spec on disk has no `scope:`, skip `spec_scope_creep` to avoid false positives against unscoped teammate work.
- **Multi-commit feature branches:** If an active (`category == "active"`) spec on disk already declares a `scope:` or `files:` matching a changed file, suppress `living_spec_drift` for that file even when the spec was committed in an earlier commit on the branch.
- **Overlap between `files:` and `scope:` on a completed spec:** If a completed spec declares both `files: ["src/a.py"]` and `scope: ["src/**"]`, `spec_drift` and `living_spec_drift` deduplicate on `(spec_id, path)` so only one finding is emitted per `(spec_id, path)`.
- **Windows paths:** All Git diff paths and `scope:` patterns are normalized to POSIX forward slashes (`as_posix()` / `_normalize_rel()`).
- **Empty diff:** When `--diff <base>` or `--staged` produces 0 changed files, neither `living_spec_drift` nor `spec_scope_creep` fires.

## 5. Clarifications / Open Questions

- None. Promoted from `NTH-0004` with unified `files:`/`scope:` deduplication and `--diff <base>` + `--strict-scope` CLI/MCP support.

## Origin

> Promoted from `NTH-0004` ([specs/nice-to-have/NTH-0004-spec-to-code-scope-guard-and-living-spec-drift-detection.md](specs/nice-to-have/NTH-0004-spec-to-code-scope-guard-and-living-spec-drift-detection.md)) on 2026-12-20 12:02.
