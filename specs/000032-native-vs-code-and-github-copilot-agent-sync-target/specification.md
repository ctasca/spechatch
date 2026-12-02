---
id: '000032'
kind: spec
title: Native VS Code and GitHub Copilot Agent Sync Target
status: done
version: 0.31.0
authors:
- ctasca
created: '2026-12-01 09:29'
updated: '2026-12-01 09:47'
files:
  - src/spechatch/agents.py
  - README.md
tests:
  required: true
  files:
    - tests/test_copilot_target.py
---

# 000032 — Native VS Code and GitHub Copilot Agent Sync Target

## 1. Intent & Problem

`spechatch agents sync` currently mirrors skills and rules to Antigravity (`.agents/`), Cursor (`.cursor/rules/*.mdc`), Claude Code (`.claude/skills/` + `CLAUDE.md`), and Codex (`AGENTS.md`). Teams using **VS Code + GitHub Copilot** can already connect to `spechatch mcp`, but lack a native `copilot` sync target that populates GitHub Copilot's first-class repository instruction and skill files.

## 2. Scope & Non-Goals

### In Scope
- **Add `"copilot"` to `AVAILABLE_TARGETS` in `src/spechatch/agents.py`:**
  - **Skills (`.github/skills/<name>/SKILL.md`):** `sync_skills()` and `list_skills()` render and track all configured bundled + Tier 3 custom skills into `.github/skills/<name>/SKILL.md`.
  - **Consolidated Instructions (`.github/copilot-instructions.md`):** `sync_rules()` and `list_rules()` render and track a managed `.github/copilot-instructions.md` (with `<!-- managed-by: spechatch -->`, SDD layout, canonical commands, and all rules).
  - **Per-Rule Instruction Mirrors (`.github/instructions/<stem>.instructions.md`):** `sync_rules()` mirrors every rule in `projected_rules` to `.github/instructions/<stem>.instructions.md` with Copilot YAML frontmatter (`applyTo: "**"`) and `<!-- managed-by: spechatch -->`, and prunes stale managed `.instructions.md` mirrors for deleted rules (leaving unmanaged user files untouched unless `--force`).
- **Documentation (`README.md`):**
  - Update supported targets (`antigravity`, `cursor`, `claude`, `codex`, `copilot`), document `.github/copilot-instructions.md`, `.github/instructions/*.instructions.md`, `.github/skills/`, and include a `.vscode/mcp.json` example under `spechatch mcp`.
- **Tests (`tests/test_copilot_target.py`):**
  - Verify `sync_skills`, `list_skills`, `sync_rules`, and `list_rules` with `targets: [antigravity, copilot]` (including custom Tier 3 packs, `applyTo: "**"` frontmatter, drift detection, and stale mirror pruning).

### Non-Goals
- Overwriting unmanaged `.github/copilot-instructions.md` or `.github/instructions/*.instructions.md` files without `--force`.

## 3. Acceptance Criteria

- [x] **AC-1:** `"copilot"` is registered in `AVAILABLE_TARGETS`.
- [x] **AC-2:** `spechatch agents sync` with `copilot` enabled writes `.github/skills/<name>/SKILL.md`, `.github/copilot-instructions.md`, and `.github/instructions/<stem>.instructions.md` (with `applyTo: "**"` frontmatter and `<!-- managed-by: spechatch -->`).
- [x] **AC-3:** Stale managed `.github/instructions/*.instructions.md` mirrors are pruned when source rules are removed, while unmanaged user files are preserved.
- [x] **AC-4:** `spechatch agents list` accurately reports `synced`, `drifted`, `missing`, and `unmanaged` for Copilot files.
- [x] **AC-5:** `tests/test_copilot_target.py`, `tests/test_readme_docs.py`, and `spechatch verify` all pass with 0 issues.
