# AI Agents & Native MCP Server Guide

`spechatch` treats AI coding agents as first-class teammates by combining **versioned skills & rule packs** (synced across 5 IDEs) with a **native Model Context Protocol (MCP) server** exposing 11 SDD tools and 3 live resources.

> **Other guides:** [Methodology & Philosophy](./methodology-and-philosophy.md) · [Getting Started](./getting-started.md) · [Incubator Server Setup](./incubator-setup.md) · [Webhooks & Notifications](./webhooks-and-notifications.md) · [CLI Reference](./cli-reference.md)

---

## 1. Browse & Enable the 3-Tier Agent Catalog

`spechatch` ships **46 bundled packs** (27 skills + 19 rule packs) localized across 5 languages (`en-US`, `es-ES`, `it-IT`, `fr-FR`, `de-DE`):

- **Core:** SDD workflow skills (`spechatch-driven-development`, `spechatch-context`, `spechatch-checkpoint`, `spechatch-sync-cursor`, `spechatch-understand`, `spechatch-roadmap-summarize`, `spechatch-decisions`, `spechatch-lessons`, `spechatch-ask`, `spechatch-search`, `spechatch-link-spec`, `spechatch-release`, `spechatch-review`, `spechatch-security`, `spechatch-triage`, `spechatch-onboard`) and guardrails (`spechatch-core`, `gitflow`, `quality-gate`, `release`).
- **Tier 1 — Methodology:** `spechatch-code-review`, `spechatch-bug-triage`, `spechatch-safe-refactor`, `spechatch-security-review`, `spechatch-semver`, `spechatch-architecture-design`, `spechatch-accessibility-audit`, `spechatch-bdd-testing`, `spechatch-domain-driven-design`, `spechatch-hatch`, plus rule packs (`conventional-commits`, `tdd-first`, `security-hygiene`, `sql-migrations`, `docs-sync`, `always-bump-semver`, `acceptance-criteria`, `clean-code`, `design-patterns`, `accessibility`, `domain-driven-design`).
- **Tier 2 — Tooling:** Stack-detected packs (`python-uv`, `typescript-strict`, `go-standard`, `rust-cargo`).
- **Tier 3 — Custom / Team:** Repo-local `.spechatch/packs/` or shared team directories configured in `agents.pack_dirs`.

```bash
# Browse the full catalog (or filter with --tier core|methodology|tooling|custom)
spechatch agents catalog

# Enable packs in spechatch.project.yml and sync immediately
spechatch agents add spechatch-code-review acceptance-criteria clean-code python-uv --sync

# Preview diffs before writing
spechatch agents sync --diff
```

![Output of spechatch agents catalog showing all 29 bundled skills and rule packs](images/agents-catalog.png)

### Supported IDE / Agent Targets

Configure `agents.targets` in `spechatch.project.yml` to mirror managed files automatically across any combination of:

| Target | Generated Paths |
| :--- | :--- |
| `antigravity` | `.agents/skills/*/SKILL.md`, `.agents/rules/*.md` |
| `cursor` | `.cursor/rules/*.mdc` |
| `claude` | `.claude/skills/*/SKILL.md`, managed block in `CLAUDE.md` |
| `codex` | Managed block in `AGENTS.md` |
| `copilot` | `.github/skills/*/SKILL.md`, `.github/copilot-instructions.md`, `.github/instructions/*.instructions.md` |

> **Non-destructive by design:** `spechatch` only updates files containing `<!-- managed-by: spechatch -->` and never overwrites your hand-written rules unless you pass `--force`.

---

## 2. Create Tier 3 Custom / Team Packs

Drop your organization's custom skills and rules into `.spechatch/packs/` (or any directory listed in `agents.pack_dirs`):

```text
.spechatch/packs/
├── skills/
│   └── api-design/
│       └── SKILL.md
└── rules/
    └── logging-standards.md
```

Custom packs support `{{project}}`, `{{specs_dir}}`, and `{{locale}}` placeholders, can override built-in packs, and are automatically mirrored to all configured `agents.targets` when you run `spechatch agents sync`.

### Installing Skills from Public GitHub Repos & Marketplaces (`spechatch agents market`)

Discover and install community or org-maintained `SKILL.md` packages directly into `.spechatch/packs/skills/<name>/` with **automatic pre-install Layer 1 security scanning** (blocks hidden Unicode "Rules File Backdoor" characters and leaked secrets before writing anything to disk) and `.spechatch-source.json` provenance tracking:

```bash
# List skills in any public GitHub repo (tarball download — avoids REST API rate limits)
spechatch agents market list anthropics/skills

# Search across configured agents.marketplaces (or ad-hoc --source repos / JSON indexes)
spechatch agents market search "pdf" --source anthropics/skills

# Security-scan, install into .spechatch/packs/skills/, enable in config, and sync to all IDEs
spechatch agents market install anthropics/skills pdf --sync

# Re-fetch and re-scan installed marketplace skills
spechatch agents market update --sync
```

![Output of spechatch agents market search showing matched skills with ready-to-copy install commands](images/agents-market-search.png)

---

## 3. Project-Specific Template Overrides (`.spechatch/templates/`)

Both CLI commands (`spechatch new`, `spechatch constitute`, `spechatch create blueprint`) and AI agents calling MCP (`spechatch_new_spec`) automatically use **project-specific Markdown templates** whenever you place override files under `paths.templates_dir` (default: `.spechatch/templates/`).

> **Git-friendly by design:** `.spechatch/.gitignore` automatically ignores `.spechatch/.env` (local secrets) while keeping `.spechatch/templates/` and `.spechatch/packs/` committable so your entire team and every AI agent share the exact same templates.

### Directory Layout & Override Resolution

```text
.spechatch/templates/
├── constitution.md              # Overrides `spechatch constitute`
├── blueprint.md                 # Overrides `spechatch create blueprint`
├── bugfix.md                    # Overrides single-file kind `bugfix`
├── hotfix.md                    # Overrides single-file kind `hotfix`
├── brainstorm.md                # Overrides single-file kind `brainstorm`
├── epic/
│   └── EPIC.md                  # Overrides multi-artifact kind `epic`
└── spec/
    ├── specification.md         # Overrides `spec` -> specification.md
    ├── plan.md                  # Overrides `spec` -> plan.md
    └── tasks.md                 # Overrides `spec` -> tasks.md
```

Any file you omit falls back cleanly to `spechatch`'s built-in localized template — so you can override just `.spechatch/templates/spec/specification.md` without maintaining copies of `plan.md` or `tasks.md`.

### Safe Placeholder Tokens

`spechatch` uses safe string substitution (both `{{token}}` and `{token}` work, while JSON/code braces are left untouched):

| Template Type | Supported Placeholders |
| :--- | :--- |
| **Specs, Epics & Single-File Kinds** (`spec/`, `epic/`, `<kind>.md`) | `{{id}}`, `{{kind}}`, `{{title}}`, `{{status}}`, `{{created}}`, `{{updated}}`, `{{epic_id}}`, `{{version}}` |
| **Constitution** (`constitution.md`) | `{{project}}`, `{{languages}}`, `{{frameworks}}`, `{{mode}}`, `{{date}}` |
| **Blueprint** (`blueprint.md`) | `{{name}}`, `{{slug}}`, `{{project}}`, `{{date}}` |

Example custom `.spechatch/templates/bugfix.md`:

```markdown
# {{id}} — {{title}}

## 1. Reproduction Steps
- [ ] Minimal failing test added

## 2. Root Cause Analysis
[NEEDS CLARIFICATION: describe root cause]

## 3. Acceptance Criteria
- [ ] **AC-1:** **GIVEN** ..., **WHEN** ..., **THEN** ...
```

*(YAML frontmatter is generated and managed automatically by `spechatch` — write only the Markdown body in your override template.)*

---

## 4. Connect the Native MCP Server (`[mcp]` extra)

The native MCP server lets agents scaffold specs, verify drift, sync roadmaps, run tests, bump versions, and coordinate with the Incubator via structured JSON — without brittle shell parsing.

### Resources (3) & Tools (11 in `full` / 5 in `core`)

- **Resources:** `spechatch://constitution`, `spechatch://roadmap`, `spechatch://config`
- **Full profile (default, 11 tools — all 11 work locally):** `spechatch_context` *(session context + `list_only` backlog & `touched_files` scope prioritization)*, `spechatch_new_spec`, `spechatch_clarify`, `spechatch_verify` *(`verify` / `inspect` / `all`)*, `spechatch_roadmap_sync`, `spechatch_spec_lifecycle` *(`step` / `claim` / `release` / `revise` / `promote`)*, `spechatch_epic` *(`status` / `next` — local roll-up & `depends_on` readiness; multi-agent soft leases require Incubator)*, `spechatch_doctor` *(workspace audit + `remote_only` healthcheck)*, `spechatch_security` *(`audit` / `scan` / `all`)*, `spechatch_test_run`, `spechatch_version` *(`show` / `bump`)*
- **Opt-in Core profile (`--profile core` or `SPECHATCH_MCP_PROFILE=core`, 5 tools):** Exposes only the 5 essential day-one SDD lifecycle tools (`spechatch_context`, `spechatch_new_spec`, `spechatch_clarify`, `spechatch_verify`, `spechatch_roadmap_sync`) plus all 3 resources to reduce tool-schema token footprint on smaller or faster models. Pass `"args": ["mcp", "--profile", "core"]` in your IDE's MCP config to opt in.
- **File-scoped decision prioritization (`touched_files`):** Agents can pass `touched_files: ["src/billing/invoice.py"]` to `spechatch_context` (with or without `spec_id`) so active architectural decisions matching those paths are annotated with `matches_spec_scope: true` and sorted first.

![All 11 spechatch MCP tools enabled inside the IDE MCP server manager](images/mcp-server-tools.png)

### Client Configuration Examples

Install the global CLI + MCP extra once with `uv tool install "spechatch[mcp]"` (so the `spechatch` binary is on your `PATH`), then configure your IDE to launch `spechatch mcp` directly:

#### Project-Local — Cursor (`.cursor/mcp.json`) & Claude Code (`.mcp.json`)

```json
{
  "mcpServers": {
    "spechatch": {
      "command": "spechatch",
      "args": ["mcp"]
    }
  }
}
```

#### VS Code / GitHub Copilot (`.vscode/mcp.json`)

```json
{
  "servers": {
    "spechatch": {
      "type": "stdio",
      "command": "spechatch",
      "args": ["mcp"]
    }
  }
}
```

#### Antigravity Workspace Plugin (`.agents/plugins/spechatch/`)

Create `plugin.json` (`{"name": "spechatch"}`) and `mcp_config.json`:

```json
{
  "mcpServers": {
    "spechatch": {
      "command": "spechatch",
      "args": ["mcp"]
    }
  }
}
```

#### Codex CLI (`.codex/config.toml`)

```toml
[mcp_servers.spechatch]
command = "spechatch"
args = ["mcp"]
```

> **Tip (macOS / GUI IDEs):** Desktop apps often do not inherit your shell `PATH`. Use the absolute path from `which spechatch` (e.g. `/Users/<you>/.local/bin/spechatch`) in global MCP configs. If you are developing inside a repo-local virtualenv without a global install, you can alternatively set `"command": "uv"` with `"args": ["run", "--extra", "mcp", "spechatch", "mcp"]`.

---

## 5. Enable Automatic Incubator Sync (`SPECHATCH_INCUBATOR_AUTO_SYNC`)

When using an Incubator server, enable auto-sync once so both CLI commands and MCP tools stay synchronized with your remote ledger (gracefully falling back locally if offline):

```bash
spechatch secret put INCUBATOR_AUTO_SYNC true
```

In practice, your AI agent now executes the entire SDD loop end-to-end — verifying specs, regenerating `CHANGELOG.md`, syncing `ROADMAP.md` to Neon, running tests via `spechatch_test_run`, and stopping at human approval checkpoints:

![AI agent executing the end-to-end SDD verification, roadmap sync, and test attribution workflow](images/agent-sdd-workflow.png)

---

## 6. Universal Agent Compiler (`agents.compiler`, Opt-In)

*Think of it as USB-C for AI agent rules & skills — write once, compile deterministically to every IDE.*

> **Full Deep-Dive Guide:** See **[Universal Agent Rules & Skills Compiler](./universal-agent-compiler.md)** for the architecture pipeline diagram, canonical frontmatter reference, complete 9-IDE compilation matrix, committed vs. zero-clutter `gitignore_targets: true` modes, brownfield import, Incubator Org Pack Registry RBAC, and security gate troubleshooting.

When you want a single canonical authoring directory (`.spechatch/agents/{rules,skills}`) compiled across up to **9 IDE targets** (`antigravity`, `cursor`, `claude`, `codex`, `copilot`, `windsurf`, `cline`, `roo`, `continue`), opt in via `agents.compiler` in `spechatch.project.yml`:

```yaml
agents:
  targets: [antigravity, cursor, claude, codex, copilot, windsurf, cline, roo, continue]
  compiler:
    enabled: true                   # explicit opt-in (default: false)
    source_dir: .spechatch/agents   # canonical {rules,skills} folder
    gitignore_targets: false        # true = zero IDE clutter in Git (each dev sets SPECHATCH_AGENT_TARGETS)
    security_gate: true             # Layer 1 secret / hidden-Unicode / prompt-injection gate
```

### Importing Existing Brownfield Rules (`spechatch agents import`)

Migrating a repository that already has handwritten `.cursor/rules/*.mdc`, `.agents/rules/*.md`, `.claude/rules/*.md`, `.github/instructions/*.instructions.md`, or `.windsurf/rules/*.md` files takes one command. `spechatch agents import` automatically skips `<!-- managed-by: spechatch -->` files, deduplicates rules mirrored across IDEs, and runs the Layer 1 security gate before writing:

```bash
# Preview what will be skipped, deduplicated, and imported
spechatch agents import --dry-run

# Import into .spechatch/agents/{rules,skills}
spechatch agents import

# Compile deterministically to every configured IDE and verify zero drift
spechatch agents sync
spechatch agents check
```

![spechatch agents import --dry-run showing managed-file skipping, cross-IDE deduplication, and planned canonical imports](images/agents-import-dry-run.png)

### Sharing Packs Across Repositories (`spechatch agents push` / `pull` / `registry`)

Teams running a shared Incubator server can publish versioned org-wide packs once (`maintainer+`/`superuser`) and pull them into any repository with SHA-256 checksum + Layer 1 security verification:

```bash
# Publish a canonical pack from .spechatch/packs/acme-security/ to the Incubator
spechatch agents push acme-security --version 1.0.0 --description "Org security rules"

# List org packs published on the Incubator
spechatch agents registry

# Pull into another repo and immediately compile to all configured IDEs
spechatch agents pull acme-security --sync
```

### Searching Community Marketplaces (e.g. `sickn33/agentic-awesome-skills`)

You can also search any public GitHub skills repository on demand via `--source` (without bloating your default search):

```bash
spechatch agents market search --source sickn33/agentic-awesome-skills fastapi
```

![spechatch agents market search against sickn33/agentic-awesome-skills](images/agents-market-sickn33.png)

---

## 6. Zero-Token OS Sandboxes & the MCP Bridge (`E-0007`)

Prompt rules like *"never read `~/.ssh` or `.env`"* consume context tokens on every turn and are only softly enforced. SpecHatch lets you move those boundaries into **zero-token, OS- and IDE-enforced sandbox files** while keeping `spechatch mcp` as a host-side bridge for Incubator sync:

```bash
# 1. Configure canonical sandbox policy purely via CLI (supports shell tab-completion)
spechatch config set sandbox.enabled true
spechatch config add sandbox.targets claude-code cursor codex jetbrains vscode
spechatch config set sandbox.network.mode allowlist
spechatch config add sandbox.network.allowed_domains pypi.org github.com

# 2. Preview diffs and compile IDE-native sandbox/ignore configs (zero prompt tokens)
spechatch sandbox compile --dry-run
spechatch sandbox compile

# 3. Verify zero drift, OS prerequisites, and safe sandbox configs
spechatch sandbox compile --check
spechatch security audit --category workspace
spechatch doctor --skip-remote
```

- **Repo-local targets:** `.claude/settings.json` (`claude-code`), `.cursor/sandbox.json` (`cursor`), `.codex/config.toml` (`codex`), `.aiignore` (`jetbrains` — plus opt-in `--global` `~/.junie/allowlist.json`), and `.vscode/settings.json` (`vscode`).
- **Google Antigravity:** Antigravity intentionally keeps its terminal sandbox outside the repository so untrusted repos cannot weaken it. Configure it globally in `~/.gemini/antigravity-cli/settings.json` (`enableTerminalSandbox: true`) or per project in the Antigravity UI under **Settings > Projects**, and keep using `spechatch mcp` so Incubator sync works seamlessly even from no-network sandboxed terminals.

---

## Next Steps

- **[Incubator Server Setup](./incubator-setup.md)** — Deploy the shared multi-project Incubator server with RBAC and atomic IDs.
- **[Webhooks & Notifications](./webhooks-and-notifications.md)** — Route real-time agent & spec lifecycle events to Slack, Discord, or Teams.
