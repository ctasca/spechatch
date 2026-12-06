---
id: '000062'
kind: spec
title: 'Universal Agent Compiler Phase C: Brownfield Rule & Skill Importer (spechatch agents import)'
status: done
epic_id: E-0003
depends_on:
- '000061'
version: 0.60.0
authors:
- ctasca
created: '2026-12-06 12:22'
updated: '2026-12-06 12:34'
files:
  - src/spechatch/agent_compiler.py
  - src/spechatch/cli.py
  - docs/cli-reference.md
tests:
  required: true
  files:
    - tests/test_agent_compiler.py
    - tests/test_readme_docs.py
---

# 000062 — Universal Agent Compiler Phase C: Brownfield Rule & Skill Importer (`spechatch agents import`)

## 1. Intent & Problem

Brownfield repositories adopting the Universal Agent Compiler (`E-0003`) already have handwritten rules and skills scattered across IDE-specific locations (`.cursor/rules/*.mdc`, `.agents/rules/*.md`, `CLAUDE.md`, `.claude/rules/*.md`, `.github/copilot-instructions.md`, `.github/instructions/*.instructions.md`, `.windsurf/rules/*.md`, `.clinerules/*.md`, `.roo/rules/*.md`, `.continue/rules/*.md`, and skill folders). Migrating them manually into `agents.compiler.source_dir` (`.spechatch/agents/{rules,skills}`) is tedious and error-prone.

Phase C adds `spechatch agents import [--from auto|antigravity|cursor|claude|copilot|windsurf|cline|roo|continue] [--dry-run] [--force]` to reverse-parse existing IDE rule and skill files into normalized canonical Markdown files under `agents.compiler.source_dir`, skipping already-managed `<!-- managed-by: spechatch -->` files by default, deduplicating identical rules across IDEs, and running the Layer 1 security gate before writing.

## 2. Scope & Non-Goals

### In Scope
- **Reverse-Parsers in `src/spechatch/agent_compiler.py`:**
  - `ImportItemResult(BaseModel)` & `ImportReport(BaseModel)` capturing imported, deduplicated, skipped-managed, and skipped-existing items.
  - `import_agent_sources(config, cwd, *, source="auto", dry_run=False, force=False) -> ImportReport`:
    - Supports `--from auto` (scans all known IDE locations in deterministic priority order: `antigravity`, `cursor`, `claude`, `copilot`, `windsurf`, `cline`, `roo`, `continue`) or a single explicit IDE name.
    - Parses IDE-native frontmatter into canonical `CanonicalRule` (`always` / `glob` / `model` / `manual`, `globs`, `description`) and `CanonicalSkill` (`SKILL.md` + non-hidden support files copied deterministically, zero symlinks):
      - `antigravity`: `.agents/rules/*.md` (`trigger`, `globs`, `description`) + `.agents/skills/<name>/SKILL.md`
      - `cursor`: `.cursor/rules/*.mdc` (`alwaysApply`, `globs`, `description`) + `.cursor/skills/<name>/SKILL.md`
      - `claude`: `CLAUDE.md` (only unmanaged user prose outside `<!-- spechatch:start --> ... <!-- spechatch:end -->` imported as `claude-instructions.md` when non-empty) + `.claude/rules/*.md` (`paths`, `description`) + `.claude/skills/<name>/SKILL.md`
      - `copilot`: `.github/copilot-instructions.md` (unmanaged prose outside markers as `copilot-instructions.md`) + `.github/instructions/*.instructions.md` (`applyTo`, `description`) + `.github/skills/<name>/SKILL.md`
      - `windsurf`: `.windsurf/rules/*.md` (`trigger`, `globs`, `description`)
      - `cline`: `.clinerules/*.md` (`paths`, `description`)
      - `roo`: `.roo/rules/*.md`
      - `continue`: `.continue/rules/*.md` (`alwaysApply`, `globs`, `description`)
    - **Skips `<!-- managed-by: spechatch -->` files** so already-generated files (like bundled `spechatch-spec-first.md`) are not re-imported as custom standalone rules.
    - **Deduplicates identical rules** (same normalized `name` or identical normalized body hash across multiple IDEs, e.g. `.agents/rules/foo.md` mirrored to `.cursor/rules/foo.mdc`) cleanly so only one canonical file is written.
    - **Security gate:** When `config.agents.compiler.security_gate` is `True`, runs `audit_canonical_sources()` on all discovered rules/skills before writing; aborts with `AgentSyncError` on `high`/`critical` findings without writing any files.
    - **Safe overwrite:** Never overwrites an existing file in `agents.compiler.source_dir` unless `--force` is passed (reports `skipped_existing`).
    - **Dry-run preview (`--dry-run`):** Reports all planned canonical files and skipped/deduplicated items without modifying disk.
- **CLI Integration (`src/spechatch/cli.py` + `docs/cli-reference.md`):**
  - Add `spechatch agents import [--from SOURCE] [--dry-run] [--force]` subcommand and regenerate `docs/cli-reference.md`.
- **Tests (`tests/test_agent_compiler.py`):**
  - Test brownfield import from `.cursor/rules/*.mdc`, `.agents/rules/*.md`, `CLAUDE.md` + `.claude/rules/*.md`, `.github/instructions/*.instructions.md`, and `.windsurf/rules/*.md` into `.spechatch/agents/`, followed by `spechatch agents sync` and `spechatch agents check` (exit `0`).
  - Test deduplication across mirrored IDEs (`.agents/rules/` + `.cursor/rules/`) and skipping `<!-- managed-by: spechatch -->` files.
  - Test `--dry-run` (zero disk writes), `--force` overwrite behavior, and security gate blocking malicious imported rules before writing.

### Out of Scope
- Deleting original IDE files during import (import is non-destructive; `spechatch agents sync` overwrites managed targets or `gitignore_targets: true` ignores them).
- Incubator org pack registry `spechatch agents pull` (Phase D).

## 3. Acceptance Criteria (EARS)

- [x] **AC-1:** **GIVEN** a brownfield repository containing handwritten `.cursor/rules/*.mdc`, `.claude/rules/*.md`, `.github/instructions/*.instructions.md`, and `.windsurf/rules/*.md` files (plus a multi-file skill folder), **WHEN** `spechatch agents import` runs followed by `spechatch agents sync` and `spechatch agents check`, **THEN** all unmanaged rules and skills are normalized into `agents.compiler.source_dir`, recompiled deterministically across configured targets, and `spechatch agents check` exits `0`.
- [x] **AC-2:** **GIVEN** a repository with identical mirrored rules in `.agents/rules/foo.md` and `.cursor/rules/foo.mdc` plus a `<!-- managed-by: spechatch -->` file, **WHEN** `spechatch agents import` runs, **THEN** the managed file is skipped and `foo` is deduplicated into a single canonical `.spechatch/agents/rules/foo.md` file.
- [x] **AC-3:** **GIVEN** a brownfield IDE rule containing a prompt-injection payload or leaked secret while `security_gate: true`, **WHEN** `spechatch agents import` runs, **THEN** import aborts with `AgentSyncError` and writes zero files to `agents.compiler.source_dir`.
- [x] **AC-4:** **GIVEN** `--dry-run` is passed to `spechatch agents import`, **WHEN** the command runs, **THEN** it previews planned imports without creating or modifying any files on disk, and `make check` + `spechatch verify` pass with 0 issues.

## 4. Edge Cases, Empty States & Error Handling

- **Empty / nothing to import:** Exits `0` with a clear message (`No unmanaged IDE rules or skills found to import.`).
- **Unsafe filenames in brownfield repos:** Non-conforming filenames (e.g. `My Rule File.mdc`) are safely slugified (`my-rule-file`) into valid canonical names matching `^[a-z0-9][a-z0-9_-]*$`.
- **Existing canonical file collision:** Skips existing files in `agents.compiler.source_dir` with `skipped_existing` unless `--force` is passed.

## 5. Clarifications / Open Questions

None — all requirements were resolved in `BS-0005` and `E-0003`.
