---
id: BS-0013
kind: brainstorm
title: Branch-Aware Checkboxes and Release Template Support in spechatch git pr
status: draft
created: 2026-12-29 09:52
updated: 2026-12-29 09:52
tests:
  required: false
---

# BS-0013 — Branch-Aware Checkboxes and Release Template Support in `spechatch git pr`

## 1. Problem

When running `spechatch git pr --description` on a Gitflow release PR (`develop` → `main`), `_apply_auto_check()` in `src/spechatch/git_pr.py` blindly converts every `- [ ]` checkbox in `.github/PULL_REQUEST_TEMPLATE.md` to `- [x]`:

```markdown
- [x] Targets **`develop`** (not `main`)
```

On a release PR targeting `main`, that checkbox is factually false and forces the developer to manually edit or delete the line before submitting the PR — breaking the "zero-edit ready-to-paste" goal of `spechatch git pr`.

## 2. Options Considered

1. **Option A — Heuristic Branch-Contradiction Guard in `_apply_auto_check()`:**
   - Detect lines that assert a specific target branch (e.g. `Targets \`<branch>\`` / `(not \`<to_branch>\`)`) and either leave them unchecked (`- [ ]`) or omit/rewrite them when `to_branch` contradicts the assertion.
   - *Trade-off:* Works out of the box on existing `.github/PULL_REQUEST_TEMPLATE.md` files without template edits, but fragile across arbitrary human wording and non-English locales.

2. **Option B — Optional `git.release_pr_template` + Dynamic Branch Placeholders + Safe Heuristic Fallback (Recommended):**
   - **Config (`GitConfig` in `src/spechatch/config.py` + `spechatch.project.yml` per `LL-0001`):**
     - Add optional `git.release_pr_template: str | None = None` (e.g. `.github/PULL_REQUEST_TEMPLATE/release.md`). When `from_branch == default_merge_branch` and `to_branch == default_base_branch` (a release PR), `spechatch git pr` automatically selects `release_pr_template` if configured and present on disk (overridable via `--template`).
   - **Dynamic branch-aware checkbox guard (smart Markdown mode):**
     - If no separate `release_pr_template` is configured and a checklist line explicitly mentions `not <to_branch>` (e.g., ``(not `main`)`` when `to_branch == "main"`), leave it unchecked (or rewrite to `Targets **`main`** (release from `develop`)` / omit via a configurable option) instead of falsely checking `- [x]`.
   - **Template placeholders (`{{to_branch}}`, `{{from_branch}}`, `{{is_release}}`):**
     - Allow templates to use `{{to_branch}}` / `{{from_branch}}` in checklist lines (e.g. ``- [ ] Targets **`{{to_branch}}`**``) even in hybrid smart-Markdown templates.
   - **Dogfooding update:** Update `.github/PULL_REQUEST_TEMPLATE.md` in `spechatch` to be accurate for both contributor PRs and `develop -> main` release PRs (or add a dedicated release template).

3. **Option C — Never Auto-Check Any Checkboxes by Default:**
   - Flip `auto_check` default to `false`.
   - *Rejected:* Directly contradicts `000144`'s locked decision that output should be ready-to-paste with checklists pre-checked.

## 3. Recommendation

Pursue **Option B**:
- Zero breaking changes for existing projects (`git.release_pr_template` is optional, `--template` still takes precedence).
- Handles **both** standard GitHub `.github/PULL_REQUEST_TEMPLATE.md` repos (via the safe branch-contradiction guard + `{{to_branch}}` interpolation) and teams that maintain separate contributor vs. release PR templates (via `git.release_pr_template`).
- Keeps `spechatch git pr` 100% offline, deterministic, and zero-LLM.

## 4. Open Questions

- When a checkbox line contradicts `to_branch` (e.g., `Targets develop (not main)` on a `develop -> main` PR) and no `release_pr_template` is configured, should `spechatch git pr` **leave it unchecked (`- [ ]`)**, **omit the line**, or **annotate it**?
- Should `{{to_branch}}` / `{{from_branch}}` placeholder substitution run in *both* placeholder mode and smart-Markdown mode (so a standard GitHub PR template can still use `{{to_branch}}` selectively)?
- Should `spechatch git pr` also verify real local facts before auto-checking specific checkboxes (e.g. only check `ROADMAP.md is synchronized` if `verify` passes), or keep `git pr` strictly fast/read-only without invoking `verify`?
