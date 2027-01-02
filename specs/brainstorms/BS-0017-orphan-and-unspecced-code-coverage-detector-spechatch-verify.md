---
id: BS-0017
kind: brainstorm
title: Orphan and Unspecced Code Coverage Detector (spechatch verify --coverage)
status: done
created: 2026-12-29 10:42
updated: 2027-01-02 09:16
tests:
  required: false
estimate: 8
promoted_to: 000159
---
# BS-0017 — Orphan and Unspecced Code Coverage Detector (`spechatch verify --coverage`)

## 1. Problem

SpecHatch's `spechatch verify --staged` / `--diff <base>` already enforces `live_spec_drift` and `strict_scope` **when an active spec declares `scope:` globs**. However, if a developer or AI coding agent edits production source files *without* creating or updating any spec (or forgets to include a modified module in the spec's `scope:`), those changes can slip through CI with zero spec attribution.

In Truth-Driven Lifecycle Engineering (TDLE), teams want a deterministic, offline answer to:
> *"Across `main..HEAD` (or staged changes), which modified source files are governed by at least one spec's `scope:`, and which files are **orphan / unspecced edits**?"*

## 2. Options Considered

1. **Option A — Opt-In `--coverage` Flag on `spechatch verify` (with `verify.coverage_ignore` Globs) (Recommended):**
   - Extend `spechatch verify` with `--coverage` (paired with `--staged` or `--diff <base>`), plus optional config in `spechatch.project.yml` (`verify.coverage: "off" | "warn" | "strict"`, `verify.coverage_ignore: list[str]`).
   - Collect changed files from the Git diff / staged index, filter out non-source / ignored globs (default ignores: `specs/**`, `docs/**`, `*.md`, `uv.lock`, `package-lock.json`, `.gitignore`, `.github/**`, `.agents/**`, `.cursor/**`), and match every remaining changed file against:
     1. Active/touched specs in the diff (`scope:` globs), and optionally
     2. All shipped specs' `scope:` globs (distinguishing **covered by this PR's spec**, **covered only by a historical spec**, and **completely orphan / unspecced**).
   - Emit a clear summary (`Coverage: 5/6 modified source files governed (83.3%), 1 orphan file`) plus structured findings (`unspecced_code_change`) with exact file paths and commit SHA in both terminal and `--json` outputs.
   - Surface in `spechatch ci summary` and `BS-0014` (`spechatch ci pr-comment`) for instant PR visibility.

2. **Option B — Repo-Wide Static Coverage Scan (All Files in Repo, Not Just Diff):**
   - Scan every tracked source file in the entire repository against all historical specs' `scope:`.
   - *Trade-off:* Useful as an optional `--all` mode for brownfield audits (pairs well with `spechatch hatch`), but noisy on mature repos where older specs didn't declare `scope:`. Diff-scoped (`--diff` / `--staged`) is immediately actionable on every PR.

3. **Option C — Enforce Coverage Unconditionally in `strict` Mode:**
   - Fail `spechatch verify` whenever any file lacks a `scope:` match.
   - *Rejected:* Would break existing repos and legitimate chore/dependency/CI PRs; must be opt-in (`warn` by default when enabled, or `strict` when teams explicitly choose it).

## 3. Recommendation

Pursue **Option A** (with optional `--all` repo-wide audit mode later):
- Reuses existing `scope_matches_path()` and Git diff collection in `src/spechatch/verify.py` — 100% offline, deterministic, and zero new dependencies.
- Gives teams a concrete TDLE metric (`% of PR source files backed by a spec`) without blocking chore or dependency PRs unless opted into `strict`.

## 4. Open Questions

- Should a file count as "covered" only if matched by a spec **touched or referenced in the same diff/PR**, or also if matched by any historical `done` spec's `scope:`? (Likely report both: `covered_by_pr_spec`, `covered_by_historical_spec`, and `orphan`.)
- What default `verify.coverage_ignore` patterns make sense across polyglot repos (Python, JS/TS, Go, Rust, PHP)?
- Should `spechatch verify --coverage` allow an inline PR/commit opt-out (e.g. `chore(deps):` or `--allow-orphan`) for Dependabot / formatting PRs?
- Should `spechatch_verify` MCP tool expose `coverage: bool = False` (keeping within the 11-tool / 18,500-char MCP budget)?

> Promoted to `000159` ([specs/000159-orphan-and-unspecced-code-coverage-detector-spechatch-verify/specification.md](specs/000159-orphan-and-unspecced-code-coverage-detector-spechatch-verify/specification.md)) on 2027-01-02 09:16.
