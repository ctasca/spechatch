# Complete Step-by-Step Guide: Zero to Shipped Feature with `spechatch`

> **Who this guide is for:** Engineers and teams adopting Spec-Driven Development (SDD) with AI coding agents (Cursor, Claude Code, Codex, GitHub Copilot, Antigravity, Windsurf, Cline, Roo Code, Continue) who want one clear, linear walkthrough from a fresh install to a verified, versioned release.

> **Companion references:** [Getting Started](./getting-started.md) · [Universal Agent Compiler](./universal-agent-compiler.md) · [AI Agents & Native MCP](./ai-agents-and-mcp.md) · [`spechatch.project.yml` Reference](./project-config-reference.md) · [Incubator Server Setup](./incubator-setup.md) · [CLI Reference](./cli-reference.md)

---

## The 8-Stage Loop at a Glance

![Zero to Shipped Feature — Complete Step-by-Step Walkthrough](../media/clips/step-by-step-walkthrough/clip6-step-by-step-walkthrough.gif)

Throughout this guide we will take one realistic feature — **Add API Rate Limiting** — all the way from an empty setup to a verified, versioned release. Every stage builds directly on the previous one, and **no database or server is required** (Stages 1–8 work 100% locally in Git; team Incubator scaling is an optional drop-in at the end).

```mermaid
flowchart LR
    S1["1. Install & Bootstrap\n(init, constitute, blueprint)"] --> S2["2. Configure via CLI\n(spechatch config)"]
    S2 --> S3["3. Install Core Skills/Rules\n& Connect MCP"]
    S3 --> S4["4. Author Spec\n(new spec + BDD ACs)"]
    S4 --> S5["5. Clarify & Approve\n(clarify, inspect, human gate)"]
    S5 --> S6["6. Implement with Agent\n(MCP context + step)"]
    S6 --> S7["7. Verify & Secure\n(hooks, verify, security, test)"]
    S7 --> S8["8. Ship & Scale\n(version, roadmap, changelog)"]
```

---

## Stage 1 — Install, Shell Autocompletion & Bootstrap the Repository

### 1.1. Install `spechatch`

`spechatch` requires **Python 3.11+**. Installing with `[mcp]` gives you the standalone CLI plus the 19-tool local MCP server (add `incubator,mysql` if you also plan to run the optional FastAPI Incubator server later):

```bash
# Recommended: isolated global CLI via uv
uv tool install "spechatch[mcp]"

# Or with all optional extras (Incubator server + MCP + MySQL)
uv tool install "spechatch[incubator,mcp,mysql]"

# Verify installation
spechatch --version
```

### 1.2. Set Up Shell Autocompletion & `man` Pages (macOS, Linux, Windows)

Setting up native Tab-completion takes 10 seconds and completes every subcommand, flag, enum value (`--lang`, `--phase`, `--transport`), and **live spec/epic ID** from your `specs/` folder.

#### macOS (`zsh` default, or `bash` / `fish`)

```bash
# zsh (macOS default) — installs ~/.zsh/completions/_spechatch
spechatch completion zsh --install

# Ensure ~/.zsh/completions is on your fpath (add once to ~/.zshrc):
#   fpath=(~/.zsh/completions $fpath)
#   autoload -Uz compinit && compinit
# Or activate dynamically without files:
#   eval "$(spechatch completion zsh)"

# Optional: install native Unix man pages (so `man spechatch` and `man spechatch-config` work)
spechatch man --install
```

#### Linux (`bash` / `zsh` / `fish`)

```bash
# bash — installs ~/.local/share/bash-completion/completions/spechatch
spechatch completion bash --install

# fish — installs ~/.config/fish/completions/spechatch.fish
spechatch completion fish --install

# zsh — installs ~/.zsh/completions/_spechatch
spechatch completion zsh --install

# Optional: install native Unix man pages
spechatch man --install
```

#### Windows (`PowerShell`)

```powershell
# Installs completion script and prints the one-line $PROFILE import
spechatch completion powershell --install
```

Restart your terminal (or `source ~/.zshrc` / `source ~/.bashrc`) and press `Tab` after `spechatch ` to verify.

### 1.3. Optional (Greenfield / Major Initiatives): Draft an Architecture Blueprint

Before creating individual specs for a new system or large architecture change, capture the high-level vision, domain boundaries, non-functional requirements, and system tradeoffs in a **Blueprint**.

> **Why blueprints matter:** Specs are intentionally scoped to shippable vertical slices (hours to days). A blueprint sits *above* epics and specs — it gives humans and AI agents shared architectural context before you decompose work into `E-0001` and `000001`, preventing conflicting designs across specs. `spechatch create blueprint` even works **before** `spechatch init`.

```bash
# Scaffolds ./api-gateway-blueprint.md using the built-in template
spechatch create blueprint --name "API Gateway"

# Optional: custom output path or locale
spechatch create blueprint --name "API Gateway" --output docs/architecture-blueprint.md
spechatch --lang it-IT create blueprint --name "API Gateway"
```

#### Overriding the Blueprint Template

`spechatch create blueprint` resolves templates in strict precedence order:

1. **Explicit CLI flag:** `--template path/to/custom-blueprint.md`
2. **Project-local override:** `.spechatch/templates/blueprint.md` (or `<paths.templates_dir>/blueprint.md`)
3. **Built-in localized template:** bundled `en-US`, `it-IT`, `es-ES`, `fr-FR`, or `de-DE` blueprint

Any custom template can use four built-in placeholder tokens:

| Token | Substituted Value |
| :--- | :--- |
| `{{name}}` | The `--name` value (e.g. `API Gateway`) |
| `{{slug}}` | URL/filename-safe slug (e.g. `api-gateway`) |
| `{{project}}` | Project slug from `spechatch.project.yml` (or directory name) |
| `{{date}}` | Today's ISO date (`YYYY-MM-DD`) |

```bash
# Use a one-off custom template (pass --force to overwrite an existing file)
spechatch create blueprint --name "API Gateway" \
  --template .spechatch/templates/rfc-blueprint.md \
  --force
```

### 1.4. Initialize Your Repository & Generate the Constitution

Run `--scan` at your repository root so `spechatch` detects your stack, test runners, and `Makefile`/`justfile` entrypoints:

```bash
# 1. Create spechatch.project.yml (add --auto-packs to auto-enable detected language rule packs)
spechatch init --scan --auto-packs

# 2. Create Phase 0 engineering guardrails grounded in your real codebase
spechatch constitute --scan

# 3. Set your default author handle for new specs (stored safely in ~/.config/spechatch/.env, chmod 0600)
spechatch secret put AUTHOR your-handle

# 4. Verify workspace health offline
spechatch doctor --skip-remote
```

> **Why `specs/constitution.md` matters:** Every AI agent reads your constitution *before* writing code. Put non-negotiable rules here once (e.g., "use `uv run`, never raw `python`", "always read env vars via `pydantic-settings`") so you never have to repeat them in prompts.

---

## Stage 2 — Configure Safely via CLI (`spechatch config`)

Instead of hand-editing `spechatch.project.yml` and risking typos or schema errors, use **`spechatch config`** — every mutation is validated against the full `ProjectConfig` Pydantic schema (including strict unknown-key detection) **before touching disk**.

```bash
# Enable the opt-in Universal Agent Rules & Skills Compiler
spechatch config set agents.compiler.enabled true

# Choose which AI IDEs your team uses (deduplicates automatically)
spechatch config add agents.targets cursor claude copilot

# Preview a change without writing to disk
spechatch config set mode strict --dry-run

# Inspect a specific subtree as YAML or JSON
spechatch config show --section agents.compiler
spechatch config get agents.targets --json

# Validate the entire file (flags schema errors AND typo keys)
spechatch config validate
```

> **Tip:** Need to edit a dynamic map entry like a test runner? Use `spechatch config set tests.runners.pytest.command "uv run pytest {targets} --junitxml={report}"`, and remove it anytime with `spechatch config unset tests.runners.pytest`.

---

## Stage 3 — Install Core SpecHatch Skills & Rules, Compile to Your IDEs & Connect MCP

This is the step that teaches your AI coding agents **how to follow Spec-Driven Development** in your repository.

### 3.1. Discover & Enable Core SpecHatch SDD Skills and Rules

`spechatch` ships with built-in SDD skills (`spechatch-driven-development`, `spechatch-context`, `spechatch-sync-cursor`) and rule packs (`spechatch-core`, `acceptance-criteria`, `gitflow`, plus language packs).

```bash
# 1. List all available bundled skills, rule packs, and IDE targets
spechatch agents list

# 2. Enable core SDD rule packs in spechatch.project.yml
spechatch config add agents.rule_packs spechatch-core acceptance-criteria gitflow
```

### 3.2. Optional: Add Custom Project Rules Once (Canonical Format)

With `agents.compiler.enabled: true`, place repo-specific rules once under `.spechatch/agents/rules/` (e.g., `.spechatch/agents/rules/api-conventions.md`):

```markdown
---
name: api-conventions
kind: rule
scope: glob
globs:
  - "src/api/**/*.py"
description: Enforce FastAPI router conventions and typed Pydantic response schemas
priority: 20
---

Every API endpoint must declare an explicit `response_model` and return structured JSON errors.
```

### 3.3. Compile & Install Skills/Rules into Your IDE(s)

Run `spechatch agents sync` to run the **Layer 1 Security Gate** (blocking leaked secrets, bidi Unicode, and prompt injection) and compile all bundled SDD packs + custom canonical rules into every configured IDE target (`.cursor/rules/*.mdc`, `CLAUDE.md` + `.claude/rules/`, `AGENTS.md`, `.github/copilot-instructions.md`, `.windsurf/rules/`, `.clinerules/`, `.roo/rules/`, `.continue/rules/`, `.agents/rules/`):

```bash
# Preview what will be written (0 files touched)
spechatch agents sync --dry-run

# Compile and install into all configured IDE targets
spechatch agents sync
```

*(If you prefer the legacy non-compiler mode, `spechatch skills sync` and `spechatch rules sync` install the core skills and rules directly.)*

### 3.4. Connect the 19-Tool Native MCP Server (`spechatch mcp`)

> **Do I need an Incubator server before configuring MCP?**
> **No — configure `spechatch mcp` right now.** The MCP server is **100% standalone-first**: it runs locally over `stdio` directly against your Git repository with zero database or server required. All local SDD tools (`spechatch_context`, `spechatch_new_spec`, `spechatch_clarify`, `spechatch_inspect`, `spechatch_step`, `spechatch_verify`, `spechatch_roadmap_sync`, `spechatch_promote`, `spechatch_doctor`, `spechatch_version`, `spechatch_security_*`, `spechatch_test_run`) work immediately.
> If you add a team Incubator later (Stage 8), **you never need to touch your IDE's MCP config** — just store `URL` and `API_KEY` via `spechatch secret put` and the same MCP server automatically unlocks remote atomic IDs, leases, and test health ingestion.

Add `spechatch` to your IDE's MCP configuration (Cursor `.cursor/mcp.json`, Claude Code `.mcp.json`, Antigravity `mcp_config.json`, etc.):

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

Restart or reload your IDE's MCP panel — you should see all **19 `spechatch_*` tools** with explicit `ToolAnnotations` hints (`readOnlyHint`, `destructiveHint`, `idempotentHint`, `openWorldHint`).

---

## Stage 4 — Author Your First Spec (Before Writing Code)

Never implement features directly on `main` or `develop`. Branch out first, then allocate a monotonic spec ID:

```bash
# 1. Create a feature branch
git checkout -b feature/000001-api-rate-limiting

# 2. Allocate spec 000001 (creates specification.md, plan.md, tasks.md)
spechatch new spec "Add API Rate Limiting" --version 0.2.0
```

This creates:

```text
specs/000001-add-api-rate-limiting/
├── specification.md   # Problem, scope, and GIVEN/WHEN/THEN Acceptance Criteria
├── plan.md            # Technical architecture and module boundaries
└── tasks.md           # Atomic, checkable implementation tasks
```

Open `specs/000001-add-api-rate-limiting/specification.md`, declare the exact `files:` and `tests.files:` in YAML frontmatter (used later by drift detection and JUnit test attribution), and write testable **GIVEN / WHEN / THEN** Acceptance Criteria:

```markdown
---
id: '000001'
kind: spec
title: Add API Rate Limiting
status: draft
version: 0.2.0
files:
  - src/api/rate_limit.py
  - src/api/app.py
tests:
  required: true
  files:
    - tests/test_rate_limit.py
---

## Acceptance Criteria

- [ ] **AC-1:** **GIVEN** a client sending <= 60 requests/minute, **WHEN** requests hit `/api/*`, **THEN** every request succeeds with `X-RateLimit-Remaining` headers.
- [ ] **AC-2:** **GIVEN** a client exceeding 60 requests/minute, **WHEN** the 61st request arrives, **THEN** the API returns HTTP `429 Too Many Requests` with a `Retry-After` header.
- [ ] **AC-3:** **GIVEN** `/health` requests, **WHEN** polled repeatedly, **THEN** health endpoints are exempt from rate limiting.
```

> **Common Pitfall:** Leaving vague requirements like *"handle errors gracefully"* or *"fast response"* invites AI agents to invent behavior. If something is genuinely undecided, write `[NEEDS CLARIFICATION: Should limits be per-IP or per-API-key?]` — Stage 5 is built to catch and resolve these before coding starts.

---

## Stage 5 — Clarify & Approve (The Human Checkpoint)

Before letting an AI agent write production code, eliminate every ambiguity and check template conformance:

```bash
# 1. Scan for [NEEDS CLARIFICATION], TBD, TODO, and missing BDD clauses
spechatch clarify 000001

# 2. If markers exist, resolve them interactively (or edit specification.md directly)
spechatch resolve 000001

# 3. Once 0 markers remain, transition status: draft -> clarified
spechatch clarify 000001 --mark-clarified

# 4. Audit template conformance against .spechatch/templates/ (or built-in templates)
spechatch inspect 000001
```

Now review `specification.md`, `plan.md`, and `tasks.md` as the **human decision-maker**. Once satisfied, transition the spec's frontmatter `status:` from `clarified` to `approved` (and then `in_progress` when coding begins).

> **Why this checkpoint matters:** Catching a missing edge case in a 40-line Markdown spec takes 30 seconds. Catching it after an AI agent has modified 12 source files takes 30 minutes.

---

## Stage 6 — Implement with Your AI Agent & Track Progress

With your constitution, compiled IDE rules, and approved spec in place, prompt your AI agent:

> *"Load project context with `spechatch_context` for spec `000001`, then implement the atomic tasks in `specs/000001-add-api-rate-limiting/tasks.md` and write tests covering `AC-1`–`AC-3`."*

As tasks are completed and checked off (`- [x]`) in `tasks.md`, track live progress:

```bash
# Inspect tasks.md progress (completed / total)
spechatch step 000001
```

---

## Stage 7 — Enforce Quality, Drift & Security Gates

Install `spechatch`'s managed Git pre-commit hook once so drift is caught automatically on every commit:

```bash
# 1. Install managed pre-commit hook (idempotent; safe alongside existing hooks)
spechatch install-hooks

# 2. Verify spec-to-code drift, frontmatter validity, linked test files, and agent target drift
spechatch verify --staged
spechatch agents check

# 3. Run built-in SDD security audit (secrets, bidi Unicode, prompt injection, hook safety)
spechatch security audit

# 4. Run configured test runners and attribute JUnit results directly to spec 000001
spechatch test run
```

> **What `spechatch verify --staged` catches:**
> - Staged code files modified without updating a linked spec (in `strict` mode).
> - Specs marked `done` with unchecked `AC-*` checkboxes.
> - Missing or deleted test files declared in `tests.files`.
> - Edited generated IDE rule files (`.cursor/rules/*.mdc`) that drifted from `.spechatch/agents/`.

---

## Stage 8 — Ship Cleanly & Scale to a Team

### 8.1. Finalize the Spec, Bump Version & Update Roadmap/Changelog

Once every Acceptance Criterion (`AC-1`–`AC-3`) is verified by tests:

1. Check off every `- [x] **AC-*`** in `specification.md` and set `status: done`.
2. Synchronize SemVer, `specs/ROADMAP.md`, and `CHANGELOG.md`:

```bash
# 1. Bump SemVer atomically across pyproject.toml / package.json / Cargo.toml / README.md / lockfile
spechatch version bump minor

# 2. Regenerate specs/ROADMAP.md from all spec frontmatter
spechatch roadmap sync

# 3. Generate/update Keep-a-Changelog CHANGELOG.md from completed specs
spechatch changelog -o CHANGELOG.md

# 4. Final full verification before committing
spechatch verify
```

Commit your changes on `feature/000001-api-rate-limiting`, open a PR (or merge into `develop`), and ship!

### 8.2. Optional Next Steps: CI Gates & Team Incubator

When your repository grows to multiple engineers or parallel AI agents:

- **Drop-in GitHub Actions / GitLab CI gates:**
  ```bash
  spechatch ci init --provider github
  ```
- **Self-hosted Multi-Project Incubator Server** (atomic cross-branch IDs, advisory spec leases, human-only phase approvals, JUnit regression tracking, and org rule pack registry):
  ```bash
  # Scaffold production Dockerfile & docker-compose.yml
  spechatch incubator init

  # Start locally with Bearer API-key auth & RBAC enforced
  spechatch serve --auth

  # Point your CLI + MCP server at the Incubator (zero MCP reconfiguration needed!)
  spechatch secret put URL http://127.0.0.1:8787
  spechatch secret put API_KEY shk_your_key_here
  spechatch secret put AUTO_SYNC true
  ```

See [Incubator Server Setup](./incubator-setup.md) and [Universal Agent Compiler](./universal-agent-compiler.md) to go deeper.
