---
id: '000144'
kind: spec
title: Spechatch Git Command and Configurable PR Description Generator
status: done
version: 0.132.0
created: 2026-12-26 10:26
updated: '2026-12-26 10:47'
tests:
  required: true
  paths:
    - tests/test_git_pr.py
    - tests/test_agent_catalog.py
promoted_from: BS-0009
---
# 000144 — Spechatch Git Command and Configurable PR Description Generator

## 1. Intent & Problem

Developers and AI agents opening Pull Requests — both feature/bugfix PRs (`feat/* -> develop`) and release PRs (`develop -> main`) — currently assemble PR titles and descriptions manually by cross-referencing `git log`, `git diff --stat`, local SpecHatch specs/bugfixes/hotfixes, BDD Acceptance Criteria (`AC-*`), version bumps, and repository PR templates such as `.github/PULL_REQUEST_TEMPLATE.md`.

This spec introduces an offline-first `spechatch git` CLI namespace starting with `spechatch git pr`, backed by optional `git:` defaults in `spechatch.project.yml`, dual-mode configurable template rendering, cross-platform pipe-safe output, and a bundled 5-locale `spechatch-pull-request` agent skill.

## 2. Scope & Non-Goals

### In Scope
- Add `GitConfig` (`git:` section) to `ProjectConfig` (`src/spechatch/config.py`) and sync `spechatch.project.yml` (`LL-0001`):
  - `default_base_branch: str | None = None`
  - `default_from_branch: str | None = None`
  - `pr_template: str | None = None`
  - `include_diff_stat: bool = True`
  - `include_spec_ac: bool = True`
  - `auto_check_checklist: bool = True`
- Add `src/spechatch/git_pr.py` implementing offline-first Git range analysis (`<to-branch>..<from-branch>`), SDD metadata enrichment (touched/referenced specs, bugfixes, hotfixes, epics, `AC-*` progress, `DEC-*` decisions, version range, Conventional Commit grouping, diffstat), PR title synthesis, and dual-mode PR description rendering:
  - **Placeholder mode:** `{{placeholder}}` substitution (`{{from_branch}}`, `{{to_branch}}`, `{{title}}`, `{{summary}}`, `{{spec_ids}}`, `{{specs_table}}`, `{{changes}}`, `{{changes_by_type}}`, `{{acceptance_criteria}}`, `{{decisions}}`, `{{diff_stat}}`, `{{version_range}}`).
  - **Smart Markdown / GitHub template mode:** For plain Markdown templates without `{{...}}` tokens (such as `.github/PULL_REQUEST_TEMPLATE.md`), preserve headings/links/checklists while deterministically populating `## Summary`, `- **Related Spec / Bugfix / Hotfix ID:**`, and `## Changes` (`- ...`), and auto-checking `- [ ]` → `- [x]` when `auto_check_checklist` is enabled.
- Add `spechatch git pr` CLI command (`src/spechatch/cli.py`):
  - `--title` (boolean) and `--description` (boolean): neither or both outputs both title and description; `--title` alone outputs only the title; `--description` alone outputs only the description.
  - `--from-branch <branch>` (defaults to `git.default_from_branch`, else current `HEAD` branch).
  - `--to-branch <branch>` (defaults to `git.default_base_branch`, else auto-detected `origin/HEAD` → `develop` if exists → `main`).
  - `--template <path>` (overrides `git.pr_template` → `.spechatch/templates/pr-description.md` → `.github/PULL_REQUEST_TEMPLATE.md` / `.github/pull_request_template.md` → built-in localized fallback template).
  - `--no-auto-check` (keeps `- [ ]` checkboxes unchecked).
  - `-o` / `--output <path>` (writes UTF-8 output to file).
  - `--json` (outputs structured JSON payload).
- Cross-platform piping hygiene: pure UTF-8 stdout with zero ANSI escape sequences or status banners; all warnings/errors on stderr; Windows UTF-8 stdio safety.
- Localize built-in fallback PR template headings and labels across all 5 bundled locales (`en-US`, `it-IT`, `es-ES`, `fr-FR`, `de-DE`), while rendering user-configured templates verbatim.
- Add bundled `spechatch-pull-request` skill across all 5 locales in `src/spechatch/agents.py`, register it in `spechatch.project.yml`, and sync generated skill files.
- Update `docs/cli-reference.md` and `docs/project-config-reference.md`.

### Out of Scope
- Direct forge PR creation (`gh pr create` / `glab mr create` execution) — users/agents can pipe `spechatch git pr` output into their preferred forge CLI.
- Clipboard integration (`--copy`) — skipped in v1 in favor of standard OS piping (`pbcopy`, `xclip`/`wl-copy`, `clip`/`Set-Clipboard`).
- Per-branch-pair template maps (`git.pr_templates`) — deferred as a backward-compatible future enhancement.
- Any new MCP tools (strictly preserves the `11 full / 5 core` MCP tool budget).

## 3. Acceptance Criteria

- [x] **AC-1:** **GIVEN** a Git repository with commits between `<to-branch>` and `<from-branch>` and an optional `git:` section in `spechatch.project.yml`, **WHEN** a user runs `spechatch git pr` with neither `--title` nor `--description`, **THEN** stdout contains both the generated PR title and the rendered PR description as clean UTF-8 text without ANSI escape codes.
- [x] **AC-2:** **GIVEN** a Git repository with commits between `<to-branch>` and `<from-branch>`, **WHEN** a user runs `spechatch git pr --title` or `spechatch git pr --description`, **THEN** `--title` outputs only the single-line PR title and `--description` outputs only the PR description Markdown, enabling direct shell piping across macOS, Linux, and Windows.
- [x] **AC-3:** **GIVEN** `git.default_base_branch` is configured in `spechatch.project.yml` (or omitted for auto-detection), **WHEN** `--from-branch` or `--to-branch` is omitted or explicitly provided, **THEN** `--from-branch` resolves via CLI flag → `git.default_from_branch` → current `HEAD` branch, and `--to-branch` resolves via CLI flag → `git.default_base_branch` → `origin/HEAD` / `develop` / `main`.
- [x] **AC-4:** **GIVEN** a plain Markdown GitHub PR template such as `.github/PULL_REQUEST_TEMPLATE.md` (with no `{{...}}` placeholders) configured via `git.pr_template` or `--template`, **WHEN** `spechatch git pr --description` runs, **THEN** the template's headings, links, and checklist structure are preserved while `## Summary`, `- **Related Spec / Bugfix / Hotfix ID:**`, and `## Changes` are deterministically populated from the Git range and local specs, and `- [ ]` items are auto-checked (`- [x]`) by default unless `--no-auto-check` (or `git.auto_check_checklist: false`) is set.
- [x] **AC-5:** **GIVEN** a custom template containing `{{...}}` placeholders (such as `{{from_branch}}`, `{{to_branch}}`, `{{summary}}`, `{{spec_ids}}`, `{{changes}}`, `{{diff_stat}}`, `{{version_range}}`), **WHEN** `spechatch git pr --description --template <path>` runs, **THEN** all supported placeholders are deterministically replaced without requiring external template engines or LLM calls.
- [x] **AC-6:** **GIVEN** commits and touched spec files referencing one or more specs/bugfixes/hotfixes and SemVer versions (including multi-spec release ranges like `develop -> main`), **WHEN** `spechatch git pr --json` or `spechatch git pr -o <file>` runs, **THEN** `--json` emits valid JSON with structured `title`, `description`, `from_branch`, `to_branch`, `specs`, `commits`, `version_range`, and `diff_stat` fields, and `-o <file>` writes the rendered UTF-8 output to disk.
- [x] **AC-7:** **GIVEN** a repository with no custom PR template and `project.locale` set to any of the 5 bundled locales (`en-US`, `it-IT`, `es-ES`, `fr-FR`, `de-DE`), **WHEN** `spechatch git pr --description` runs, **THEN** the built-in fallback template renders headings and labels in that locale, whereas any user-configured `git.pr_template` renders verbatim.
- [x] **AC-8:** **GIVEN** invalid or missing Git branches, non-Git directories, missing `--template` paths, or an empty commit range (`<to-branch>..<from-branch>` has 0 commits), **WHEN** `spechatch git pr` runs, **THEN** invalid Git/branch/template inputs exit non-zero with a clear error message on stderr (keeping stdout empty), and an empty commit range exits cleanly with a clear empty-changes notice rather than crashing.
- [x] **AC-9:** **GIVEN** `spechatch agents sync` and `SKILL_CATALOG`, **WHEN** the bundled `spechatch-pull-request` skill is rendered across all 5 locales and synced into `.agents/skills/spechatch-pull-request/SKILL.md`, **THEN** the skill is registered in `SKILL_CATALOG` and `spechatch.project.yml`, passes `spechatch doctor`, and keeps the MCP server tool count and schema budgets unchanged.

## 4. Edge Cases, Empty States & Error Handling

- **Detached `HEAD` without `--from-branch`:** If `git rev-parse --abbrev-ref HEAD` returns `HEAD` (detached) and neither `--from-branch` nor `git.default_from_branch` is set, use the short commit SHA (`git rev-parse --short HEAD`) as the from-ref so CI/detached checkouts still work cleanly.
- **Invalid `--from-branch` or `--to-branch`:** Validate both refs via `git rev-parse --verify` before running `git log`/`git diff`; if either ref does not exist, print an actionable error to stderr and exit non-zero (leaving stdout empty).
- **Empty commit range (`<to-branch>..<from-branch>` has 0 commits):** Do not crash; render a clean notice (e.g., `No commits between <to-branch> and <from-branch>.`) and populate `commits: []`, `specs: []` in `--json`.
- **Missing `--template` or `git.pr_template` path:** If explicitly configured via `--template` or `git.pr_template` and the file does not exist, exit non-zero with an actionable error on stderr rather than silently falling back.
- **Non-Git directory or `git` executable missing:** Exit non-zero with a clear error on stderr.
- **Windows / cross-platform encoding & line endings:** Invoke `git` with UTF-8 encoding (`encoding="utf-8", errors="replace"`), normalize repo paths to POSIX (`as_posix()`), write `-o` output with `encoding="utf-8", newline="\n"`, and avoid any ANSI escape codes on stdout.
- **Template with unknown `{{custom}}` tokens:** Preserve unrecognized `{{...}}` tokens or leave them untouched without raising `KeyError` (avoid Python `str.format()` brace collisions with code snippets).

## 5. Clarifications / Open Questions

- All design questions were resolved in `BS-0009` prior to promotion. No open ambiguities remain.

## Origin

> Promoted from `BS-0009` ([specs/brainstorms/BS-0009-spechatch-git-command-and-configurable-pr-description-genera.md](specs/brainstorms/BS-0009-spechatch-git-command-and-configurable-pr-description-genera.md)) on 2026-12-26 10:26.

## Revision 2 — Change Delta (2026-12-26 10:53)

**Summary:** Add git.default_merge_branch for automatic Gitflow feature-to-develop and develop-to-main PR targeting

### Added
- Add optional git.default_merge_branch field to GitConfig and spechatch.project.yml (defaulting to develop alongside default_base_branch: main) so Gitflow repos automatically target develop from feature branches and main from develop with zero CLI flags.

### Modified
- Update resolve_to_branch() to route from_branch == default_merge_branch to default_base_branch and other branches to default_merge_branch when configured; update spechatch-pull-request skill across all 5 locales.
