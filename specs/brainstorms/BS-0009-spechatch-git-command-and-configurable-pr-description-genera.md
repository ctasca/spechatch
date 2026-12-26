---
id: BS-0009
kind: brainstorm
title: Spechatch Git Command and Configurable PR Description Generator
status: done
created: 2026-12-26 10:04
updated: 2026-12-26 10:26
tests:
  required: false
promoted_to: '000144'
---
# BS-0009 — Spechatch Git Command and Configurable PR Description Generator

## 1. Problem

When opening a Pull Request — whether for a single feature/bugfix branch (`feat/... -> develop`) or a release promotion (`develop -> main`) — developers and AI agents currently assemble PR descriptions manually by piecing together `git log`, `git diff --stat`, touched SpecHatch specs/bugfixes/hotfixes, BDD Acceptance Criteria (`AC-*`) status, version bumps, and verification checklists.

SpecHatch already holds rich, deterministic SDD metadata (specs, epics, bugfixes, hotfixes, `DEC-*` decisions, `LL-*` lessons, `CHANGELOG.md` entries, and `verify`/`test` attribution) alongside local Git history, yet there is no first-class `spechatch git` CLI namespace to turn a branch range (`--from-branch` → `--to-branch`) into a consistent, template-driven PR description offline.

## 2. Options Considered

1. **Option A — Minimal Git-Only PR Description Generator (`spechatch git pr --description`):**
   - Introduce `spechatch git` with subcommand `pr` and flag `--description`.
   - Inspect `git log <to-branch>..<from-branch>` and `git diff --stat <to-branch>...<from-branch>`.
   - Render a simple built-in Markdown template (Summary, Commits grouped by Conventional Commit type, Changed Files) with `--from-branch` (default: current `HEAD` branch) and `--to-branch` (default: `develop` or `main`).
   - **Pros:** Very small implementation footprint, zero config changes.
   - **Cons:** Misses SpecHatch's core value — spec links, `AC-*` completion, `DEC-*`/`LL-*` context, and customizable team PR templates (e.g., `.github/pull_request_template.md` or `.spechatch/templates/pr-description.md`).

2. **Option B — Spec-Aware, Template-Driven `spechatch git pr --description` with `spechatch.project.yml` Defaults:**
   - Introduce the `spechatch git` command group (extensible for future Git helpers) with subcommand `pr`:
     - `--description`: generate the PR description Markdown (or `--json` for structured output, `-o/--output <path>` to write to a file, stdout by default so it pipes cleanly into `pbcopy` or `gh pr create --body-file -`).
     - `--from-branch <branch>`: source branch (defaults to the currently checked-out branch, or configurable default).
     - `--to-branch <branch>`: target/base branch (resolution order: explicit `--to-branch` → `git.default_base_branch` in `spechatch.project.yml` → auto-detect `origin/HEAD` / `develop` / `main`).
     - `--template <path>`: optional override for the PR description template (resolution order: `--template` → `git.pr_template` in `spechatch.project.yml` → auto-discovered `.spechatch/templates/pr-description.md` or `.github/PULL_REQUEST_TEMPLATE.md` → built-in default template). Any repo template path can be configured.
   - **Dual-mode template rendering (zero extra dependencies):**
     - *Placeholder mode:* When the configured template contains `{{...}}` tokens (`{{from_branch}}`, `{{to_branch}}`, `{{summary}}`, `{{spec_ids}}`, `{{specs_table}}`, `{{changes}}`, `{{changes_by_type}}`, `{{acceptance_criteria}}`, `{{decisions}}`, `{{diff_stat}}`, `{{version_range}}`), substitute them deterministically.
     - *Smart Markdown / GitHub PR template mode:* When the configured template is a plain Markdown template without `{{...}}` tokens (such as `.github/PULL_REQUEST_TEMPLATE.md`), preserve its exact headings, links, and checklist items while deterministically populating the summary, `- **Related Spec / Bugfix / Hotfix ID:**` field, and `## Changes` (`- ...`) section from the `<to-branch>..<from-branch>` Git/SDD context.
   - **Offline-first deterministic synthesis (zero LLM calls, zero optional extras):**
     - Parses Git range `<to-branch>..<from-branch>`: commits (grouped by Conventional Commit type), version bump(s) / tags, and diffstat summary.
     - Cross-references touched spec files and commit-referenced IDs (`000143`, `BUG-0019`, `HF-0011`, `E-0001`) against local `specs/` to extract:
       - Spec ID, kind, title, status, target version, and relative link
       - BDD Acceptance Criteria (`AC-*`) progress (`checked / total`)
       - Governed `DEC-*` architectural decisions and matched `LL-*` lessons (if any)
       - Latest local verification / test run summary (when present in `.spechatch/runs/` or test attribution)
   - **Configurable template placeholders:** Support clear, documented tokens (e.g., `{{from_branch}}`, `{{to_branch}}`, `{{summary}}`, `{{specs_table}}`, `{{changes_by_type}}`, `{{acceptance_criteria}}`, `{{decisions}}`, `{{diff_stat}}`, `{{test_plan}}`, `{{version_range}}`) so teams can tailor PR structure without touching Python code.
   - **Zero new MCP tools:** Preserves the strict `11 full / 5 core` MCP tool budget.
   - **Config hygiene (`LL-0001`):** Any new `git:` section in `ProjectConfig` (`src/spechatch/config.py`) is kept strictly in sync with `spechatch.project.yml` and `docs/project-config-reference.md`.

3. **Option C — Option B + Optional Direct Forge Handoff (`--create` / `gh` & `glab` Integration):**
   - Everything in Option B, plus an optional flag (e.g., `--open` / `--create` or `--title`) that shells out to `gh pr create` / `glab mr create` with the generated description.
   - **Pros:** One-step PR creation for GitHub/GitLab users.
   - **Cons:** Adds external CLI/auth/network failure modes, OS-specific subprocess edge cases, and overlaps with existing `gh`/`glab` tooling. Better kept as a separate follow-up or opt-in flag after Option B is solid.

## 3. Recommendation

Pursue **Option B** first: a deterministic, offline-first `spechatch git pr --description` generator backed by a configurable template and `spechatch.project.yml` defaults. It delivers immediate value for both feature PRs (`feat/* -> develop`) and release PRs (`develop -> main`), reuses SpecHatch's existing template and spec-parsing infrastructure, keeps the core CLI offline-first, and leaves a clean path to add optional forge handoff (Option C) or additional `spechatch git` subcommands later.

### Proposed CLI & Config Sketch (for refinement)

```bash
# Default (neither --title nor --description): outputs BOTH title and description
spechatch git pr

# Output only the suggested PR title (pipe/script friendly)
spechatch git pr --title

# Output only the PR description (pipe/script friendly)
spechatch git pr --description

# Explicit release PR: develop -> main
spechatch git pr --description --from-branch develop --to-branch main

# Custom template and file output
spechatch git pr --description --template .spechatch/templates/release-pr.md -o pr-body.md

# Structured JSON output (for CI / agents / scripts)
spechatch git pr --json
```

```yaml
# spechatch.project.yml (proposed optional `git` section)
git:
  default_base_branch: develop                  # fallback for --to-branch (null = auto-detect)
  default_from_branch: null                     # null = current HEAD branch
  pr_template: .github/PULL_REQUEST_TEMPLATE.md # any repo-relative template path
  include_diff_stat: true
  include_spec_ac: true
  auto_check_checklist: true                    # ready-to-paste `- [x]` checkboxes (override via --no-auto-check)
```

## 4. Open Questions

- **Resolved — Template location & format:** Any template path can be configured via `git.pr_template` in `spechatch.project.yml` (defaulting in this repo to `.github/PULL_REQUEST_TEMPLATE.md`, with `--template` CLI override and fallback to `.spechatch/templates/pr-description.md` → `.github/PULL_REQUEST_TEMPLATE.md` → built-in template). Supports both explicit `{{placeholder}}` templates and plain Markdown/GitHub PR templates.
- **Resolved — Branch defaults & presets:** Start simple in v1 with a single `git.default_base_branch` (e.g., `develop`, or `null` to auto-detect) and single `git.pr_template` in `spechatch.project.yml`. Release PRs use `--from-branch develop --to-branch main` (plus optional `--template`), with the generator naturally grouping multiple specs and version ranges (`vX.Y.Z → vA.B.C`) when multiple specs are in range. Backward-compatible `git.pr_templates` branch-pair overrides can be added later if needed.
- **Resolved — `--title` & `--description` boolean flags:** When neither `--title` nor `--description` is passed (or when both are passed), `spechatch git pr` outputs **both** the suggested PR title and the PR description. Passing only `--title` outputs just the title; passing only `--description` outputs just the description (making shell/CI composition like `gh pr create --title "$(spechatch git pr --title)" --body "$(spechatch git pr --description)"` effortless).
- **Resolved — Spec/commit enrichment & ready-to-paste checklist:** Inject linked spec/bugfix/hotfix IDs & titles, grouped Conventional Commits, `AC-*` completion counts, version range, and optional diffstat into `## Summary` / `## Changes`. Checklist items under `## Verification & Quality Gate` (or template checklists) are **auto-checked (`- [x]`) by default** (`git.auto_check_checklist: true`, with `--no-auto-check` CLI override) so the output is immediately ready-to-paste Markdown; the human reviewer can uncheck or edit any item before submitting the PR.
- **Resolved — Output conveniences & cross-platform piping:** Skip `--copy` in v1; support clean stdout (default), `-o/--output <file>`, and `--json`. Ensure stdout emits pure UTF-8 Markdown/text/JSON with zero ANSI escape sequences or status noise (all warnings/errors go to stderr, with safe Windows UTF-8 stdio handling) so piping works reliably on macOS (`| pbcopy`), Linux (`| xclip` / `| wl-copy`), and Windows (`| clip` / `| Set-Clipboard`).
- **Resolved — Locale support:** Support all 5 bundled locales (`en-US`, `it-IT`, `es-ES`, `fr-FR`, `de-DE`) via `src/spechatch/locales/` for the built-in fallback PR template and generated headings, while rendering any user-configured `git.pr_template` file verbatim in its own language.
- **Resolved — Bundled Agent Skill (`spechatch-pull-request`):** Ship a dedicated bundled `spechatch-pull-request` skill across all 5 locales (registered in `src/spechatch/agents.py` and `spechatch.project.yml`) that guides agents through pre-PR readiness checks, running `spechatch git pr`, presenting ready-to-paste PR output (or handing off to `gh`/`glab` when requested), and linking the PR via `spechatch link`.

All open questions resolved — ready to promote to a `spec`.

> Promoted to `000144` ([specs/000144-spechatch-git-command-and-configurable-pr-description-genera/specification.md](specs/000144-spechatch-git-command-and-configurable-pr-description-genera/specification.md)) on 2026-12-26 10:26.
