---
id: E-0003
kind: epic
title: Universal Agent Rules and Skills Compiler
status: done
version: 0.61.0
authors:
- ctasca
created: '2026-12-06 10:38'
updated: '2026-12-06 12:53'
tests:
  required: true
  files:
    - tests/test_agent_compiler.py
    - tests/test_incubator_org_packs.py
promoted_from: BS-0005
---

# E-0003 — Universal Agent Rules and Skills Compiler

> *Think of it as USB-C for AI agent rules & skills — write once, compile to every IDE.*

## 1. Goal

Eliminate IDE-specific duplication and silent drift across AI coding agent rules and skills (Antigravity, Cursor, Claude Code, Codex, VS Code / GitHub Copilot, Windsurf, Cline, Roo Code, Continue) by introducing an **explicitly opt-in Universal Agent Compiler** (`agents.compiler.enabled: true` in `spechatch.project.yml`).

Teams and solo developers author project-specific rules and skills **once** in a canonical directory (`agents.compiler.source_dir`, defaulting to `.spechatch/agents/{rules,skills}`), alongside bundled SDD packs and Tier 3 `.spechatch/packs/`, and compile them deterministically into every configured IDE's native format — with built-in Layer 1 security scanning, brownfield import, optional zero-clutter local-compile mode (`gitignore_targets: true`), and optional Incubator org-pack distribution.

## 2. Scope & Non-Goals

### In Scope
- **Explicit Opt-In & Zero Breaking Changes:** `agents.compiler.enabled` defaults to `false`; existing `spechatch.project.yml` configurations and `spechatch agents sync` workflows remain 100% unchanged unless explicitly enabled.
- **Phase A — Canonical IR & Pluggable `TargetAdapter` Registry:**
  - Typed Intermediate Representation (`CanonicalRule`, `CanonicalSkill`, `EmittedFile`) in `src/spechatch/agent_compiler.py`.
  - Pure `TargetAdapter` implementations for all 5 existing targets (`antigravity`, `cursor`, `claude`, `codex`, `copilot`), unifying bundled SDD packs, Tier 3 `.spechatch/packs/`, and standalone canonical files from `agents.compiler.source_dir`.
  - Hybrid single-file strategy (`scope: always` inlined in managed markers; `scope: glob` / `model` emitted as native scoped files or compact index tables on single-file-only targets).
  - Deterministic copy (no symlinks) for multi-file skill bundles (`scripts/`, `references/`, `assets/`) with pointer fallback for single-file targets, gated by Layer 1 `spechatch security audit` (`ai-rules` checks).
- **Phase B — Expanded IDE Adapters, Drift Guard & Local-Compile Mode:**
  - New `TargetAdapter`s for `windsurf`, `cline`, `roo`, and `continue`.
  - `spechatch agents check` (and `spechatch verify --staged` drift check) catching hand-edits to compiled target files in committed mode (`gitignore_targets: false`).
  - Zero-clutter local-compile mode (`gitignore_targets: true`) with per-developer `SPECHATCH_AGENT_TARGETS` in `SpechatchSettings` (`--targets` → `.spechatch/.env` → `~/.config/spechatch/.env` → `agents.targets`).
- **Phase C — Brownfield Import (`spechatch agents import`):**
  - Reverse-parsers importing existing `.cursor/rules/*.mdc`, `CLAUDE.md`, `.claude/rules/*.md`, `.github/copilot-instructions.md`, `.github/instructions/*.instructions.md`, `.agents/rules/*.md`, and `.windsurf/rules/*.md` into `agents.compiler.source_dir` with `--dry-run` preview and deduplication.
- **Phase D — Incubator Org Pack Registry (Optional):**
  - Versioned org-level canonical rule/skill bundles hosted on the Incubator API (`POST/GET /api/spechatch/v1/orgs/packs`) with `spechatch agents pull`.

### Out of Scope
- Replacing or breaking existing `.spechatch/packs/` Tier 3 named bundles (both coexist as compiler inputs).
- Using filesystem symlinks by default (avoided for Windows and IDE file-watcher compatibility).
- Modifying unmanaged user prose outside `<!-- spechatch:start --> ... <!-- spechatch:end -->` markers in shared files like `CLAUDE.md`, `AGENTS.md`, or `.github/copilot-instructions.md`.

## 3. Shared Architecture & Contracts

### 3.1. `spechatch.project.yml` Configuration Schema (`AgentCompilerConfig`)

```yaml
agents:
  targets: [antigravity, cursor, claude, codex, copilot]
  skills: [spechatch-driven-development, spechatch-context]
  rule_packs: [spechatch-core, acceptance-criteria]
  pack_dirs: [.spechatch/packs]
  marketplaces: [anthropics/skills, vercel-labs/agent-skills]
  compiler:
    enabled: false                  # explicit opt-in (default: false)
    source_dir: .spechatch/agents   # canonical {rules,skills} directory
    gitignore_targets: false        # true = don't commit IDE folders; compile locally per dev
    security_gate: true             # run Layer 1 ai-rules security audit before emitting
```

### 3.2. Canonical Frontmatter Contract (`CanonicalRule` / `CanonicalSkill`)

```yaml
---
name: python-strict-typing
kind: rule                  # rule | skill
scope: glob                 # always | model | glob | manual
globs: ["**/*.py"]          # required when scope == glob
description: Enforce strict mypy typing across Python modules
targets: [all]              # optional filter, e.g. [cursor, claude] or [all]
priority: 50                # deterministic ordering for single-file targets
---
```

### 3.3. Compiler Pipeline Invariants

1. **Unified Inputs:** Bundled SDD packs + Tier 3 `.spechatch/packs/` + standalone canonical files from `agents.compiler.source_dir` all normalize into `list[CanonicalRule]` and `list[CanonicalSkill]`.
2. **Security-First Emission:** Every rule and skill file (including `scripts/`, `references/`, `assets/`) is audited via `spechatch.security_audit` before any target file is written; `high`/`critical` findings abort compilation unless explicitly bypassed.
3. **Deterministic Output:** Identical inputs always produce byte-for-byte identical target files across macOS, Linux, and Windows (LF line endings, sorted keys/priorities, `<!-- managed-by: spechatch -->` markers).
4. **Target Resolution Precedence (`SPECHATCH_AGENT_TARGETS`):**
   - When `gitignore_targets: true`: `--targets` CLI flag → `.spechatch/.env` → `~/.config/spechatch/.env` → `agents.targets` in `spechatch.project.yml`.
   - When `gitignore_targets: false`: always compile the full `agents.targets` from `spechatch.project.yml` unless `--targets` is explicitly passed on the CLI.

## 4. Integration Acceptance Criteria

- [x] **AC-1:** **GIVEN** a repository with `agents.compiler.enabled: false` (or `compiler:` omitted), **WHEN** `spechatch agents sync` runs, **THEN** existing bundled/Tier-3 pack sync behavior is 100% unchanged and zero new directories are required or created.
- [x] **AC-2:** **GIVEN** a repository with `agents.compiler.enabled: true` and canonical rules (`always`, `glob`, `model`, `manual`) plus a multi-file skill bundle in `agents.compiler.source_dir`, **WHEN** `spechatch agents sync` runs across `antigravity`, `cursor`, `claude`, `codex`, `copilot`, `windsurf`, `cline`, `roo`, and `continue`, **THEN** every target receives deterministic, IDE-native files with lossless scope/glob translation and zero symlinks.
- [x] **AC-3:** **GIVEN** a canonical rule or skill containing a prompt-injection or leaked-secret finding, **WHEN** `spechatch agents sync` or `spechatch agents import` runs with `security_gate: true`, **THEN** compilation fails cleanly before writing target files and reports the security audit findings.
- [x] **AC-4:** **GIVEN** a repository with `gitignore_targets: true` and a developer with `SPECHATCH_AGENT_TARGETS=cursor,claude` in `~/.config/spechatch/.env`, **WHEN** `spechatch agents sync` runs, **THEN** generated IDE paths are ensured in `.gitignore` and only `cursor` and `claude` target files are compiled locally.
- [x] **AC-5:** **GIVEN** a brownfield repository containing existing `.cursor/rules/*.mdc`, `CLAUDE.md`, or `.github/instructions/*.instructions.md` files, **WHEN** `spechatch agents import` runs followed by `spechatch agents sync` and `spechatch agents check`, **THEN** rules are normalized into `agents.compiler.source_dir`, recompiled deterministically across all configured targets, and `spechatch agents check` exits 0 with zero drift.

## Origin

> Promoted from `BS-0005` ([specs/brainstorms/BS-0005-universal-agent-rules-and-skills-compiler.md](specs/brainstorms/BS-0005-universal-agent-rules-and-skills-compiler.md)) on 2026-12-06 10:38.
