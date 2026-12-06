---
id: '000061'
kind: spec
title: 'Universal Agent Compiler Phase B: Windsurf/Cline/Roo/Continue Adapters, Drift Check, and Local-Compile Mode'
status: done
epic_id: E-0003
depends_on:
- '000060'
version: 0.59.0
authors:
- ctasca
created: '2026-12-06 11:19'
updated: '2026-12-06 11:49'
files:
  - src/spechatch/agent_compiler.py
  - src/spechatch/settings.py
  - src/spechatch/verify.py
  - src/spechatch/cli.py
  - .env.example
  - README.md
  - docs/cli-reference.md
tests:
  required: true
  files:
    - tests/test_agent_compiler.py
    - tests/test_readme_docs.py
---

# 000061 — Universal Agent Compiler Phase B: Windsurf/Cline/Roo/Continue Adapters, Drift Check, and Local-Compile Mode

## 1. Intent & Problem

Phase A (`000060`) established the opt-in Universal Agent Compiler IR (`CanonicalRule` / `CanonicalSkill`), Layer 1 security gate, and `ADAPTER_REGISTRY` for 5 targets (`antigravity`, `cursor`, `claude`, `codex`, `copilot`). To deliver full team-grade value under Epic `E-0003`, three capabilities are still needed:

1. **Broader IDE Coverage:** Developers also use **Windsurf**, **Cline**, **Roo Code**, and **Continue** — each with its own rules folder and frontmatter conventions.
2. **Deterministic Drift Guard (`spechatch agents check` & `spechatch verify`):** In committed mode (`gitignore_targets: false`), if someone hand-edits a compiled IDE file (e.g. `.cursor/rules/foo.mdc`) without updating the canonical source, CI and pre-commit should detect and report the drift before merge.
3. **Zero-Clutter Local-Compile Mode (`gitignore_targets: true` + `SPECHATCH_AGENT_TARGETS`):** Teams that don't want 5–9 IDE directories committed in Git need `spechatch agents sync` to automatically ensure generated IDE target paths are listed in `.gitignore` and resolve each developer's personal IDE list from `SPECHATCH_AGENT_TARGETS` (`--targets` → `.spechatch/.env` → `~/.config/spechatch/.env` → `agents.targets`).

## 2. Scope & Non-Goals

### In Scope
- **4 New `TargetAdapter`s in `src/spechatch/agent_compiler.py` (`ADAPTER_REGISTRY` → 9 targets total):**
  - `WindsurfAdapter` (`windsurf`): `.windsurf/rules/<name>.md` (`trigger: always_on | glob | model_decision | manual`, `globs`, `description`) + skill pointer section in `.windsurf/rules/spechatch-skills-index.md` when skills are present.
  - `ClineAdapter` (`cline`): `.clinerules/<name>.md` (`paths:` for `glob`, `description` if present, `<!-- managed-by: spechatch -->`) + skill pointer section in `.clinerules/spechatch-skills-index.md` when skills are present.
  - `RooAdapter` (`roo`): `.roo/rules/<name>.md` (clean Markdown with `<!-- managed-by: spechatch -->` + glob/description header) + skill pointer section in `.roo/rules/spechatch-skills-index.md` when skills are present.
  - `ContinueAdapter` (`continue`): `.continue/rules/<name>.md` (`alwaysApply: true|false`, `globs`, `description`, `<!-- managed-by: spechatch -->`) + skill pointer section in `.continue/rules/spechatch-skills-index.md` when skills are present.
- **Per-Developer Target Setting (`src/spechatch/settings.py`, `.env.example`, `README.md`):**
  - Add `agent_targets: str | None = None` (`SPECHATCH_AGENT_TARGETS`) to `SpechatchSettings` and `_OptionalSettingsFields`.
  - Document `SPECHATCH_AGENT_TARGETS` in `.env.example` and `README.md`.
  - Helper `resolve_compiler_targets(config, cwd, *, cli_targets=None, global_env=None) -> list[str]`:
    - When `gitignore_targets: true`: `--targets` CLI flag → `SPECHATCH_AGENT_TARGETS` (via `load_settings(cwd=cwd, global_env=global_env)` covering process env, `.spechatch/.env`, `~/.config/spechatch/.env`) → `config.agents.targets`.
    - When `gitignore_targets: false`: `--targets` CLI flag → `config.agents.targets` (so committed repos stay deterministic across all teammates).
- **Zero-Clutter `.gitignore` Sync (`gitignore_targets: true`):**
  - Each `TargetAdapter` declares its `gitignore_patterns: tuple[str, ...]` (e.g. `.cursor/rules/`, `.cursor/skills/`, `.windsurf/rules/`, `.clinerules/`, `.roo/rules/`, `.continue/rules/`, `CLAUDE.md`, `AGENTS.md`, etc.).
  - When `agents.compiler.enabled: true` and `gitignore_targets: true` and not `dry_run`, `compile_and_sync_agents()` idempotently ensures a managed `# spechatch-agent-targets` block in `.gitignore` covering the compiled target patterns.
- **Drift Detection (`spechatch agents check` & `verify_repository()`):**
  - Add `check_agent_compiler_drift(config, cwd, *, targets=None, global_env=None) -> list[str]` in `src/spechatch/agent_compiler.py` returning drifted/missing relative file paths without mutating disk.
  - Add `spechatch agents check [--targets ...]` CLI subcommand (exit `0` if clean or compiler disabled; exit `1` with drifted file list when out of sync) and regenerate `docs/cli-reference.md`.
  - Hook `check_agent_compiler_drift` into `verify_repository()` in `src/spechatch/verify.py` when `config.agents.compiler.enabled` is `True` and `gitignore_targets` is `False` (severity `error` in `strict` mode, `warning` in `advisory` mode).
- **Tests (`tests/test_agent_compiler.py`):**
  - Verify all 4 new adapters (`windsurf`, `cline`, `roo`, `continue`) emit deterministic IDE-native files.
  - Verify `spechatch agents check` + `verify_repository()` detect hand-edited target drift and pass cleanly after `spechatch agents sync`.
  - Verify `gitignore_targets: true` updates `.gitignore` idempotently and respects `SPECHATCH_AGENT_TARGETS` from `.spechatch/.env` / `~/.config/spechatch/.env` while `gitignore_targets: false` ignores `SPECHATCH_AGENT_TARGETS` unless `--targets` is explicitly passed.

### Out of Scope
- Brownfield `spechatch agents import` reverse-parsers (Phase C).
- Incubator org pack registry `spechatch agents pull` (Phase D).

## 3. Acceptance Criteria (EARS)

- [x] **AC-1:** **GIVEN** a project with `agents.compiler.enabled: true` and canonical rules (`always`, `glob`, `model`, `manual`) plus a skill, **WHEN** `spechatch agents sync` runs for `windsurf`, `cline`, `roo`, and `continue`, **THEN** each adapter emits deterministic, IDE-native files under `.windsurf/rules/`, `.clinerules/`, `.roo/rules/`, and `.continue/rules/` respectively.
- [x] **AC-2:** **GIVEN** a project with `agents.compiler.enabled: true` and `gitignore_targets: false` where a compiled target file is hand-edited, **WHEN** `spechatch agents check` or `spechatch verify` runs, **THEN** drift is detected (exit `1` in `strict` mode) and cleared to exit `0` after re-running `spechatch agents sync`.
- [x] **AC-3:** **GIVEN** a project with `agents.compiler.enabled: true` and `gitignore_targets: true` and `SPECHATCH_AGENT_TARGETS=cursor,windsurf` in `~/.config/spechatch/.env` (or `.spechatch/.env`), **WHEN** `spechatch agents sync` runs, **THEN** only `cursor` and `windsurf` files are compiled locally and their target patterns are idempotently added to `.gitignore`.
- [x] **AC-4:** **GIVEN** a project with `agents.compiler.enabled: true` and `gitignore_targets: false` while `SPECHATCH_AGENT_TARGETS=cursor` is set in the environment, **WHEN** `spechatch agents sync` runs without `--targets`, **THEN** all `agents.targets` from `spechatch.project.yml` are compiled (preventing one developer from omitting teammates' committed IDE files), and `make check` + `spechatch verify` pass with 0 issues.

## 4. Edge Cases, Empty States & Error Handling

- **`spechatch agents check` when `compiler.enabled: false`:** Prints a concise informational message and exits `0` without failing legacy repositories.
- **`.gitignore` idempotency:** Re-running `spechatch agents sync` with `gitignore_targets: true` never duplicates entries in `.gitignore` and preserves all existing user `.gitignore` rules.
- **Unknown target in `SPECHATCH_AGENT_TARGETS`:** Raises `AgentSyncError` naming the unknown target and listing all 9 valid targets.

## 5. Clarifications / Open Questions

None — all design decisions were resolved in `BS-0005` and `E-0003`.
