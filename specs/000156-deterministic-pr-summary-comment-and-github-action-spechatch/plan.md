# 000156 — Technical Plan

## 1. Architecture & Modules

### New Module: `src/spechatch/ci_pr_comment.py`
Encapsulates deterministic PR comment data collection and rendering so `ci_init.py` stays focused on workflow scaffolding and legacy `ci summary`:
- **Constant:** `STICKY_PR_COMMENT_MARKER = "<!-- spechatch:pr-comment -->"`
- **Builder:** `build_pr_comment_report(config, cwd, *, diff_base=None, check_roadmap=True, lint_tests=None, include_security=False, locale=None) -> PRCommentReport`
  1. Resolves changed files via `get_changed_files_since(cwd, diff_base)` when `diff_base` is provided (and validates the ref via `verify_repository(..., diff_base=diff_base, ...)` so invalid refs surface `VerifyError` cleanly).
  2. Runs `verify_repository(config, cwd, staged=False, diff_base=diff_base, run_linked=False, check_roadmap=check_roadmap, lint_tests=lint_tests, locale=locale)` to obtain `VerifyReport` (including `commit`, `passed`, `specs_checked`, `findings`).
  3. Discovers specs (`discover_specs`) and selects touched specs via `_select_touched_specs(...)`, enriching each row with `estimate` / `task_points_total`, `ac_done`, and `ac_total` (`count_acceptance_criteria`).
  4. When `changed_files` is non-empty:
     - Collects active architectural decisions (`collect_decisions(config, cwd, status="active")`) and matches those whose `scope` matches any changed file via `scope_matches_path(entry.decision.scope, path, match_empty=False)` — recording `matched_files` per decision.
     - Collects active lessons (`collect_lessons(config, cwd, status="active")`) and matches via `match_lessons_for_files(active_lessons, changed_files)`.
  5. When `include_security=True`: calls `run_security_audit(config, cwd)` and captures `PRCommentSecuritySummary` (`passed`, `error_count`, `warning_count`, `findings`).
  6. Computes overall `verdict`: `"FAIL"` if `not verify_passed or (security and not security.passed)`, `"WARN"` if passed with any warning findings (verify or security), else `"PASS"`.
- **Renderer:** `render_pr_comment_markdown(report: PRCommentReport, *, include_footer: bool = True) -> str`
  - Line 1: `<!-- spechatch:pr-comment -->`
  - Header with verdict badge (`✅ PASS` / `⚠️ WARN` / `❌ FAIL`), project name, mode, exact `HEAD` commit SHA, base ref & changed-file count.
  - **Touched Specs** (or **Active Specs** when no diff) Markdown table: `ID | Kind | Title | Status | Points | ACs` (with pipe/newline escaping).
  - **Verification** summary line (`specs_checked`, error count, warning count) + collapsible `<details>` block when findings exist (rendering severity icon, `code`, `spec_id`, `message`, and `expected` / `current` / `commit` details).
  - **Governed Decisions (`DEC-*`)** section (only when matched) listing ID, choice, and matched file count.
  - **Governed Lessons (`LL-*`)** section (only when matched) listing ID, severity, title, and matched file count.
  - **Security Audit** section (only when `report.security is not None`) with pass/fail badge, counts, and collapsible `<details>` for findings.
  - **Footer** (when `include_footer=True`): `---` + `*Verified by [SpecHatch](https://spechatch.dev) v{__version__}*`.

### Updated Module: `src/spechatch/ci_init.py`
- Keep `PR_COMMENT_MARKER = "<!-- spechatch-ci-summary -->"`, `CISummary`, `build_ci_summary`, and `render_ci_summary_markdown` unchanged for backward compatibility.
- Update `render_github_verify_workflow(...)` to:
  - Run `uvx spechatch ci pr-comment --diff "origin/$BASE_REF" --lint-tests --include-security -o spechatch-pr-comment.md` on `pull_request` events (and `uvx spechatch ci pr-comment --lint-tests --include-security -o spechatch-pr-comment.md` on `push`).
  - In the `actions/github-script` PR comment step:
    - Match `<!-- spechatch:pr-comment -->` to update an existing comment in place or create a new one.
    - Wrap `listComments`/`createComment`/`updateComment` in a `try { ... } catch (err)` (and/or check fork/permission `err.status === 403`) that appends the Markdown body to `process.env.GITHUB_STEP_SUMMARY` with a `core.info(...)` notice instead of throwing and failing CI on fork PRs.

### Updated CLI Modules
- `src/spechatch/cli/_parsers_workflow.py`: Register `pr-comment` subparser under `spechatch ci` with `--diff` / `--base`, `--lint-tests`, `--include-security`, `--no-roadmap`, `--no-footer`, `--markdown` / `--json`, `-o` / `--output`.
- `src/spechatch/cli/quality.py`: Handle `action == "pr-comment"` in `_cmd_ci(...)` (loading config, resolving locale, calling `build_pr_comment_report`, formatting Markdown or JSON, writing to `-o` or stdout, returning `0` if `report.passed` else `1`). Update error message for missing `ci` subcommand to mention `'init', 'summary', or 'pr-comment'`.

### Documentation
- `docs/cli-reference.md`: Regenerate via `spechatch` manpage/reference generator (or update cleanly) so `spechatch ci pr-comment` and all flags are documented and `tests/test_readme_docs.py` passes.

## 2. Data Contracts & Dependencies

- **Zero new dependencies** (uses stdlib + existing `pydantic`, `verify.py`, `decisions.py`, `lessons.py`, `security_audit.py`, `specs.py`, `ci_init.py`).
- **Pydantic Models (`src/spechatch/ci_pr_comment.py`):**
  - `PRCommentSpecRow(BaseModel)`: `id`, `kind`, `title`, `status`, `version`, `points: int | None`, `ac_done`, `ac_total`, `path`.
  - `PRCommentDecisionRow(BaseModel)`: `id`, `choice`, `scope: list[str]`, `matched_files: list[str]`.
  - `PRCommentLessonRow(BaseModel)`: `id`, `severity`, `title`, `scope: list[str]`, `matched_files: list[str]`.
  - `PRCommentSecuritySummary(BaseModel)`: `passed: bool`, `error_count: int`, `warning_count: int`, `findings: list[SecurityFinding]`.
  - `PRCommentReport(BaseModel)`: `project`, `mode`, `verdict: Literal["PASS", "WARN", "FAIL"]`, `passed: bool`, `commit: str | None`, `base_ref: str | None`, `specs_checked: int`, `changed_files: list[str]`, `touched_specs: list[PRCommentSpecRow]`, `error_count: int`, `warning_count: int`, `findings: list[VerifyFinding]`, `decisions: list[PRCommentDecisionRow]`, `lessons: list[PRCommentLessonRow]`, `security: PRCommentSecuritySummary | None`, `spechatch_version: str`.
- **CLI Contract:**
  - `spechatch ci pr-comment [--diff REF | --base REF] [--lint-tests] [--include-security] [--no-roadmap] [--no-footer] [--markdown | --json] [-o PATH]`
  - Exit codes: `0` when `report.passed` is `True` (verdict `PASS` or `WARN`), `1` when `report.passed` is `False` (verdict `FAIL` or config/verify error).

## 3. Test Strategy

- **`tests/test_ci_pr_comment.py`** (new comprehensive unit + CLI integration test suite):
  - Covers `AC-1`: full diff with touched specs (Fibonacci points + ACs), active `DEC-*`, active `LL-*`, exact `HEAD` commit SHA, sticky marker `<!-- spechatch:pr-comment -->`, deterministic output, default footer.
  - Covers `AC-2`: verification errors & warnings with `--lint-tests`, structured `expected`/`current` drift details rendered inside collapsible `<details>`, `WARN` vs `FAIL` verdict & exit codes.
  - Covers `AC-3`: `--include-security` opt-in behavior (absent by default; included & affects exit code when security errors exist; redacted findings in collapsible block).
  - Covers `AC-4`: `--no-footer`, `--json` Pydantic round-trip validation, `-o <path>` file writing (creating parent dirs, silent stdout).
  - Covers edge cases: empty diff / no touched specs, invalid `--diff` ref error handling, pipe/newline escaping in Markdown tables.
- **`tests/test_ci_init_and_summary.py`** (updated):
  - Covers `AC-5`: `render_github_verify_workflow` invokes `spechatch ci pr-comment --diff "origin/$BASE_REF" --lint-tests --include-security`, matches `<!-- spechatch:pr-comment -->`, and includes fork-PR graceful fallback to `GITHUB_STEP_SUMMARY`.
  - Covers `AC-6`: existing `spechatch ci summary` and `PR_COMMENT_MARKER` tests remain green.
- **Full quality gates:** `make lint`, `make typecheck`, `spechatch_test_run` (or `make test`), and `spechatch_verify(mode="verify", staged=True)`.
