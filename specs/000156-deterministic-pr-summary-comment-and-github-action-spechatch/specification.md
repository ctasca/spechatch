---
id: '000156'
kind: spec
title: Deterministic PR Summary Comment and GitHub Action (spechatch ci pr-comment)
status: done
version: 0.140.0
created: 2027-01-01 10:39
updated: '2027-01-01 10:57'
scope:
  - src/spechatch/ci_init.py
  - src/spechatch/ci_pr_comment.py
  - src/spechatch/cli/_parsers_workflow.py
  - src/spechatch/cli/quality.py
  - docs/cli-reference.md
  - tests/test_ci_pr_comment.py
  - tests/test_ci_init_and_summary.py
tests:
  required: true
  paths:
    - tests/test_ci_pr_comment.py
    - tests/test_ci_init_and_summary.py
promoted_from: BS-0014
---
# 000156 — Deterministic PR Summary Comment and GitHub Action (`spechatch ci pr-comment`)

## 1. Intent & Problem

SpecHatch already generates rich verification and governance data in CI (`spechatch verify --diff <base> --lint-tests`, `spechatch security audit`, active `DEC-*` decisions, and `LL-*` lessons), but in GitHub Pull Requests that information is either buried inside the Actions tab or limited to the minimal `spechatch ci summary` output.

Reviewers opening a PR on GitHub cannot see at a glance:
- The overall verification verdict (`PASS` / `WARN` / `FAIL`) tied to the exact `HEAD` commit SHA.
- Which specs (`000156`, `BUG-0022`, etc.), Fibonacci estimates (`Points`), and Acceptance Criteria (`done/total`) the PR covers.
- Structured `verify --diff <base> --lint-tests` findings (including `expected` vs `current` drift details) in a clean collapsible block.
- Which active Architectural Decisions (`DEC-*`) and Lessons Learned (`LL-*`) govern the files touched by the PR.
- Optional `spechatch security audit` finding counts and details.

Additionally, the existing `spechatch ci init` workflow step posts comments via `actions/github-script` without graceful degradation on fork PRs where `pull-requests: write` is unavailable, causing fork PRs to fail with `403 Resource not accessible by integration`.

Providing a dedicated, 100% offline, deterministic `spechatch ci pr-comment` renderer paired with a fork-safe sticky-comment workflow in `spechatch ci init` gives PR reviewers instant governance signal with zero LLM calls and creates clean, organic visibility for SpecHatch on GitHub repositories.

## 2. Scope & Non-Goals

### In Scope
- New offline CLI subcommand `spechatch ci pr-comment` supporting:
  - `--diff <base>` (alias `--base <base>`) to compute changed files against a Git base ref (merge-base diff).
  - `--lint-tests` to enable test-file linting during verification.
  - `--include-security` (opt-in) to run `run_security_audit()` and include security audit summary & collapsible findings.
  - `--no-roadmap` to skip `specs/ROADMAP.md` drift checks.
  - `--no-footer` to suppress the subtle attribution footer (`Verified by [SpecHatch](https://spechatch.dev) vX.Y.Z`).
  - `--json` (structured Pydantic JSON report) vs default GitHub-Flavored Markdown output.
  - `-o` / `--output <path>` to write the rendered comment to a file (with UTF-8 LF newlines).
- New typed module `src/spechatch/ci_pr_comment.py` with Pydantic models (`PRCommentReport`, `PRCommentSpecRow`, `PRCommentDecisionRow`, `PRCommentLessonRow`, `PRCommentSecuritySummary`), builder `build_pr_comment_report()`, and deterministic Markdown renderer `render_pr_comment_markdown()`.
- Sticky HTML marker `<!-- spechatch:pr-comment -->` as the first line of the Markdown output so CI updates a single comment in place.
- Update `spechatch ci init` (`render_github_verify_workflow` in `src/spechatch/ci_init.py`) to:
  - Invoke `uvx spechatch ci pr-comment --diff "origin/$BASE_REF" --lint-tests --include-security -o spechatch-pr-comment.md` on PRs (and without `--diff` on pushes).
  - Update the sticky comment step to match `<!-- spechatch:pr-comment -->` and degrade gracefully on fork PRs (detecting read-only / `403` permission errors, writing the rendered Markdown to `$GITHUB_STEP_SUMMARY` instead of failing CI).
- Preserve full backward compatibility for existing `spechatch ci summary` CLI command and `PR_COMMENT_MARKER` export in `src/spechatch/ci_init.py`.
- Update `docs/cli-reference.md` to document `spechatch ci pr-comment` and its flags.

### Out of Scope
- Built-in `--post` HTTP client in the Python CLI (core CLI stays 100% offline with zero GitHub REST client code; posting is handled by the generated GitHub Actions workflow step).
- Standalone GitHub Marketplace Action repository (`ctasca/spechatch-action`).
- GitLab CI Merge Request note templates (`--provider gitlab`) — deferred to a follow-up spec.
- Any new MCP tool (preserves the 11-tool `full` / 5-tool `core` MCP surface budget).

## 3. Acceptance Criteria

- [x] **AC-1:** **GIVEN** a Git repository with touched specs (including Fibonacci `estimate` points and `AC-*` checkboxes), active `DEC-*` decisions, and active `LL-*` lessons matching changed files against `<base>`, **WHEN** `spechatch ci pr-comment --diff <base>` runs, **THEN** it exits `0` when verification passes (or `1` when verification fails) and outputs deterministic GitHub-Flavored Markdown starting with `<!-- spechatch:pr-comment -->`, including the verdict badge (`PASS` / `WARN` / `FAIL`), exact `HEAD` commit SHA, touched specs table (`ID`, `Kind`, `Title`, `Status`, `Points`, `ACs`), verification finding summary, governed `DEC-*` decisions, governed `LL-*` lessons, and the default `Verified by [SpecHatch](https://spechatch.dev) v<version>` footer.
- [x] **AC-2:** **GIVEN** a repository with verification errors or warnings (including structured `expected` / `current` drift fields), **WHEN** `spechatch ci pr-comment --diff <base> --lint-tests` runs, **THEN** findings are summarized by error/warning counts and detailed inside a collapsible `<details>` block without truncating finding codes, spec IDs, or `expected`/`current` metadata.
- [x] **AC-3:** **GIVEN** the `--include-security` flag is passed to `spechatch ci pr-comment`, **WHEN** `run_security_audit()` runs offline, **THEN** the rendered Markdown and `--json` output include a Security Audit section with pass/fail status, error/warning counts, and collapsible findings (redacted via existing security audit masking), and the command exits `1` if security audit reports errors; when `--include-security` is omitted, `run_security_audit()` is not executed and no security section is rendered.
- [x] **AC-4:** **GIVEN** `--no-footer`, `--json`, or `-o <path>` flags on `spechatch ci pr-comment`, **WHEN** the command executes, **THEN** `--no-footer` omits the SpecHatch attribution footer, `--json` emits valid JSON matching `PRCommentReport`, and `-o <path>` writes the exact rendered output to `<path>` (creating parent directories if needed) without printing duplicate output to stdout.
- [x] **AC-5:** **GIVEN** `spechatch ci init` is invoked (with default PR comment enabled), **WHEN** the GitHub Actions workflow is rendered, **THEN** it invokes `uvx spechatch ci pr-comment` with `--lint-tests --include-security`, uses `<!-- spechatch:pr-comment -->` for in-place sticky comment updates, and handles fork PRs gracefully by falling back to `$GITHUB_STEP_SUMMARY` on permission errors (`403` / fork context) without failing the workflow step.
- [x] **AC-6:** **GIVEN** existing callers of `spechatch ci summary` and `spechatch.ci_init.PR_COMMENT_MARKER`, **WHEN** `spechatch ci summary` or existing `tests/test_ci_init_and_summary.py` runs, **THEN** backward compatibility is preserved with zero breaking changes and all tests pass.

## 4. Edge Cases, Empty States & Error Handling

- **No changed files / no `--diff` base ref:** Falls back to listing active (non-closed) specs, omits the governed-file `DEC-*`/`LL-*` sections if no files were diffed (showing `0 changed file(s)`), and still runs repo-wide `verify_repository()`.
- **Invalid or unreachable `--diff <base>` ref:** Propagates `VerifyError` cleanly to stderr and exits `1` rather than silently reporting `0` changed files on a typoed ref (or falls back gracefully when not in a Git repo).
- **Zero touched specs, zero decisions, zero lessons, zero findings:** Renders a compact, clean `PASS` comment with explicit empty-state messaging (`No specs touched in this diff`) and omits empty collapsible `<details>` blocks so PR comments stay noise-free.
- **Warnings-only (`passed=True` with `warning` findings):** Displays verdict **`WARN`** (while still exiting `0` because `passed=True` in `verify_repository`) so reviewers notice warnings without blocking merge unnecessarily.
- **Specs without Fibonacci `estimate`:** Displays `—` in the `Points` column; if `task_points_total` is present without frontmatter `estimate`, falls back to `task_points_total` or `—`.
- **Cross-platform paths & encoding:** All repo-relative paths are normalized to POSIX (`as_posix()`), and `-o` writes UTF-8 with `\n` line endings on Windows, macOS, and Linux.
- **Markdown escaping:** Spec titles, decision choices, and lesson titles containing `|` or newlines are sanitized before insertion into Markdown tables so table layout never breaks.

## 5. Clarifications / Open Questions

All open questions from `BS-0014` were resolved with the user prior to drafting:
1. **GitHub posting:** Offline-first CLI (`stdout` / `-o <path>`) + fork-safe `actions/github-script` sticky-comment step in `spechatch ci init` (no GitHub HTTP client in core CLI).
2. **Security audit:** Opt-in via `--include-security` on `spechatch ci pr-comment` (wired into `spechatch ci init` workflow).
3. **Attribution footer:** Included by default (`Verified by [SpecHatch](https://spechatch.dev) vX.Y.Z`), suppressible via `--no-footer`.
4. **CI provider scope:** GitHub Actions only for `000156`.

## Origin

> Promoted from `BS-0014` ([specs/brainstorms/BS-0014-deterministic-pr-summary-comment-and-github-action-spechatch.md](specs/brainstorms/BS-0014-deterministic-pr-summary-comment-and-github-action-spechatch.md)) on 2027-01-01 10:39.
