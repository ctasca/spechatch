---
id: BS-0005
kind: brainstorm
title: Universal Agent Rules and Skills Compiler
status: done
authors:
- ctasca
created: 2026-12-05 10:24
updated: 2026-12-06 10:38
tests:
  required: false
promoted_to: E-0003
---
# BS-0005 — Universal Agent Rules and Skills Compiler

> *Think of it as USB-C for AI agent rules & skills — write once, compile to every IDE.*

## 1. Problem

Adding rules, instructions, and skills for AI coding agents today feels like the pre-USB-C mobile phone charger era: every IDE and agent platform invented its own directory layout, filename extension, frontmatter dialect, and aggregation strategy.

| IDE / Agent | Rules Location | Skills Location | Activation / Scope Frontmatter |
| :--- | :--- | :--- | :--- |
| **Antigravity** | `.agents/rules/*.md` | `.agents/skills/<name>/SKILL.md` | `trigger: always_on \| model_decision \| glob`, `globs`, `description` |
| **Cursor** | `.cursor/rules/*.mdc` | `.cursor/skills/<name>/SKILL.md` | `alwaysApply: true \| false`, `globs`, `description` |
| **Claude Code** | `CLAUDE.md`, `.claude/rules/*.md` | `.claude/skills/<name>/SKILL.md` | `paths: [...]` / managed sections in `CLAUDE.md` |
| **Codex (OpenAI)** | `AGENTS.md` | `.agents/skills/<name>/SKILL.md` | Markdown sections in `AGENTS.md` |
| **VS Code / Copilot** | `.github/copilot-instructions.md`, `.github/instructions/*.instructions.md` | `.github/skills/<name>/SKILL.md` | `applyTo: "**/*.py"` |
| **Windsurf** | `.windsurfrules`, `.windsurf/rules/*.md` | — | `trigger: always_on \| glob \| model_decision \| manual` |
| **Cline / Roo Code** | `.clinerules/*.md`, `.roo/rules/*.md` | — | Plain Markdown / mode-scoped folders |
| **Continue** | `.continue/rules/*.md` | — | `globs`, `alwaysApply`, `description` |

### Why This Hurts Teams & Solo Developers

1. **Duplication & silent drift:** A developer updates `.cursor/rules/api.mdc`, forgets `CLAUDE.md` and `.github/instructions/api.instructions.md`, and teammates on different IDEs get contradictory agent behavior.
2. **IDE lock-in & PR clutter:** Repos end up committing 5–8 overlapping agent directories (`.agents/`, `.cursor/`, `.claude/`, `.github/instructions/`, `AGENTS.md`, `CLAUDE.md`, `.windsurf/`) just so everyone's preferred tool works.
3. **Painful brownfield adoption:** Teams already have rules scattered across `.cursor/rules/` or `CLAUDE.md` with no automated way to normalize or migrate them to a single canonical source.
4. **Security blind spots:** Rules copied from blog posts or third-party repos bypass security checks (prompt injection, hidden Unicode, dangerous shell commands) when dropped directly into IDE-specific folders.

`spechatch` already has ~60% of the foundation (`agents.py` renders 5 targets, Tier 3 `.spechatch/packs/`, `agents market`, and Layer 1 `security audit`). Formalizing a **Universal Agent Rules & Skills Compiler** turns `spechatch` into the "USB-C standard" for AI coding agent configuration — and creates a compelling standalone entry ramp even for teams not yet using full SDD.

---

## 2. Options Considered

1. **Option A — Keep Current Multi-Target Syncer (Incremental Only):**
   - Keep `agents.py` focused on bundled SDD packs + `.spechatch/packs/` custom packs, adding new IDEs via ad-hoc `if target == ...` branches.
   - *Pros:* Smallest short-term diff.
   - *Cons:* Hard to scale past 5 targets; no canonical project-owned authoring directory for arbitrary non-pack rules; no brownfield import; no zero-clutter gitignored local-compile mode; high maintenance burden as IDE formats evolve.

2. **Option B — External Wrapper / Separate Tool:**
   - Build a standalone package (`agent-sync` or similar) separate from `spechatch`.
   - *Pros:* Independent branding.
   - *Cons:* Splits engineering effort, loses synergy with `spechatch.project.yml`, `spechatch security audit`, `spechatch verify --staged`, `spechatch agents market`, and the Incubator server.

3. **Option C — First-Class Universal Agent Rules & Skills Compiler Inside `spechatch` (Canonical IR + Pluggable Target Adapters + Import + Optional Zero-Clutter Mode):**
   - Elevate a single canonical authoring directory (e.g. `.spechatch/agents/{rules,skills}/`, backward-compatible with `.spechatch/packs/`) backed by a typed Intermediate Representation (`CanonicalRule` / `CanonicalSkill`) and pure per-IDE `TargetAdapter` classes.
   - *Pros:*
     - Write every project rule and skill **once** in one uniform format; compile deterministically to any supported IDE.
     - Adding a new IDE (Windsurf, Cline, Roo Code, Continue, Aider, Gemini CLI) becomes a small, self-contained adapter class + unit tests.
     - Enables **two-way brownfield import** (`spechatch agents import`), **zero-clutter local-compile mode** (`gitignore_targets: true`), **automatic pre-compile security auditing**, and **optional Incubator-hosted org registries** (`spechatch agents pull`).
   - *Cons:* Requires designing a clean IR schema and migration path from existing `.agents/rules/` + `.spechatch/packs/`.

---

## 3. Recommendation

Pursue **Option C** as a phased Epic (promotable via `spechatch promote BS-0005 --to epic`).

### 3.1. Opt-In Activation, Canonical Source of Truth & IR Schema

- **Explicit Opt-In (Zero Breaking Changes):** This compiler MUST be explicitly enabled in `spechatch.project.yml` via `agents.compiler.enabled: true` (defaulting to `false`). Existing `agents:` fields (`targets`, `skills`, `rule_packs`, `pack_dirs`, `marketplaces`) remain 100% valid; when `compiler.enabled` is `false` or omitted, `spechatch agents sync` and all existing pack/rule/skill workflows behave identically to today.

```yaml
# spechatch.project.yml (opt-in snippet — existing fields stay untouched)
agents:
  targets: [antigravity, cursor, claude, codex, copilot]
  skills: [spechatch-driven-development, spechatch-context]
  rule_packs: [spechatch-core, acceptance-criteria]
  pack_dirs: [.spechatch/packs]
  marketplaces: [anthropics/skills, vercel-labs/agent-skills]
  compiler:
    enabled: true                   # explicit opt-in (default: false)
    source_dir: .spechatch/agents   # optional; defaults to .spechatch/agents/{rules,skills}
    gitignore_targets: false        # true = don't commit IDE folders; each dev compiles locally
```

- **Canonical Authoring Directory:** When enabled, every repository authors its project-specific rules and skills in one canonical location configured via `agents.compiler.source_dir` (defaulting to `.spechatch/agents`, containing `rules/*.md` and `skills/<name>/SKILL.md`), alongside any bundled or marketplace packs configured in `spechatch.project.yml`:

```yaml
---
name: python-strict-typing
kind: rule                  # rule | skill
scope: glob                 # always | model | glob | manual
globs: ["**/*.py"]          # required when scope == glob
description: Enforce strict mypy typing and pydantic-settings across Python modules
targets: [all]              # optional filter, e.g. [cursor, claude] or [all]
priority: 50                # optional deterministic ordering for single-file targets (CLAUDE.md / AGENTS.md)
---
Always annotate function signatures with explicit Python 3.11+ type hints...
```

### 3.2. Lossless Scope & Glob Translation Matrix

Each IDE target is implemented as a pure `TargetAdapter` subclass (`emit_rule`, `emit_skill`, `parse_existing` for import):

| Canonical `scope` | Antigravity | Cursor (`.mdc`) | Claude Code | Codex | VS Code / Copilot | Windsurf |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| `always` | `trigger: always_on` | `alwaysApply: true` | Managed block in `CLAUDE.md` | Managed block in `AGENTS.md` | Managed block in `.github/copilot-instructions.md` | `trigger: always_on` |
| `glob` | `trigger: glob` + `globs:` | `alwaysApply: false` + `globs:` | `.claude/rules/<name>.md` (`paths:`) | Scoped section in `AGENTS.md` | `.github/instructions/<name>.instructions.md` (`applyTo:`) | `trigger: glob` + `globs:` |
| `model` | `trigger: model_decision` + `description:` | `alwaysApply: false` + `description:` | `.claude/rules/<name>.md` | Section in `AGENTS.md` | `.github/instructions/<name>.instructions.md` | `trigger: model_decision` |
| `manual` | `trigger: manual` | `alwaysApply: false` (no globs/desc) | `.claude/commands/` or skill | Skill reference | Prompt file / skill | `trigger: manual` |

### 3.3. Two Team Distribution Modes (Zero IDE Clutter Option)

Configure under `agents:` in `spechatch.project.yml`:

- **Committed mode (`gitignore_targets: false`, default):** Generated IDE files are committed to Git; `spechatch verify --staged` (and `spechatch agents check`) fails in `strict` mode if someone hand-edits a generated file without updating the canonical source.
- **Local-compile mode (`gitignore_targets: true`):** Only `.spechatch/agents/` and `spechatch.project.yml` are committed to Git; generated IDE paths (`.cursor/rules/`, `.claude/`, `.agents/`, `.github/instructions/`, etc.) are added to `.gitignore`. Each developer configures their personal IDE preference once (`spechatch agents target set cursor` in `~/.config/spechatch/` or `.spechatch/.env`) and `spechatch agents sync` (or a Git `post-checkout` hook) compiles only *their* IDE's files locally.
  - Result: Alice uses Cursor, Bob uses Claude Code, Carlo uses Antigravity, Dave uses Copilot — **zero IDE clutter in Git PRs, 100% identical rules for everyone**.

### 3.4. Security, Import & Org Registry Synergy

- **Brownfield Import (`spechatch agents import [--from cursor|claude|copilot|antigravity|windsurf|auto]`):** Scans existing IDE rule/skill files, normalizes frontmatter into `.spechatch/agents/`, deduplicates identical rules, and previews a diff before writing (`--dry-run`).
- **Compile-Time Security Gate:** Every rule/skill compiled or imported runs through Layer 1 `spechatch security audit` (`ai-rules` checks: prompt injection, hidden Unicode/bidi chars, dangerous shell patterns, leaked secrets) before emitting target files.
- **Optional Incubator Org Registry (`spechatch agents pull`):** Teams running the `spechatch` Incubator can publish versioned org-wide canonical rules/skills so all company repositories pull updates with one command (`spechatch agents pull && spechatch agents sync`).

### 3.5. Suggested Phased Delivery

- **Phase A — Canonical IR & Adapter Refactor:** Define `CanonicalRule` / `CanonicalSkill` models, extract existing 5 targets (`antigravity`, `cursor`, `claude`, `codex`, `copilot`) into a clean `TargetAdapter` registry, and support `.spechatch/agents/{rules,skills}/` alongside existing `.spechatch/packs/`.
- **Phase B — Expanded IDE Adapters & Drift Guard:** Add adapters for `windsurf`, `cline`, `roo`, and `continue`; add `spechatch agents check` (and `verify --staged` drift check) plus `gitignore_targets: true` local-compile mode with per-developer target preference.
- **Phase C — Brownfield Import (`spechatch agents import`):** Reverse-parsers for `.cursor/rules/*.mdc`, `CLAUDE.md`, `.github/copilot-instructions.md`, `.github/instructions/*.instructions.md`, and `.agents/rules/*.md`.
- **Phase D — Incubator Org Pack Registry (Optional):** Versioned org-level canonical rule/skill bundles hosted on the Incubator API (`POST/GET /api/spechatch/v1/orgs/packs`) with `spechatch agents pull`.

---

## 4. Open Questions

1. **Canonical folder path (Resolved):** Configurable via `agents.source_dir` in `spechatch.project.yml`, falling back to `.spechatch/agents` (`{rules,skills}`) when unset — keeping full consistency with `spechatch`'s zero-forced-layout philosophy.
2. **Coexistence with `.spechatch/packs/` (Resolved):** Keep **both** as inputs into the same compiler pipeline — bundled SDD packs, Tier 3 named/reusable bundles from `.spechatch/packs/` (`agents.pack_dirs`), and standalone repo-specific files from `agents.compiler.source_dir` (`.spechatch/agents/{rules,skills}/`) all normalize into the same `CanonicalRule` / `CanonicalSkill` IR before target compilation.
3. **Single-file targets (`CLAUDE.md`, `AGENTS.md`, `.github/copilot-instructions.md`) (Resolved — Hybrid Strategy):** Inline `scope: always` rules inside managed markers in root instruction files; emit `scope: glob` and `scope: model` rules as native scoped files where supported (`.claude/rules/<name>.md`, `.github/instructions/<name>.instructions.md`, `.cursor/rules/<name>.mdc`, `.agents/rules/<name>.md`), and as a compact 1-line-per-rule index table pointing to `agents.compiler.source_dir` on single-file-only targets like `AGENTS.md` to avoid context-window bloat.
4. **Per-developer IDE preference in `gitignore_targets: true` mode (Resolved):** Add `SPECHATCH_AGENT_TARGETS` to `SpechatchSettings` following the existing precedence (`--targets` CLI flag → repo-local `.spechatch/.env` → user-global `~/.config/spechatch/.env` → `agents.targets` in `spechatch.project.yml`). When `gitignore_targets: false` (committed mode), always compile the full `agents.targets` list from `spechatch.project.yml` by default so one developer never drops another teammate's committed IDE files.
5. **Skill support files (`scripts/`, `references/`, `assets/`) (Resolved — Deterministic Copy + Pointer Fallback):** Avoid symlinks by default (Windows/IDE file-watcher safety). For IDEs supporting skill folders (`.agents/skills/`, `.claude/skills/`, `.github/skills/`, `.cursor/skills/`), deterministically copy the full skill directory after running Layer 1 `spechatch security audit` on all text/script files. For single-file-only targets (`AGENTS.md`, rules-only IDEs), emit a concise pointer entry referencing the canonical `<source_dir>/skills/<name>/SKILL.md` so the agent reads and runs helper files directly from the canonical source.

> Promoted to `E-0003` ([specs/epics/E-0003-universal-agent-rules-and-skills-compiler/EPIC.md](specs/epics/E-0003-universal-agent-rules-and-skills-compiler/EPIC.md)) on 2026-12-06 10:38.
