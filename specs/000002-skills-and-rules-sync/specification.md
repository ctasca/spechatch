---
id: "000002"
kind: spec
title: Bundled Agent Skills, Rule Packs, and Cursor Sync CLI (`spechatch skills` & `spechatch rules`)
status: done
version: "0.3.0"
authors:
  - carlo.tasca
created: "2026-11-27 14:16"
updated: "2026-11-27 14:26"
tests:
  required: true
  pytest:
    - tests/test_agents_sync.py
    - tests/test_cli_skills_rules.py
---

# 000002 — Bundled Agent Skills, Rule Packs, and Cursor Sync CLI

## 1. Intent & Problem

Every repository adopting `spechatch` currently has to hand-copy and hand-edit agent skills (`.agents/skills/`) and behavioral rules (`.agents/rules/` + `.cursor/rules/*.mdc`), leading to hardcoded paths, stale command references, and drift across tools.

`spechatch` should ship ready-made, parameterized SDD skills and rule packs rendered directly from `spechatch.project.yml` via focused CLI commands:

- `spechatch skills list|sync` — manages bundled skills declared in `agents.skills`.
- `spechatch rules list|sync` — manages bundled rule packs (`agents.rule_packs`), the auto-generated `spechatch-command-entrypoints` rule (`commands.entrypoints`), and deterministic `.agents/rules/*.md` → `.cursor/rules/*.mdc` mirroring when `cursor` is in `agents.targets`.
- `spechatch agents list|sync` — convenience umbrella running both `skills` and `rules` together.

## 2. Scope & Non-Goals

### In Scope
- Bundled parameterized skills rendered from `ProjectConfig`:
  - `spechatch-driven-development`
  - `spechatch-context`
  - `spechatch-sync-cursor` (replaces ad-hoc `sync-rules-to-cursor` skills; instructs agents to run `spechatch rules sync` or mirror `.md` → `.mdc` when editing custom rules)
- Bundled parameterized rule packs rendered from `ProjectConfig`:
  - `spechatch-core` (`spechatch-spec-first.md`, `spechatch-roadmap.md`, `spechatch-incubator-lifecycle.md`)
  - `gitflow` (`spechatch-gitflow.md`)
  - `quality-gate` (`spechatch-quality-gate.md`)
  - `release` (`spechatch-release.md`)
- Auto-generated `always_on` rule `spechatch-command-entrypoints.md` whenever `commands.entrypoints` is non-empty.
- Non-destructive sync using `<!-- managed-by: spechatch -->` marker, supporting `--dry-run`, `--diff`, and `--force`.
- Full `.agents/rules/*.md` → `.cursor/rules/*.mdc` mirroring (including project-owned custom rules and pruning deleted `.mdc` mirrors) when `cursor` is in `agents.targets`.
- Retiring the hand-copied `.agents/skills/sync-rules-to-cursor/` in this repository once `spechatch skills sync` generates `.agents/skills/spechatch-sync-cursor/SKILL.md` (avoiding duplicate skill triggers).

### Out of Scope (Deferred to Later Specs)
- `claude` (`.claude/skills/`, `CLAUDE.md`) and `codex` (`AGENTS.md`) target exporters (`v0.4.0`).
- `spechatch new`, `spechatch test`, and `spechatch roadmap sync|diff` (Spec `000003`).

## 3. Acceptance Criteria (EARS)

- [x] **AC-1 (`spechatch skills sync`):** WHEN a user runs `spechatch skills sync`, THE SYSTEM SHALL render every skill configured in `agents.skills` from `spechatch.project.yml` into `.agents/skills/<name>/SKILL.md` (when `antigravity` is in `agents.targets`), stamped with `<!-- managed-by: spechatch -->` and parameterized with the repo's `paths`, `kinds`, `artifacts`, `statuses`, `tests`, and `commands`.
- [x] **AC-2 (`spechatch rules sync`):** WHEN a user runs `spechatch rules sync`, THE SYSTEM SHALL render every enabled pack in `agents.rule_packs` plus `spechatch-command-entrypoints.md` (when `commands.entrypoints` is configured) into `.agents/rules/*.md`, stamped with `<!-- managed-by: spechatch -->`.
- [x] **AC-3 (Cursor Mirroring):** WHEN `cursor` is included in `agents.targets` and `spechatch rules sync` runs, THE SYSTEM SHALL mirror all `.agents/rules/*.md` files (both managed and project-owned) to `.cursor/rules/*.mdc` with identical content, and SHALL remove any `.cursor/rules/*.mdc` file whose corresponding `.agents/rules/*.md` no longer exists.
- [x] **AC-4 (Non-Destructive Sync):** WHEN a target file already exists on disk without `<!-- managed-by: spechatch -->`, THE SYSTEM SHALL refuse to overwrite it and report it as `skipped (unmanaged)` unless `--force` is passed.
- [x] **AC-5 (`--dry-run` & `--diff`):** WHEN `--dry-run` or `--diff` is passed to `skills sync`, `rules sync`, or `agents sync`, THE SYSTEM SHALL compute and display planned `create` / `update` / `unchanged` / `delete` / `skipped` actions (and unified diffs for `--diff`) without modifying any file on disk.
- [x] **AC-6 (`list` Subcommands):** WHEN a user runs `spechatch skills list`, `spechatch rules list`, or `spechatch agents list`, THE SYSTEM SHALL display each configured item and its live status (`synced`, `drifted`, `missing`, or `unmanaged`).
- [x] **AC-7 (Unknown Skill/Pack Error Handling):** WHEN `spechatch.project.yml` references an unknown skill name or unknown rule pack name, THE SYSTEM SHALL return a non-zero exit code with an actionable error listing available built-in names.
- [x] **AC-8 (Dogfooding & Conflict Resolution):** WHEN `uv run spechatch agents sync` runs on this repository, THE SYSTEM SHALL generate `.agents/skills/spechatch-*/SKILL.md`, `.agents/rules/spechatch-*.md`, and mirrored `.cursor/rules/*.mdc`, without overwriting existing project-owned rules in `.agents/rules/`, and `.agents/skills/sync-rules-to-cursor/` SHALL be removed so no duplicate Cursor-sync skill exists.

## 4. Edge Cases, Empty States & Error Handling

- **Missing `spechatch.project.yml`:** All `skills`, `rules`, and `agents` subcommands exit with status `1` and instruct the user to run `spechatch init`.
- **`antigravity` omitted from `agents.targets`:** Skips writing `.agents/` files cleanly without crashing.
- **`cursor` omitted from `agents.targets`:** Skips creating or modifying `.cursor/rules/`.
- **Empty `commands.entrypoints`:** Omits `spechatch-command-entrypoints.md` cleanly.
- **Unchanged files:** Repeated `sync` runs are idempotent (`0` writes when content is already identical).

## 5. Clarifications / Open Questions

- Resolved: Option A selected — `spechatch-sync-cursor` is kept as a bundled skill and replaces `.agents/skills/sync-rules-to-cursor/` in this repository.
- Resolved: Dedicated `spechatch skills` and `spechatch rules` commands plus `spechatch agents` umbrella command.
