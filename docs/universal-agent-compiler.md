# Universal Agent Rules & Skills Compiler

> *Think of it as USB-C for AI agent rules & skills — write once, compile deterministically to every IDE.*

Every AI coding IDE and agent platform invented its own folder layout, file extension, and frontmatter dialect (`.agents/rules/*.md`, `.cursor/rules/*.mdc`, `CLAUDE.md` + `.claude/rules/*.md`, `AGENTS.md`, `.github/copilot-instructions.md` + `.github/instructions/*.instructions.md`, `.windsurf/rules/*.md`, `.clinerules/*.md`, `.roo/rules/*.md`, `.continue/rules/*.md`).

`spechatch`'s opt-in **Universal Agent Rules & Skills Compiler** (`agents.compiler.enabled: true`) eliminates this fragmentation: you author project rules and skills **once** in a canonical directory, audit them automatically with the Layer 1 security gate, and compile them deterministically to up to **9 IDE targets** — either committed in Git with pre-commit drift detection, or gitignored and compiled locally per developer.

---

## Table of Contents

1. [Architecture Pipeline](#1-architecture-pipeline)
2. [Opt-In Configuration (`agents.compiler`)](#2-opt-in-configuration-agentscompiler)
3. [Canonical Authoring Format (Rules & Multi-File Skills)](#3-canonical-authoring-format-rules--multi-file-skills)
4. [9-IDE Compilation Matrix & Hybrid Strategy](#4-9-ide-compilation-matrix--hybrid-strategy)
5. [Two Team Modes: Committed vs. Zero-Clutter Local Compile](#5-two-team-modes-committed-vs-zero-clutter-local-compile)
6. [Brownfield Migration (`spechatch agents import`)](#6-brownfield-migration-spechatch-agents-import)
7. [Multi-Repo Distribution: Incubator Org Pack Registry (`push` / `pull` / `registry`)](#7-multi-repo-distribution-incubator-org-pack-registry-push--pull--registry)
8. [Layer 1 Security Gate & Troubleshooting](#8-layer-1-security-gate--troubleshooting)

---

## 1. Architecture Pipeline

When `agents.compiler.enabled: true`, `spechatch agents sync` unifies **all three rule/skill input tiers** into a single strongly typed Intermediate Representation (`CanonicalRule` & `CanonicalSkill`), runs the Layer 1 security gate before touching disk, and emits deterministic native files via pluggable `TargetAdapter` implementations:

```mermaid
flowchart LR
    B["Bundled SDD Packs\n(spechatch-core, gitflow, ...)"] --> IR["Canonical IR\n(CanonicalRule / CanonicalSkill)"]
    T3["Tier 3 Named Packs\n(.spechatch/packs/ & pack_dirs)"] --> IR
    SRC["Standalone Repo Source\n(agents.compiler.source_dir)"] --> IR
    IR --> SEC{"Layer 1 Security Gate\n(secrets, bidi Unicode,\nprompt injection)"}
    SEC -->|"high / critical"| FAIL["Abort (0 files written)"]
    SEC -->|"pass"| ADP["Pluggable TargetAdapter Registry\n(9 IDEs: antigravity, cursor, claude,\ncodex, copilot, windsurf, cline, roo, continue)"]
    ADP --> OUT["Deterministic IDE-Native Files\n(LF endings, managed markers, zero symlinks)"]
```

**Key Invariants:**
- **Explicit Opt-In:** `agents.compiler.enabled` defaults to `false`. Existing repositories that omit `agents.compiler` keep 100% unchanged legacy sync behavior and never require `.spechatch/agents/`.
- **Precedence:** Standalone canonical files in `agents.compiler.source_dir` override bundled or Tier 3 packs of the same `name`.
- **Deterministic Output:** Rules are sorted by `(priority, name)` and emitted with LF (`\n`) line endings so macOS, Linux, and Windows produce byte-for-byte identical files.
- **No Symlinks:** Multi-file skill bundles (`scripts/`, `references/`, `assets/`) are deterministically copied rather than symlinked for full Windows and IDE file-watcher compatibility.

---

## 2. Opt-In Configuration (`agents.compiler`)

Enable the compiler under `agents:` in `spechatch.project.yml`. All existing `agents:` keys (`targets`, `skills`, `rule_packs`, `pack_dirs`, `marketplaces`) continue working seamlessly alongside `compiler:`:

| Key | Type | Default | Description |
| :--- | :--- | :--- | :--- |
| `agents.compiler.enabled` | `bool` | `false` | Explicitly enable the Universal Agent Compiler on `spechatch agents sync`. When `false`, legacy pack sync runs untouched. |
| `agents.compiler.source_dir` | `str` | `".spechatch/agents"` | Canonical directory containing standalone project rules (`<source_dir>/rules/*.md`) and skills (`<source_dir>/skills/<name>/SKILL.md`). |
| `agents.compiler.gitignore_targets` | `bool` | `false` | When `true`, generated IDE target paths are idempotently added to `.gitignore` and each developer compiles only their preferred targets via `SPECHATCH_AGENT_TARGETS`. |
| `agents.compiler.security_gate` | `bool` | `true` | Audit every canonical rule and skill (plus helper scripts/references) for secrets, hidden/bidi Unicode, and prompt-injection patterns before writing any target file. |

```yaml
# spechatch.project.yml
agents:
  targets:
    - antigravity
    - cursor
    - claude
    - codex
    - copilot
    - windsurf
    - cline
    - roo
    - continue
  skills:
    - spechatch-driven-development
    - spechatch-context
  rule_packs:
    - spechatch-core
    - acceptance-criteria
  pack_dirs:
    - .spechatch/packs
  compiler:
    enabled: true
    source_dir: .spechatch/agents
    gitignore_targets: false
    security_gate: true
```

Preview compilation across all 9 IDEs at once without writing any files:

```bash
spechatch agents sync \
  --targets antigravity,cursor,claude,codex,copilot,windsurf,cline,roo,continue \
  --dry-run
```

![spechatch agents sync --dry-run compiling canonical rules and skills across all 9 IDE targets](images/agents-sync-9-ides.png)

---

## 3. Canonical Authoring Format (Rules & Multi-File Skills)

### 3.1. Canonical Rules (`<source_dir>/rules/<name>.md`)

Place one Markdown file per rule under `<source_dir>/rules/` (default `.spechatch/agents/rules/`). Rule names must match `^[a-z0-9][a-z0-9_-]*$`.

```markdown
---
name: python-strict-typing
kind: rule
scope: glob                   # always | glob | model | manual
globs:
  - "**/*.py"                 # required when scope == glob
description: Enforce strict mypy typing and pydantic-settings across Python modules
targets: [all]                # optional target filter, e.g. [cursor, claude] or [all]
priority: 20                  # optional integer ordering for single-file targets (default: 50)
---

Always annotate function signatures with explicit Python 3.11+ type hints.
Never read `SPECHATCH_*` environment variables with raw `os.getenv`; use `get_settings()`.
```

| Scope | Meaning |
| :--- | :--- |
| `always` | Always active in every agent turn (inlined inside managed markers on root-file IDEs like `CLAUDE.md`, `AGENTS.md`, `.github/copilot-instructions.md`). |
| `glob` | Activated when editing files matching `globs:` (requires a non-empty `globs` list; raises `AgentSyncError` if omitted). |
| `model` | Activated on demand by the agent based on `description:`. |
| `manual` | Explicitly invoked by the developer when needed. |

### 3.2. Multi-File Canonical Skills (`<source_dir>/skills/<name>/SKILL.md`)

A skill can be a single `SKILL.md` or a full directory bundle with helper scripts, references, and assets:

```text
.spechatch/agents/skills/db-migrate/
├── SKILL.md
├── scripts/check_migration.py
└── references/postgres-patterns.md
```

```markdown
---
name: db-migrate
description: Safely generate and review Alembic database migrations
targets: [all]
---

Before running `alembic upgrade head`, execute `scripts/check_migration.py`
and verify `render_as_batch=True` for SQLite/MySQL compatibility.
```

- On **folder-capable IDEs** (`antigravity`, `cursor`, `claude`, `copilot`), `spechatch` deterministically copies `SKILL.md` and every non-hidden support file (`scripts/`, `references/`, `assets/`) with zero symlinks.
- On **single-file / rules-only IDEs** (`codex`, `windsurf`, `cline`, `roo`, `continue`), `spechatch` emits a concise pointer entry referencing `<source_dir>/skills/<name>/SKILL.md` (and listing helper files) so the agent reads and runs them directly from the canonical source.

---

## 4. 9-IDE Compilation Matrix & Hybrid Strategy

| Target (`ADAPTER_REGISTRY`) | `scope: always` Output | `scope: glob` / `model` / `manual` Output | Skills Output |
| :--- | :--- | :--- | :--- |
| **`antigravity`** | `.agents/rules/<name>.md` (`trigger: always_on`) | `.agents/rules/<name>.md` (`trigger: glob \| model_decision \| manual`, `globs`) | `.agents/skills/<name>/SKILL.md` + copied helpers |
| **`cursor`** | `.cursor/rules/<name>.mdc` (`alwaysApply: true`) | `.cursor/rules/<name>.mdc` (`alwaysApply: false`, `globs`, `description`) | `.cursor/skills/<name>/SKILL.md` + copied helpers |
| **`claude`** | Managed block in `CLAUDE.md` | `.claude/rules/<name>.md` (`paths:` for `glob`, `description`) | `.claude/skills/<name>/SKILL.md` + copied helpers |
| **`codex`** | Managed block in `AGENTS.md` | Compact 1-line-per-rule **Scoped Rules Index** table in `AGENTS.md` pointing to canonical `<source_dir>` | Skill pointer list in `AGENTS.md` |
| **`copilot`** | Managed block in `.github/copilot-instructions.md` | `.github/instructions/<name>.instructions.md` (`applyTo:`) | `.github/skills/<name>/SKILL.md` + copied helpers |
| **`windsurf`** | `.windsurf/rules/<name>.md` (`trigger: always_on`) | `.windsurf/rules/<name>.md` (`trigger: glob \| model_decision \| manual`, `globs`) | `.windsurf/rules/spechatch-skills-index.md` |
| **`cline`** | `.clinerules/<name>.md` | `.clinerules/<name>.md` (`paths:` for `glob`, `description`) | `.clinerules/spechatch-skills-index.md` |
| **`roo`** | `.roo/rules/<name>.md` | `.roo/rules/<name>.md` (with `Applies to:` glob header) | `.roo/rules/spechatch-skills-index.md` |
| **`continue`** | `.continue/rules/<name>.md` (`alwaysApply: true`) | `.continue/rules/<name>.md` (`alwaysApply: false`, `globs`, `description`) | `.continue/rules/spechatch-skills-index.md` |

### Preserving Handwritten Prose in Root Files (`CLAUDE.md`, `AGENTS.md`, `.github/copilot-instructions.md`)

On hybrid root-file targets, `spechatch` only writes inside managed markers:

```markdown
# My Team's Custom Notes

Any prose outside the markers is preserved verbatim on every sync!

<!-- spechatch:start -->
<!-- managed-by: spechatch -->
... compiled `always` rules ...
<!-- spechatch:end -->
```

To prevent context-window bloat, only `scope: always` rules are inlined into root files; `glob` and `model` rules are emitted as native scoped files (`.claude/rules/`, `.github/instructions/`) or a compact index table (`AGENTS.md`).

---

## 5. Two Team Modes: Committed vs. Zero-Clutter Local Compile

### Mode A — Committed Targets + Drift Guard (`gitignore_targets: false`, Default)

Generated IDE files are committed to Git so anyone cloning the repo has working IDE rules immediately.

- `spechatch agents sync` always compiles the full `agents.targets` list from `spechatch.project.yml` (ignoring `SPECHATCH_AGENT_TARGETS` unless `--targets` is explicitly passed) so one developer never drops another teammate's committed IDE files.
- **`spechatch agents check`** verifies in dry-run mode that every compiled target file matches the canonical source (exits `0` if clean, `1` listing drifted files).
- **`spechatch verify`** (and `spechatch verify --staged` pre-commit hooks) automatically runs the same drift check and raises `agent_compiler_drift` (`error` in `strict` mode, `warning` in `advisory` mode) whenever someone hand-edits a generated IDE file without updating the canonical source.

### Mode B — Zero-Clutter Local Compile (`gitignore_targets: true`)

Only `spechatch.project.yml` and `.spechatch/agents/` are committed to Git — zero IDE-specific clutter in pull requests!

1. Enable `gitignore_targets: true` in `spechatch.project.yml`.
2. Each developer sets their personal IDE list once via `SPECHATCH_AGENT_TARGETS` (loaded via `SpechatchSettings` with standard precedence: `--targets` CLI flag → `.spechatch/.env` → `~/.config/spechatch/.env` → `agents.targets`):

```bash
# Alice uses Cursor + Claude Code across all repos
spechatch secret put AGENT_TARGETS cursor,claude

# Bob uses Antigravity + Copilot
spechatch secret put AGENT_TARGETS antigravity,copilot
```

3. When each developer runs `spechatch agents sync`, `spechatch`:
   - Compiles **only** their chosen IDE targets locally.
   - Idempotently ensures a managed `# spechatch-agent-targets:start ... :end` block in `.gitignore` covering those target paths (preserving all existing `.gitignore` entries).

---

## 6. Brownfield Migration (`spechatch agents import`)

Already have handwritten rules scattered across `.cursor/rules/*.mdc`, `.agents/rules/*.md`, `CLAUDE.md`, `.claude/rules/*.md`, `.github/copilot-instructions.md`, `.github/instructions/*.instructions.md`, `.windsurf/rules/*.md`, `.clinerules/*.md`, `.roo/rules/*.md`, or `.continue/rules/*.md`?

Migrate them into `agents.compiler.source_dir` in one non-destructive command:

```bash
# 1. Preview what will be skipped, deduplicated, and imported (0 files written)
spechatch agents import --dry-run

# 2. Import unmanaged rules & multi-file skills into .spechatch/agents/{rules,skills}
spechatch agents import
# (Optional: restrict to a single IDE with --from cursor|claude|copilot|antigravity|windsurf|cline|roo|continue)

# 3. Compile deterministically across all configured targets and verify zero drift
spechatch agents sync --force
spechatch agents check
```

**Built-in Migration Safeguards:**
- **Skips `<!-- managed-by: spechatch -->` files** so bundled SDD rules aren't re-imported as custom standalone rules.
- **Deduplicates mirrored rules** across IDEs (same normalized name or identical body SHA-256) into one canonical file.
- **Slugifies arbitrary filenames** (e.g., `Python Style.mdc` → `python-style.md`).
- **Never overwrites existing canonical files** unless `--force` is passed (`skipped_existing`).
- **Runs the Layer 1 security gate** before writing a single file.

![spechatch agents import --dry-run showing managed-file skipping, cross-IDE deduplication, and planned canonical imports](images/agents-import-dry-run.png)

---

## 7. Multi-Repo Distribution: Incubator Org Pack Registry (`push` / `pull` / `registry`)

Teams running a shared `spechatch` Incubator server (PostgreSQL/Neon, MySQL/MariaDB, or SQLite) can publish versioned org-wide rule and skill packs once and pull them into every company repository — with zero extra infrastructure.

### Publishing a Pack (`maintainer`, `owner`, or `superuser`)

```bash
# Package .spechatch/packs/acme-security/ (or pass --dir path/to/pack),
# run local + server Layer 1 security gates, and store with deterministic SHA-256
spechatch agents push acme-security \
  --version 1.0.0 \
  --description "Org security & API guardrails"
```

### Discovering & Pulling Packs (Any Authenticated Team Member)

```bash
# List latest published org packs (or pass --all-versions)
spechatch agents registry

# Pull into another repo's .spechatch/packs/acme-security/,
# verify SHA-256 + local security gate, stamp .spechatch-source.json,
# and compile immediately to every configured IDE with --sync
spechatch agents pull acme-security --sync
```

> **RBAC Summary (`SPECHATCH_AUTH_ENABLED=true`):**
> - `viewer` / `developer`: can list (`GET /api/spechatch/v1/orgs/packs`) and pull (`GET /api/spechatch/v1/orgs/packs/{name}`).
> - `maintainer` / `owner` / `superuser`: can publish (`POST /api/spechatch/v1/orgs/packs`).
> - `superuser`: can delete a published pack version (`DELETE /api/spechatch/v1/orgs/packs/{name}/{version}`).

### Community Marketplaces Synergy

In addition to private org packs on your Incubator, you can search and install skills on demand from public GitHub repositories (such as `anthropics/skills`, `vercel-labs/agent-skills`, or `sickn33/agentic-awesome-skills`) with automatic pre-install security auditing:

```bash
spechatch agents market search --source sickn33/agentic-awesome-skills fastapi
```

![spechatch agents market search against sickn33/agentic-awesome-skills](images/agents-market-sickn33.png)

---

## 8. Layer 1 Security Gate & Troubleshooting

When `agents.compiler.security_gate: true` (the default), **every** canonical rule, skill `SKILL.md`, and UTF-8 helper script/reference is audited **before any file is written** (on `agents sync`, `agents import`, `agents push`, and `agents pull`):

| Check | Severity | Effect |
| :--- | :--- | :--- |
| Hidden / bidirectional Unicode control characters (`U+202E`, zero-width joiners, etc.) | `critical` | Aborts with `AgentSyncError` (or HTTP `400` on server); zero files written |
| Leaked secrets (API keys, private keys, tokens, DB credentials) | `critical` / `high` | Aborts with `AgentSyncError` / HTTP `400`; zero files written |
| Prompt-injection override or secret-exfiltration phrases | `high` | Aborts with `AgentSyncError` / HTTP `400`; zero files written |
| Unsafe `curl \| sh` / `wget \| bash` shell pipe patterns | `medium` | Reported in audit; does not hard-block unless elevated |

*(Intentional documentation examples can opt out on a specific line with `<!-- spechatch-ignore -->`.)*

### Common Troubleshooting

- **`agents sync` did not compile `.spechatch/agents/`:** Confirm `agents.compiler.enabled: true` is set in `spechatch.project.yml` (it is explicitly opt-in and defaults to `false`).
- **`Canonical rule '...' has scope 'glob' without 'globs'`:** Add a non-empty `globs: ["**/*.py"]` list to the rule's frontmatter, or switch `scope` to `always` / `model` / `manual`.
- **`Checksum mismatch for org pack`:** The downloaded payload's recomputed SHA-256 did not match `content_sha256`; no files were written. Re-publish or inspect proxy/transport integrity.
- **`agent_compiler_drift` during `spechatch verify`:** A generated IDE target file was hand-edited in committed mode (`gitignore_targets: false`). Edit the canonical file in `agents.compiler.source_dir` instead and re-run `spechatch agents sync`.

---

## Next Steps

- **[AI Agents & Native MCP](./ai-agents-and-mcp.md)** — Browse the 31-pack catalog, search public marketplaces, and wire up the 19-tool MCP server.
- **[`spechatch.project.yml` Config Reference](./project-config-reference.md)** — Full schema reference for every project setting.
- **[Complete CLI Reference](./cli-reference.md)** — Exhaustive flag reference for `spechatch agents {sync,check,import,push,pull,registry,market}`.
