---
id: HF-0011
kind: hotfix
title: Require SemVer version suffix in commit and merge messages
status: done
version: 0.79.1
created: 2026-12-14 14:50
updated: 2026-12-14 14:50
tests:
  required: true
  paths:
    - tests/test_agents_sync.py
---

# HF-0011 — Require SemVer version suffix in commit and merge messages

## 1. Incident Summary & Impact

After commit `1d88905`, commit subjects and `--no-ff` merge commit messages on `develop` stopped
including the bumped SemVer version suffix (e.g. `(spec 000085, v0.77.2)` and
`Merge feature/... into develop (v0.77.2)`). Because that convention was not codified in
`.agents/rules/always-bump-version-before-commit.md`, agents drifted after context compaction,
making `git log --oneline` harder to correlate with PyPI releases and roadmap versions.

## 2. Root Cause & Immediate Fix

`.agents/rules/always-bump-version-before-commit.md` enforced bumping and staging version manifests
(`pyproject.toml`, `uv.lock`, `README.md`), but did not require appending `(v<new_version>)` to
commit and merge subjects.

Add an explicit rule to `.agents/rules/always-bump-version-before-commit.md` requiring:
- Every versioned commit subject to end with `(<spec_id>, v<new_version>)` (or `(v<new_version>)` for non-spec chores).
- Every `--no-ff` merge commit message into `develop` to end with `(v<new_version>)` (e.g. `Merge <branch> into develop (v0.79.1)`).

Mirror the updated rule to `.cursor/rules/always-bump-version-before-commit.mdc` via `spechatch rules sync`.

## 3. Verification & Regression Test

- [x] **AC-1:** **GIVEN** `.agents/rules/always-bump-version-before-commit.md`, **WHEN** an AI agent or contributor reads the rule, **THEN** it explicitly requires appending `(v<new_version>)` (or `(<id>, v<new_version>)`) to commit subjects and `(v<new_version>)` to `--no-ff` merge commit messages.
- [x] **AC-2:** **GIVEN** `.cursor/rules/always-bump-version-before-commit.mdc`, **WHEN** `spechatch rules sync` executes, **THEN** the Cursor mirror matches `.agents/rules/always-bump-version-before-commit.md` verbatim.
- [x] **AC-3:** **GIVEN** the updated repository, **WHEN** `make check` and `spechatch verify` execute, **THEN** all checks pass with zero errors and the `HF-0011` commit & merge messages themselves include `(HF-0011, v0.79.1)` / `(v0.79.1)`.
