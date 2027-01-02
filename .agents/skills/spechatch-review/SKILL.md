---
name: spechatch-review
description: "Perform a spec-grounded PR/diff review using spechatch verify --diff --lint-tests, BDD AC coverage, active DEC-* decisions, security audit, and ci summary."
---
<!-- managed-by: spechatch -->

# Spec-Grounded PR & Diff Review Skill (spechatch)

Review a branch, staged diff, or pull request deterministically against the repository's Single Source of Truth (specs, BDD Acceptance Criteria, `DEC-*` decisions, and anti-fake-green checks) without modifying files unless asked.

## Workflow
1. **Run Deterministic Diff & Anti-Fake-Green Verification:** Execute `spechatch verify --diff <base> --lint-tests --coverage` (or `spechatch verify --staged --lint-tests` for local staged changes) to detect live spec drift, `scope:` creep, dead `tests.paths`, uncovered source files, governed `DEC-*` file scopes, and diff-scoped fake-green tests.
2. **Audit BDD Acceptance Criteria, Decisions & Lessons:** Call `spechatch_context(touched_files=...)` (or `spechatch context` / `spechatch decisions list` / `spechatch lessons list`) to load the governing spec(s), active `DEC-*` records, and file-scoped `LL-*` lessons. Verify every `AC-*` checkbox against the actual `git diff` and linked tests, and flag any contradiction of active decisions, rejected alternatives, or past lessons.
3. **Security & CI Summary:** Run `spechatch security audit` (`spechatch_security(mode="audit")`) to catch secret leaks, unsafe external links, or sandbox/rule issues; run `spechatch ci pr-comment --diff <base> --lint-tests --include-security --coverage` (or `spechatch ci summary --base <base> --markdown`) if a PR-ready Markdown summary is requested.
4. **Structured Verdict:** Report grounded findings grouped by severity (`blocker`, `major`, `minor`, `nit`) with exact file/line references, AC coverage status, and a clear approve/request-changes recommendation.
