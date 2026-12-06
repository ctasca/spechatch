---
id: '000060'
kind: spec
title: 'Universal Agent Compiler Phase A: Canonical IR, Opt-In Config, and Pluggable Target Adapters'
status: done
epic_id: E-0003
version: 0.58.0
authors:
- ctasca
created: '2026-12-06 10:45'
updated: '2026-12-06 11:06'
files:
  - src/spechatch/config.py
  - src/spechatch/agent_compiler.py
  - src/spechatch/agents.py
  - src/spechatch/cli.py
  - docs/project-config-reference.md
tests:
  required: true
  files:
    - tests/test_agent_compiler.py
    - tests/test_readme_docs.py
---

# 000060 — Universal Agent Compiler Phase A: Canonical IR, Opt-In Config, and Pluggable Target Adapters

## 1. Intent & Problem

Every AI coding IDE/agent uses a different directory layout, filename extension, and frontmatter dialect for rules and skills (`.agents/rules/*.md`, `.cursor/rules/*.mdc`, `CLAUDE.md` + `.claude/rules/*.md`, `AGENTS.md`, `.github/copilot-instructions.md` + `.github/instructions/*.instructions.md`). Today `spechatch agents sync` renders bundled SDD packs and Tier 3 `.spechatch/packs/` using target-specific branches inside `agents.py`, with no canonical authoring folder for standalone project rules/skills and no pluggable adapter abstraction for adding new IDEs.

Phase A of Epic `E-0003` introduces:
1. An **explicitly opt-in** `agents.compiler` configuration block (`enabled: false` by default so existing repositories see zero behavioral changes).
2. A typed **Canonical Intermediate Representation** (`CanonicalRule`, `CanonicalSkill`, `EmittedFile`) in `src/spechatch/agent_compiler.py` that loads standalone rules/skills from `agents.compiler.source_dir` (default `.spechatch/agents/{rules,skills}`) alongside bundled SDD packs and Tier 3 `.spechatch/packs/`.
3. A pluggable **`TargetAdapter` registry** covering all 5 existing targets (`antigravity`, `cursor`, `claude`, `codex`, `copilot`) with lossless `scope`/`globs` translation, the **hybrid single-file strategy** (inline `always` rules; native scoped files or compact index table for `glob`/`model`), **deterministic copy (no symlinks)** for multi-file skill bundles (`scripts/`, `references/`, `assets/`) with pointer fallback, and a **Layer 1 security gate** (`security_gate: true`) that aborts compilation if any rule or skill contains `high`/`critical` findings.

## 2. Scope & Non-Goals

### In Scope
- **Opt-In Config (`src/spechatch/config.py` + `docs/project-config-reference.md`):**
  - Add `AgentCompilerConfig` (`enabled: bool = False`, `source_dir: str = ".spechatch/agents"`, `gitignore_targets: bool = False`, `security_gate: bool = True`) as `compiler: AgentCompilerConfig = Field(default_factory=AgentCompilerConfig)` on `AgentsConfig`.
  - Document all new fields in `docs/project-config-reference.md` so schema-to-docs drift tests stay green.
- **Canonical IR & Discovery (`src/spechatch/agent_compiler.py`):**
  - Pydantic models: `CanonicalScope = Literal["always", "glob", "model", "manual"]`, `CanonicalRule`, `CanonicalSkill` (with optional `support_files: dict[str, bytes]` for `scripts/`, `references/`, `assets/`), `EmittedFile`, `CompileResult`.
  - Loader `load_canonical_sources(config, cwd)`:
    - Normalizes existing bundled SDD packs + Tier 3 `.spechatch/packs/` rules/skills into `CanonicalRule` / `CanonicalSkill`.
    - Loads standalone canonical rules (`<source_dir>/rules/*.md`) and skills (`<source_dir>/skills/<name>/SKILL.md` + non-hidden support files), validating frontmatter (`name`, `scope`, `globs`, `description`, `targets`, `priority`) and rejecting path traversal or invalid names.
- **Pluggable `TargetAdapter` Registry (`src/spechatch/agent_compiler.py`):**
  - Abstract base `TargetAdapter` + `ADAPTER_REGISTRY` with 5 built-in adapters:
    - `AntigravityAdapter`: `.agents/rules/<name>.md` (`trigger: always_on | glob | model_decision | manual`), `.agents/skills/<name>/SKILL.md` + copied support files.
    - `CursorAdapter`: `.cursor/rules/<name>.mdc` (`alwaysApply`, `globs`, `description`), `.cursor/skills/<name>/SKILL.md` + copied support files.
    - `ClaudeAdapter`: Hybrid strategy — `scope: always` inlined inside managed markers in `CLAUDE.md`; `scope: glob | model | manual` emitted to `.claude/rules/<name>.md` (with `paths:` for `glob`); `.claude/skills/<name>/SKILL.md` + copied support files.
    - `CodexAdapter`: Hybrid strategy — `scope: always` inlined inside managed markers in `AGENTS.md`; `scope: glob | model | manual` emitted as a compact 1-line-per-rule index table in `AGENTS.md` pointing to `<source_dir>/rules/<name>.md` (or skill pointer to `<source_dir>/skills/<name>/SKILL.md` with helper file note).
    - `CopilotAdapter`: Hybrid strategy — `scope: always` inlined inside managed markers in `.github/copilot-instructions.md`; `scope: glob | model | manual` emitted to `.github/instructions/<name>.instructions.md` (with `applyTo:` for `glob`); `.github/skills/<name>/SKILL.md` + copied support files.
- **Layer 1 Security Gate (`src/spechatch/agent_compiler.py`):**
  - When `config.agents.compiler.security_gate` is `True`, audit every canonical rule body and every skill text/script file using `spechatch.security_audit` checks before emitting any target file; raise `AgentSyncError` (listing findings) on any `high` or `critical` severity finding without writing partial output.
- **Seamless `spechatch agents sync` Integration (`src/spechatch/agents.py`, `src/spechatch/cli.py`):**
  - When `config.agents.compiler.enabled` is `False` (default), `spechatch agents sync` executes the exact legacy path untouched.
  - When `config.agents.compiler.enabled` is `True`, `spechatch agents sync` invokes `compile_and_sync_agents(config, cwd, ...)` supporting `--dry-run`, `--diff`, `--force`, and `--targets`.
- **Tests (`tests/test_agent_compiler.py`):**
  - Verify opt-in isolation (`enabled: false`), canonical rule loading across all 4 scopes (`always`, `glob`, `model`, `manual`), deterministic compilation across all 5 adapters, multi-file skill bundle copy (no symlinks) + `AGENTS.md` pointer fallback, security gate blocking prompt-injection/secrets before writing, and unmanaged user prose preservation in `CLAUDE.md` / `AGENTS.md` / `.github/copilot-instructions.md`.

### Out of Scope
- Additional IDE adapters (`windsurf`, `cline`, `roo`, `continue`), `spechatch agents check` drift guard, and `gitignore_targets: true` per-dev `SPECHATCH_AGENT_TARGETS` (Phase B).
- Brownfield `spechatch agents import` reverse-parsers (Phase C).
- Incubator org pack registry `spechatch agents pull` (Phase D).

## 3. Acceptance Criteria (EARS)

- [x] **AC-1:** **GIVEN** a project where `agents.compiler.enabled` is `false` or omitted in `spechatch.project.yml`, **WHEN** `spechatch agents sync` runs, **THEN** existing bundled and Tier 3 pack sync behavior is 100% unchanged and `.spechatch/agents/` is neither required nor created.
- [x] **AC-2:** **GIVEN** a project with `agents.compiler.enabled: true` and canonical rules for all 4 scopes (`always`, `glob`, `model`, `manual`) plus a multi-file skill (`SKILL.md` + `scripts/helper.py`) in `agents.compiler.source_dir`, **WHEN** `spechatch agents sync` runs for `antigravity`, `cursor`, `claude`, `codex`, and `copilot`, **THEN** every adapter emits deterministic, IDE-native files with lossless scope/glob translation, copied skill support files (zero symlinks) on folder-capable IDEs, and a pointer entry in `AGENTS.md` for Codex.
- [x] **AC-3:** **GIVEN** a project with `agents.compiler.enabled: true` and `security_gate: true` containing a canonical rule or skill with a prompt-injection pattern or leaked secret, **WHEN** `spechatch agents sync` runs, **THEN** compilation aborts with `AgentSyncError` reporting the security finding(s) and writes zero target files.
- [x] **AC-4:** **GIVEN** existing user-authored prose in `CLAUDE.md`, `AGENTS.md`, or `.github/copilot-instructions.md` outside `<!-- spechatch:start --> ... <!-- spechatch:end -->` markers, **WHEN** `spechatch agents sync` compiles rules with `agents.compiler.enabled: true`, **THEN** unmanaged user prose is preserved verbatim while only the managed section is updated, and `make check` + `spechatch verify` pass with 0 issues.

## 4. Edge Cases, Empty States & Error Handling

- **Missing `source_dir` when `enabled: true`:** If `agents.compiler.source_dir` does not exist yet on disk, treat standalone rules/skills as empty and still compile configured bundled + Tier 3 packs cleanly without error.
- **Invalid canonical frontmatter:** If a rule declares `scope: glob` without non-empty `globs`, or uses an unknown `scope` or unsafe `name` (containing `/` or `..`), fail fast with a clear `AgentSyncError` naming the offending file.
- **Target filtering (`targets: [cursor, claude]`):** A rule or skill specifying `targets` is only emitted by matching adapters; `targets: [all]` (default) emits to every active target.
- **Deterministic ordering & cross-platform line endings:** Rules are sorted by `(priority, name)` and emitted with LF (`\n`) endings so macOS, Linux, and Windows produce identical byte output.

## 5. Clarifications / Open Questions

None — all architectural decisions were resolved in `BS-0005` and `E-0003`.
