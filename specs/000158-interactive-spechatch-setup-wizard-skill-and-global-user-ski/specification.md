---
id: '000158'
kind: spec
title: Interactive spechatch-setup-wizard Skill and Global User Skill Installation
status: done
version: 0.142.0
created: 2027-01-01 12:21
updated: '2027-01-01 12:40'
scope:
  - src/spechatch/agents.py
  - src/spechatch/cli/_common.py
  - src/spechatch/cli/agents.py
  - src/spechatch/locales/en-US.json
  - src/spechatch/locales/it-IT.json
  - src/spechatch/locales/es-ES.json
  - src/spechatch/locales/fr-FR.json
  - src/spechatch/locales/de-DE.json
  - docs/cli-reference.md
  - tests/test_setup_wizard_skill.py
  - tests/test_agent_catalog.py
tests:
  required: true
  paths:
    - tests/test_setup_wizard_skill.py
---
# 000158 — Interactive `spechatch-setup-wizard` Skill and Global User Skill Installation

## 1. Intent & Problem

Developers increasingly interact with SpecHatch exclusively through AI coding agents inside their IDE (Antigravity, Cursor, Claude Code, Codex) rather than typing CLI commands manually. However, onboarding a **brand-new or brownfield repository** still requires dropping into a terminal to run `spechatch setup`, `spechatch init`, `spechatch constitute`, `spechatch agents add`, `spechatch hatch`, and `spechatch ci init` — because:

1. No bundled `spechatch-setup-wizard` skill exists to guide an AI agent through interactive, end-to-end project setup from a single IDE prompt (`/spechatch-setup-wizard`).
2. Even if a setup skill existed only inside a repo's `.agents/skills/`, a brand-new repository has no `.agents/skills/` directory yet — creating a chicken-and-egg problem unless users can install bundled SpecHatch skills **globally** into their user-level IDE skill directories (e.g., `~/.gemini/config/skills/` for Antigravity, `~/.claude/skills/`, `~/.cursor/skills/`, `~/.codex/skills/`).

Adding `spechatch-setup-wizard` to `SKILL_CATALOG` (localized in all 5 locales) together with a `--global` installation flag on `spechatch skills add` / `spechatch agents add` lets any developer install the skill once globally and then set up SpecHatch in any new or brownfield repo purely via IDE prompts.

## 2. Scope & Non-Goals

### In Scope
- **New bundled core skill `spechatch-setup-wizard`:**
  - Add `spechatch-setup-wizard` (`tier="core"`) to `SKILL_CATALOG` and `render_skill()` in `src/spechatch/agents.py`.
  - Add `"skill.spechatch-setup-wizard.body"` translations to all 5 locale bundles (`en-US`, `it-IT`, `es-ES`, `fr-FR`, `de-DE`).
  - The skill instructs the AI agent to run a structured, interactive setup interview (stack/mode/locale, IDE targets & workflow skills, optional brownfield `spechatch hatch --dry-run` → `--write`, optional GitHub Actions `spechatch ci init` sticky PR comment workflow, optional Incubator wiring), execute the non-interactive setup steps cleanly, and finish with `spechatch doctor` / `spechatch_doctor`.
- **Global user-level skill installation (`install_global_skills` + `--global` CLI flag):**
  - Add `GLOBAL_SKILL_TARGET_DIRS` and `install_global_skills(names, *, targets=("auto",), home_dir=None, target_dir=None, locale="en-US", force=False, dry_run=False) -> SyncReport` in `src/spechatch/agents.py`.
  - Supported global IDE targets:
    - `antigravity` → `~/.gemini/config/skills/<name>/SKILL.md`
    - `claude` → `~/.claude/skills/<name>/SKILL.md`
    - `cursor` → `~/.cursor/skills/<name>/SKILL.md`
    - `codex` → `~/.codex/skills/<name>/SKILL.md`
    - `auto` (default): installs into every detected user IDE root (`~/.gemini/config`, `~/.claude`, `~/.cursor`, `~/.codex`) that already exists on disk; if none exist, defaults to `~/.gemini/config/skills/`.
    - `all`: installs into all 4 global IDE skill directories.
  - Extend `spechatch skills add` and `spechatch agents add` with `--global`, `--ide <csv>` (default `auto`), `--target-dir <path>`, `--force`, and `--dry-run`.
  - `--global` works **without requiring `spechatch.project.yml`** in the current working directory (renders bundled skills using `default_project_config()`).
  - Respects `<!-- managed-by: spechatch -->` safety: updates managed files in place, skips non-managed user-authored `SKILL.md` files unless `--force` is passed.
- **Docs:**
  - Regenerate `docs/cli-reference.md` to document `--global`, `--ide`, `--target-dir`, `--force`, and `--dry-run` on `skills add` / `agents add`.

### Out of Scope
- Global installation of rule packs (rules are project-scoped; `--global` on `spechatch rules add` rejects cleanly with a clear error message).
- Modifying existing MCP server tool count (preserves the 11-tool `full` / 5-tool `core` MCP surface budget).
- Uninstalling global skills via `remove --global` (can be added in a follow-up if requested).

## 3. Acceptance Criteria

- [x] **AC-1:** **GIVEN** `SKILL_CATALOG` and all 5 locale bundles (`en-US`, `it-IT`, `es-ES`, `fr-FR`, `de-DE`), **WHEN** `render_skill("spechatch-setup-wizard", config, locale=...)` is called, **THEN** it renders valid `SKILL.md` frontmatter (`name: spechatch-setup-wizard`, `description`), includes `<!-- managed-by: spechatch -->`, and guides the agent through interactive setup (`init --scan`, `constitute`, `agents sync`, optional `hatch --dry-run`/`--write`, optional `ci init`, and `doctor`).
- [x] **AC-2:** **GIVEN** a directory with **no** `spechatch.project.yml`, **WHEN** `spechatch skills add spechatch-setup-wizard --global --ide antigravity` (or `--target-dir <dir>`) runs, **THEN** it exits `0` without requiring a project config and writes `<global_skills_dir>/spechatch-setup-wizard/SKILL.md` containing `<!-- managed-by: spechatch -->`.
- [x] **AC-3:** **GIVEN** `--ide auto` with `~/.gemini/config` and `~/.claude` present under `home_dir` (and `--ide all` targeting all 4 IDEs), **WHEN** `install_global_skills(["spechatch-setup-wizard"], ...)` runs, **THEN** `auto` writes only to the detected IDE directories (`antigravity` and `claude`), `all` writes to all 4 (`antigravity`, `claude`, `cursor`, `codex`), and `--dry-run` reports planned creations without writing files.
- [x] **AC-4:** **GIVEN** an existing user-authored (unmanaged, missing `<!-- managed-by: spechatch -->`) `SKILL.md` at the global destination, **WHEN** `install_global_skills` runs without `--force`, **THEN** the unmanaged file is skipped and never overwritten; when `--force` is passed (or when the file is already SpecHatch-managed), it is updated cleanly.
- [x] **AC-5:** **GIVEN** `docs/cli-reference.md` regenerated after adding `--global` options, **WHEN** `spechatch verify` and `tests/test_readme_docs.py` run, **THEN** CLI reference parity and repository verification pass with 0 findings.

## 4. Edge Cases, Empty States & Error Handling

- **Unknown skill name with `--global`:** Returns exit code `1` with a clear stderr message listing available skills.
- **Invalid `--ide` target name:** Raises `AgentSyncError` / exits `1` listing valid values (`auto`, `all`, `antigravity`, `claude`, `cursor`, `codex`).
- **`--global` passed to `spechatch rules add`:** Exits `1` with a clear message explaining that `--global` is supported for skills (`spechatch skills add <name> --global`).
- **No IDE home directories exist when `--ide auto` is used:** Falls back cleanly to `~/.gemini/config/skills/` (creating parent directories as needed).
- **Idempotency:** Re-running `spechatch skills add spechatch-setup-wizard --global` when content is unchanged reports `unchanged` without rewriting the file.

## 5. Clarifications / Open Questions

- None — scope, global target directories, and interactive wizard flow are unambiguous.
