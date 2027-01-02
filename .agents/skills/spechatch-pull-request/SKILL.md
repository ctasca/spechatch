---
name: spechatch-pull-request
description: "Prepare deterministic, template-backed Pull Request titles and ready-to-paste descriptions grounded in spechatch git pr."
---
<!-- managed-by: spechatch -->

# Pull Request Preparation Skill (spechatch)

Prepare deterministic, template-backed Pull Request titles and ready-to-paste descriptions grounded in `spechatch git pr` and local SDD artifacts.

## Workflow
1. **Check Pre-PR Readiness:** Confirm the active branch (`git status` / `git branch`), ensure `specs/ROADMAP.md` is synced (`spechatch_roadmap_sync`), and run `spechatch verify --diff <base> --lint-tests --coverage` (or `spechatch_verify`) so zero drift, coverage gaps, or test issues remain (in CI, `spechatch ci pr-comment` posts the matching sticky PR summary).
2. **Generate PR Title & Description Deterministically:** Run `spechatch git pr` (or `--title` / `--description` individually, plus `--from-branch`, `--to-branch`, `--template`, `--no-auto-check`, `-o PATH`, or `--json`). When `git.default_merge_branch` and `git.default_base_branch` are configured in `spechatch.project.yml`, feature branches automatically target `default_merge_branch` and `default_merge_branch` automatically targets `default_base_branch` for release PRs with zero extra flags.
3. **Present or Hand Off:** Share the generated title and Markdown description for human review (or pass them to `gh pr create` / `glab mr create` only when explicitly requested by the user).
4. **Link the PR to Specs:** Once the PR is created, offer to link its URL back to the owning spec(s) via `spechatch link add <spec_id> <pr_url>`.
