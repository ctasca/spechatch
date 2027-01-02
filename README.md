<p align="center">
  <img src="https://raw.githubusercontent.com/ctasca/spechatch/main/media/spechatch-logo.svg" alt="spechatch — Spec-Driven Incubator" width="340" />
</p>

<p align="center">
  <strong>Stop AI coding agents from drifting off-spec.</strong><br/>
  Git-first Spec-Driven Development CLI, <strong>11-tool MCP server</strong>, Architectural Decision Memory, and 9-IDE rules, skills &amp; sandbox sync.
</p>

<p align="center">
  <a href="https://spechatch.dev"><strong>Documentation (spechatch.dev)</strong></a> ·
  <a href="https://pypi.org/project/spechatch/"><strong>PyPI</strong></a> ·
  <a href="#30-second-quickstart"><strong>30s Quickstart</strong></a> ·
  <a href="https://glama.ai/mcp/servers/ctasca/spechatch"><strong>Glama MCP</strong></a> ·
  <a href="https://github.com/ctasca/spechatch/blob/main/specs/ROADMAP.md"><strong>Live Roadmap</strong></a>
</p>

<div align="center">

![Version](https://img.shields.io/badge/version-0.148.0-6366f1)
[![CI](https://github.com/ctasca/spechatch/actions/workflows/ci.yml/badge.svg?branch=develop)](https://github.com/ctasca/spechatch/actions/workflows/ci.yml)
[![Python 3.11+](https://img.shields.io/badge/python-3.11%2B-3776ab?logo=python&logoColor=white)](https://www.python.org/)
[![License: MIT](https://img.shields.io/badge/license-MIT-blue.svg)](https://github.com/ctasca/spechatch/blob/main/LICENSE)
[![OpenSSF Best Practices](https://www.bestpractices.dev/projects/18542/badge)](https://www.bestpractices.dev/projects/18542)
<br/>
[![SpecHatch Specs](https://img.shields.io/badge/spechatch%20specs-265%20verified-10b981?logoWidth=16&logo=data:image/svg%2Bxml;base64,PHN2ZyB4bWxucz0iaHR0cDovL3d3dy53My5vcmcvMjAwMC9zdmciIHZpZXdCb3g9IjI2IDEyIDc2IDEwMCI%2BPGRlZnM%2BPGxpbmVhckdyYWRpZW50IGlkPSJnIiB4MT0iMCUiIHkxPSIwJSIgeDI9IjEwMCUiIHkyPSIxMDAlIj48c3RvcCBvZmZzZXQ9IjAlIiBzdG9wLWNvbG9yPSIjYTViNGZjIi8%2BPHN0b3Agb2Zmc2V0PSIxMDAlIiBzdG9wLWNvbG9yPSIjNjM2NmYxIi8%2BPC9saW5lYXJHcmFkaWVudD48L2RlZnM%2BPHBhdGggZD0iTTM5IDQ2QzQyIDI1IDUzIDE2IDY0IDE2czIyIDkgMjUgMzBsLTEzLTYtMTIgOC0xMi04eiIgZmlsbD0idXJsKCNnKSIvPjxyZWN0IHg9IjQ0IiB5PSI0MiIgd2lkdGg9IjQwIiBoZWlnaHQ9IjMwIiByeD0iNiIgZmlsbD0iIzBmMTcyYSIgc3Ryb2tlPSIjMjJkM2VlIiBzdHJva2Utd2lkdGg9IjUiLz48cGF0aCBkPSJNNTEgNTZsNiA2IDEyLTEyIiBmaWxsPSJub25lIiBzdHJva2U9IiMyMmQzZWUiIHN0cm9rZS13aWR0aD0iNiIgc3Ryb2tlLWxpbmVjYXA9InJvdW5kIiBzdHJva2UtbGluZWpvaW49InJvdW5kIi8%2BPHBhdGggZD0iTTMzIDY0bDEzIDggMTAtOCA4IDggOC04IDEwIDggMTMtOGMxIDI2LTEzIDQ0LTMxIDQ0UzMyIDkwIDMzIDY0eiIgZmlsbD0idXJsKCNnKSIvPjwvc3ZnPg%3D%3D)](https://github.com/ctasca/spechatch/blob/main/specs/ROADMAP.md)
[![MCP](https://img.shields.io/badge/MCP-11%20tools-0891b2)](https://modelcontextprotocol.io/)
[![M8ven Score](https://m8ven.ai/badge/mcp/ctasca-spechatch-7tf9zw?v=14dc1e2451ad357b10ad9c3318a7361d)](https://m8ven.ai/mcp/ctasca-spechatch-7tf9zw?s=readme)
[![SpecHatch MCP server – quality and maintenance score on Glama](https://glama.ai/mcp/servers/ctasca/spechatch/badges/score.svg)](https://glama.ai/mcp/servers/ctasca/spechatch)

</div>

---

## 30-Second Quickstart

Works with **any programming language** (Python, TypeScript/JS, Go, Rust, PHP, Java, etc.) — 100% local in Git, zero server or LLM keys required:

```bash
# 1. Install (Python 3.11+ — pip, pipx, or uv; add ,incubator for the optional team server)
pip install "spechatch[mcp]"
# or: pipx install "spechatch[mcp]"
# or: uv tool install "spechatch[mcp]"

# 2. Interactive setup wizard (scans your stack, configures IDEs, constitution & skills)
spechatch setup

# 3. Draft, clarify & verify your first spec
spechatch new spec "Add OAuth Login"
spechatch clarify 000001
spechatch verify --staged
```

Then open your AI editor (**Cursor, Claude Code, Codex, GitHub Copilot, Antigravity, Windsurf**) and run the SDD loop with built-in slash commands:

1. **`/spechatch-context`** — Load your project constitution, active specs, and active `DEC-*` architectural decisions.
2. **`/spechatch-driven-development`** — Specify (BDD `GIVEN / WHEN / THEN` ACs) → Clarify → Plan → Tasks → Human approval → Implement → Verify.
3. **`/spechatch-review`** · **`/spechatch-release`** · **`/spechatch-security`** · **`/spechatch-triage`** · **`/spechatch-onboard`** · **`/spechatch-search`** · **`/spechatch-understand`** · **`/spechatch-decisions`** · **`/spechatch-ask`** — Run spec-grounded PR reviews, TDLE release gates, security/sandbox audits, bug/hotfix triage, 5-minute onboarding, and zero-LLM local search & Q&A.

## What Gets Created in Git

Plain Markdown + YAML frontmatter — easy to diff, review, and version alongside your code:

```text
your-repo/
├── spechatch.project.yml         # Paths, statuses, test runners & IDE targets
├── specs/
│   ├── constitution.md           # Stack, architecture & security guardrails
│   ├── ROADMAP.md                # Auto-generated roadmap & decisions ledger
│   ├── decisions/
│   │   └── DEC-0001-*.md         # Architectural choice & rejected alternatives
│   └── 000001-add-oauth-login/
│       ├── specification.md      # Intent, scope & BDD GIVEN/WHEN/THEN ACs
│       ├── plan.md               # Architecture, contracts & test strategy
│       └── tasks.md              # Atomic, checkable implementation slices
└── .agents/ .cursor/ .claude/    # Synced rules, skills & IDE sandbox policies
```

## Built with SpecHatch (Live Example)

> **SpecHatch is built end-to-end with SpecHatch itself** following the **[specdriven.ai](https://specdriven.ai)** methodology — every feature, bugfix, hotfix, and architectural decision across **200+ shipped specs** lives right inside this repository.

| Artifact in This Repo | What You Can Inspect |
| :--- | :--- |
| [**`specs/`**](https://github.com/ctasca/spechatch/tree/main/specs) | 200+ real specs, epics, bugfixes, hotfixes & brainstorms |
| [**`specs/ROADMAP.md`**](https://github.com/ctasca/spechatch/blob/main/specs/ROADMAP.md) | Live auto-generated roadmap & architectural decisions ledger |
| [**`specs/constitution.md`**](https://github.com/ctasca/spechatch/blob/main/specs/constitution.md) | Real Phase 0 stack, architecture & security guardrails |
| [**`specs/decisions/`**](https://github.com/ctasca/spechatch/tree/main/specs/decisions) | Real `DEC-*` records with rationale & rejected alternatives |
| [**`spechatch.project.yml`**](https://github.com/ctasca/spechatch/blob/main/spechatch.project.yml) | Real project config (runners, statuses, IDE targets & scanners) |
| [**Spec `000112`**](https://github.com/ctasca/spechatch/tree/main/specs/000112-simplify-readme-md-consolidate-deep-references-into-docs-and) | The actual `specification.md`, `plan.md` & `tasks.md` that simplified this README |

## Why SpecHatch?

| Capability | What It Solves |
| :--- | :--- |
| **Enforceable SDD & TDLE Lifecycle** | Full Truth-Driven Lifecycle Engineering (TDLE) & SDD governance: catches `[NEEDS CLARIFICATION]` markers, template drift, dead test links, polyglot anti-"fake-green" test shortcuts (`--lint-tests` across Python, JS/TS, Go, Rust & PHP), `ROADMAP.md` drift, and emits SHA-256 Release Truth Bundles (`spechatch attest`). |
| **Architectural Decision Memory (`DEC-*`)** | Records *why* you chose X and explicitly rejected Y — auto-injected into every fresh agent session via `spechatch_context` so agents stop reverting deliberate decisions. |
| **Native 11-Tool MCP Server** | Compact `full` (11 tools) and `core` (5 tools) profiles with strict schema token budgets and read-only guardrails (`spechatch mcp`). |
| **9-IDE Rules, Skills & Sandbox Compiler** | Write once → compile rules, skills, and IDE sandbox policies across Antigravity, Cursor, Claude Code, Codex, Copilot, Windsurf, Cline, Roo & Continue. |
| **Canonical Command Entrypoints** | Declare your `Makefile`, `Justfile`, `Taskfile`, `package.json`, or custom scripts once (`forbid_raw` + `require_confirmation`) so agents never bypass quality gates or invoke raw tools. |
| **Zero-LLM Local Intelligence** | Deterministic `search`, `understand`, `ask`, `hatch` (brownfield onboarding), `status` cockpit, `security audit/scan` (SARIF 2.1.0), and Keep a Changelog `changelog`. |
| **Optional Team Incubator** | Stateless FastAPI + PostgreSQL (Neon) / MySQL / SQLite server with auth enabled by default, atomic cross-branch IDs, advisory leases, human-only approvals, JUnit attribution & webhooks. |

## Truth-Driven Lifecycle Engineering (TDLE)

**SpecHatch** provides end-to-end support for **Truth-Driven Lifecycle Engineering (TDLE)** — disciplined Spec-Driven Development framed around a Git-backed Single Source of Truth (SSOT), multi-harness agent governance, anti-drift & polyglot anti-"fake-green" verification, and tamper-evident release attestations:

| TDLE Pillar | How SpecHatch Implements It |
| :--- | :--- |
| **Git-First Single Source of Truth (SSOT)** | `spechatch.project.yml`, SHA-256-hashed `specs/constitution.md`, strict Pydantic frontmatter, `DEC-*` Architectural Decision Memory (with rejected alternatives), and auto-generated `specs/ROADMAP.md`. |
| **Multi-Harness Governance** | 9-IDE compiler (`spechatch agents sync` / `compile`), canonical command entrypoints, IDE sandbox policies, and the native 11-tool MCP server (`spechatch mcp`). |
| **Drift & Scope Guards** | `spechatch clarify`, `spechatch inspect`, and `spechatch verify --staged` / `--diff <base>` (living-spec drift, `scope:` creep guard, `DEC-*` governed-file checks, dead `tests.paths`, and roadmap drift). |
| **Polyglot Anti-"Fake-Green" Test Linting** | Opt-in `verify.lint_tests: true` / `spechatch verify --lint-tests` statically flags empty tests, trivial constant assertions (`assert True`, `expect(true).toBe(true)`), unconditional skips, and zero-assertion tests across **Python, JS/TS, Go, Rust, and PHP** — automatically diff-scoped on `--staged`/`--diff` so legacy tests never block unrelated team PRs. |
| **Verification & Lifecycle Gates** | Human-gated checkpoints (`approved`, `done`), post-merge living revisions (`spechatch revise`), and `spechatch test run` JUnit XML attribution + regression tracking in the Incubator. |
| **Release Truth Bundle Attestation** | `spechatch attest -o truth-bundle.json [--junit ...] [--sarif ...] [--lint-tests]` emits a deterministic SHA-256 JSON manifest of constitution, specs, decisions, verification, and test/security summaries; `spechatch attest --verify` detects both JSON tampering and repo drift. |

> Deep dive into TDLE architecture, polyglot anti-fake-green linting, inline opt-outs, and CI release workflows in **[Truth-Driven Lifecycle Engineering (TDLE)](https://github.com/ctasca/spechatch/blob/main/docs/truth-driven-lifecycle-engineering.md)**.

## 90-Second Demo

**[Watch the 90-second captioned product demo (MP4)](https://spechatch.dev/clips/spechatch-demo-captioned.mp4)** · **[Try SpecHatch MCP on Glama](https://glama.ai/mcp/servers/ctasca/spechatch)**

## Everyday Commands

> **Hands-free with MCP:** Once the MCP server (`spechatch mcp`) is configured by `spechatch setup`, your AI coding agent runs most of these automatically — you rarely need to type them by hand.

| Stage | Command | What It Does |
| :--- | :--- | :--- |
| **Setup** | `spechatch setup` | Interactive onboarding wizard (`--yes` for defaults) |
| **Author** | `spechatch new spec "..."` | Scaffold a spec, epic, bugfix, hotfix, brainstorm, or nice-to-have |
| | `spechatch clarify <id>`<br>`spechatch inspect <id>` | Catch ambiguities and template drift before coding |
| | `spechatch decisions add -i` | Record a `DEC-*` architectural decision and rejected alternatives |
| **Explore** | `spechatch search "<query>"` | Fast local BM25 search across specs, `closed_reason`, and `DEC-*` decisions |
| | `spechatch understand <id>` | Technical or non-technical brief of what actually shipped |
| | `spechatch status --board`<br>`spechatch status --graph` | Terminal cockpit, Kanban board, or epic dependency tree |
| | `spechatch board` (`--local`) | Live interactive browser Spec Board & Dependency Graph (`[ Board \| Graph \| Decisions ]`) |
| | `spechatch ask "<question>"` | Zero-LLM deterministic Q&A over official `spechatch.dev` guides |
| **Verify** | `spechatch test run` | Run configured test runners and attribute JUnit results to specs |
| | `spechatch verify --staged --lint-tests` | Pre-commit drift, decision-scope, test-link & polyglot anti-fake-green guard |
| | `spechatch security audit`<br>`spechatch security scan` | Layer 1 static SDD/sandbox audit + Layer 2 SARIF scanners |
| **Ship** | `spechatch roadmap sync`<br>`spechatch changelog` | Regenerate `specs/ROADMAP.md` and Keep a Changelog `CHANGELOG.md` |
| | `spechatch attest -o truth.json` | Emit or `--verify` a deterministic SHA-256 Release Truth Bundle |
| **MCP** | `spechatch mcp` | Start the native stdio MCP server (`--profile full\|core`) |

> See every command, subcommand, flag, and exit code in the **[Complete CLI Reference](https://github.com/ctasca/spechatch/blob/main/docs/cli-reference.md)** or on **[spechatch.dev/guides/cli-reference](https://spechatch.dev/guides/cli-reference/)**.

## Documentation Guides

Read the full interactive docs on **[spechatch.dev](https://spechatch.dev)** or directly on GitHub.

### Featured Guides (`spechatch.dev`)

| Guide | Topics |
| :--- | :--- |
| **[Spec-Driven Development Tools Compared](https://spechatch.dev/guides/spec-driven-development-tools-compared/)** | Side-by-side comparison of SDD tools, local Git workflows, MCP integration & verification gates |
| **[Sync Cursor, Claude Code & Copilot Rules](https://spechatch.dev/guides/sync-cursor-claude-copilot-rules/)** | Compile one canonical rule & skill catalog across 9 AI IDEs without drift |
| **[Prevent AI Coding Agent Drift](https://spechatch.dev/guides/prevent-ai-coding-agent-drift/)** | Constitution guardrails, Architectural Decisions (`DEC-*`), Lessons Learned (`LL-*`) & anti-fake-green gates |
| **[Retrospectives & Human-AI Planning Poker](https://spechatch.dev/guides/retrospectives-and-planning-poker/)** | Strict Fibonacci estimation (`spechatch estimate`), blind-reveal `/spechatch-planning-poker` & evidence-based `spechatch retro` |
| **[Bundled Skills & Rules Catalog](https://spechatch.dev/guides/bundled-skills-and-rules/)** | Full catalog of core & optional skills, installation commands & daily workflow cheatsheet |

### Reference Guides (GitHub)

| Guide | Topics |
| :--- | :--- |
| **[Complete Step-by-Step Guide](https://github.com/ctasca/spechatch/blob/main/docs/step-by-step-guide.md)** | Linear 8-stage walkthrough from install and shell completions to a verified release |
| **[Getting Started (Local SDD)](https://github.com/ctasca/spechatch/blob/main/docs/getting-started.md)** | Repo scanning, spec authoring & promotion, `ROADMAP.md`, versioning & `CHANGELOG.md` |
| **[Methodology & Philosophy](https://github.com/ctasca/spechatch/blob/main/docs/methodology-and-philosophy.md)** | SDD + TDLE + TDD + BDD (`GIVEN / WHEN / THEN`), anti-fake-green linting, Truth Bundles & canonical entrypoints |
| **[Truth-Driven Lifecycle Engineering (TDLE)](https://github.com/ctasca/spechatch/blob/main/docs/truth-driven-lifecycle-engineering.md)** | Polyglot anti-fake-green test linting (`verify.lint_tests`), `--staged`/`--diff` team scoping & SHA-256 `spechatch attest` Truth Bundles |
| **[Harness Engineering (Lessons, Invalidation & Repair Loops)](https://github.com/ctasca/spechatch/blob/main/docs/harness-engineering.md)** | Compounding `LL-*` lessons + JUnit `error_signature` matching, selective `depends_on:` invalidation, bounded repair loops & `--review-package` |
| **[External Spec Linking](https://github.com/ctasca/spechatch/blob/main/docs/external-spec-linking.md)** | 13 tracker providers (Jira, GitHub Issues/PRs/Projects, Linear, etc.), `spechatch link`, Incubator REST API & `spec.linked` webhooks |
| **[`spechatch.project.yml` & `SPECHATCH_*` Env Reference](https://github.com/ctasca/spechatch/blob/main/docs/project-config-reference.md)** | Full project config schema, multi-language test runners & every `SPECHATCH_*` variable |
| **[AI Agents & Native MCP](https://github.com/ctasca/spechatch/blob/main/docs/ai-agents-and-mcp.md)** | Bundled skills/rules catalog, custom packs, IDE integration & 11-tool MCP server |
| **[AI Agent Security & Prompt-Injection Defense](https://github.com/ctasca/spechatch/blob/main/docs/agent-security-and-prompt-injection.md)** | Defense-in-depth architecture, static/pre-install rule scanning, IDE sandboxing, SARIF 2.1.0 & known limitations |
| **[Universal Agent Compiler](https://github.com/ctasca/spechatch/blob/main/docs/universal-agent-compiler.md)** | Canonical IR, 9-IDE compilation matrix, brownfield import & Org Pack Registry |
| **[Architectural Decision Registry](https://github.com/ctasca/spechatch/blob/main/docs/architectural-decisions.md)** | Standalone `DEC-*` files, interactive `-i` wizard, retirement & anti-rot guards |
| **[Incubator Server & HTTP/SSE API](https://github.com/ctasca/spechatch/blob/main/docs/incubator-setup.md)** | FastAPI server, Neon PostgreSQL/MySQL/SQLite, RBAC, Docker & complete API table |
| **[Cloud Deployment Guide](https://github.com/ctasca/spechatch/blob/main/docs/cloud-deployment-guide.md)** | Google Cloud Run + Neon, Cloudflare Containers, and Fly.io deployment recipes |
| **[Webhooks & Notifications](https://github.com/ctasca/spechatch/blob/main/docs/webhooks-and-notifications.md)** | HMAC-SHA256 signed Slack, Discord, Microsoft Teams & custom JSON/Markdown alerts |
| **[Complete CLI Reference](https://github.com/ctasca/spechatch/blob/main/docs/cli-reference.md)** | Exhaustive reference of every CLI command, flag, example & exit code |

## Optional Team Incubator & Docker

Ready to coordinate multiple developers, branches, or CI pipelines? Add the `[incubator]` extra (auth is enabled by default):

```bash
pip install "spechatch[incubator,mcp]"   # or: uv tool install "spechatch[incubator,mcp]"
spechatch admin init                     # One-time superuser & human API key
spechatch serve                          # Starts authenticated FastAPI server on 127.0.0.1:8787
```

For Docker (`spechatch incubator init`), Neon PostgreSQL, MySQL/MariaDB (`[mysql]`), RBAC, and the full HTTP/SSE API reference, see **[Incubator Server Setup](https://github.com/ctasca/spechatch/blob/main/docs/incubator-setup.md)** and **[Cloud Deployment Guide](https://github.com/ctasca/spechatch/blob/main/docs/cloud-deployment-guide.md)**.

## Contributing & License

- **License:** MIT — see [LICENSE](https://github.com/ctasca/spechatch/blob/main/LICENSE) and [SECURITY.md](https://github.com/ctasca/spechatch/blob/main/SECURITY.md).
- **Contributing:** Local dev setup and quality gates in [CONTRIBUTING.md](https://github.com/ctasca/spechatch/blob/main/CONTRIBUTING.md).
- **Changelog:** Auto-generated from shipped specs in [CHANGELOG.md](https://github.com/ctasca/spechatch/blob/main/CHANGELOG.md).
