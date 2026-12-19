# AI Agent Security & Prompt-Injection Defense

> **Other guides:** [Methodology & Philosophy](./methodology-and-philosophy.md) · [AI Agents & Native MCP](./ai-agents-and-mcp.md) · [Universal Agent Compiler](./universal-agent-compiler.md) · [Complete CLI Reference](./cli-reference.md)

---

## 1. Project Overview

**SpecHatch** (`spechatch`) is an open-source, Git-first Spec-Driven Development (SDD) CLI and native 11-tool Model Context Protocol (MCP) server for teams building software with AI coding agents (Cursor, Claude Code, Codex, GitHub Copilot, Antigravity, Windsurf, Cline, Roo, and Continue).

**The problem it addresses:** Modern AI coding agents automatically ingest repository instructions (`.cursor/rules/`, `.claude/`, `.agents/`, `CLAUDE.md`, `AGENTS.md`, `specs/`), install community skill/rule packs, execute terminal commands, and modify code across repositories. This creates two closely related failure modes:

1. **Indirect Prompt Injection & Supply-Chain Poisoning (OWASP LLM01):** Malicious or hidden instructions embedded in third-party skill packs, PR diffs, Markdown specs, or rule files (including invisible Unicode bidirectional/zero-width characters or `curl | sh` payloads) can hijack an agent into exfiltrating secrets or running unauthorized commands.
2. **Unconstrained Tool Execution & Silent Drift:** Without least-privilege IDE sandboxes, canonical command entrypoints, and human-only approval gates, a compromised or drifting agent can bypass verification, alter repository controls, or self-approve its own changes.

---

## 2. Challenge Approach & Where Safeguards Act

Rather than relying solely on probabilistic runtime LLM classifiers, SpecHatch enforces **deterministic, zero-LLM defense-in-depth** across four distinct layers of the AI coding lifecycle:

```mermaid
flowchart LR
    A["Untrusted Repo / Pack<br/>(rules, skills, specs, PRs)"] --> B["Layer 1: Static & Pre-Install Scan<br/>spechatch security audit<br/>spechatch agents market"]
    B --> C["Layer 2: IDE Sandbox Compiler<br/>spechatch sandbox compile<br/>(paths, network, env, cmds)"]
    C --> D["Layer 3: Pre-Commit & CI Gate<br/>spechatch verify --staged<br/>spechatch security scan (SARIF)"]
    D --> E["Layer 4: Human-Only Approval<br/>actor_type=human + RBAC<br/>immutable auth_audit_events"]
```

### Layer 1 — Separating Instructions from Untrusted Content (Pre-Install & Static Audit)
- **Where it acts:** Before third-party agent packs are installed (`spechatch agents market`) and continuously on local/CI files (`spechatch security audit --category ai-rules`).
- **What it catches:**
  - Hidden Unicode characters (bidi overrides, zero-width joiners/spaces, tag characters) concealed inside `.agents/`, `.cursor/`, `.claude/`, `CLAUDE.md`, `AGENTS.md`, and `specs/`.
  - Unsafe shell execution patterns (`curl ... | sh`, `wget ... | bash`, destructive shell pipes) embedded in agent rules or skills.
  - Leaked credentials (`shk_*`, AWS access keys, private key headers, webhook URLs, non-local DB URIs with passwords) across `spechatch.project.yml`, specs, and workspace files (`--category secrets`), plus unpinned GitHub Actions and `write-all` CI permissions (`--category ci`).
  - Inline false-positive suppression is explicit and auditable (`<!-- spechatch-security-ignore -->`).

### Layer 2 — Authorizing Tool Calls & Constraining Blast Radius (IDE Sandbox Policy Compiler)
- **Where it acts:** At the IDE runtime boundary via declarative policies declared in `spechatch.project.yml` (`sandbox:`) and compiled with `spechatch sandbox compile` into native IDE configs (`claude-code`, `cursor`, `codex`, `jetbrains`, `vscode`).
- **What it enforces:**
  - `writable_paths`: Restricts which directories an agent may modify.
  - `network.mode: allowlist` + `allowed_domains`: Blocks arbitrary outbound exfiltration.
  - `deny_env_vars`: Prevents sensitive environment variables (e.g., `AWS_SECRET_ACCESS_KEY`) from reaching agent subprocesses.
  - `allowed_executables` & `commands.forbid_raw`: Restricts command execution to declared canonical entrypoints (e.g., `make test`, `uv run pytest`).
  - `fail_if_unavailable: true`: Fails closed if sandboxing cannot be applied.
  - **MCP Tool Surface Minimization:** `spechatch mcp --profile core` reduces the exposed MCP surface to 5 essential lifecycle tools (vs. 11 in `full`), with read-only guardrails on orientation tools (`spechatch_context`, `spechatch_doctor`, `spechatch_verify`).

### Layer 3 — Pre-Commit & CI Verification with Visible Security Decisions
- **Where it acts:** Locally via Git pre-commit hooks (`spechatch verify --staged`) and in CI/CD pipelines (`spechatch security audit` / `spechatch security scan`).
- **What it makes visible:**
  - Every finding carries a deterministic rule code, severity (`critical`, `high`, `medium`, `low`), exact file path, line number, and remediation hint.
  - Supports machine-readable **JSON** and **SARIF 2.1.0** (`--sarif -o security.sarif`) for native GitHub Code Scanning alerts.
  - `spechatch security scan --include-audit` merges SpecHatch's built-in Layer 1 audit with external Layer 2 scanners (`ruff`, `pip-audit`, `bandit`, `gitleaks`, etc.) under a unified `--fail-on` policy.
  - `spechatch verify --staged` blocks unapproved spec-to-code drift, governed architectural decision (`DEC-*`) violations, and dead test links.

### Layer 4 — Human-Only Approval Gates & Immutable Audit Trail (Optional Team Incubator)
- **Where it acts:** At lifecycle promotion boundaries (`approved`, `done`) on the Incubator server (`SPECHATCH_AUTH_ENABLED=true` by default).
- **What it enforces:**
  - API keys carry a typed `actor_type` (`human`, `agent`, `ci`). Transitions requiring human sign-off (`spechatch approve`) are **strictly rejected** for `agent` and `ci` keys (`403 Forbidden`) and cryptographically bound to `content_hash` and `constitution_hash`.
  - Every privileged operation (user/key creation, revocation, role change, approval) is recorded in an immutable `auth_audit_events` table (`spechatch incubator audit`).

---

## 3. Supporting Evidence

### Reproducible Local Verification
Install and run the security safeguards directly on any repository (including SpecHatch itself):

```bash
pip install "spechatch[mcp]"

# Layer 1: Static SDD, secret, AI-rule prompt-injection & CI workflow audit
spechatch security audit
spechatch security audit --category ai-rules --fail-on medium --json

# Layer 1 + Layer 2: Unified SARIF 2.1.0 export for GitHub Code Scanning
spechatch security scan --include-audit --sarif -o security.sarif

# Layer 2: Compile canonical sandbox policies across AI IDEs (dry-run preview)
spechatch sandbox compile --dry-run

# Layer 3: Pre-commit spec drift & governed decision check
spechatch verify --staged
```

### Automated Test Suites & Shipped Specs
SpecHatch's own repository ships with **454 automated tests** (`make check`: `ruff`, `mypy --strict`, `pytest`), including dedicated security test suites and specifications:

| Area | Automated Test Suite | Governing Spec / Doc |
| :--- | :--- | :--- |
| **Layer 1 Static & AI-Rule Audit (incl. hidden Unicode, secrets, SARIF)** | [`tests/test_security_audit.py`](https://github.com/ctasca/spechatch/blob/main/tests/test_security_audit.py) | [`specs/000087-*`](https://github.com/ctasca/spechatch/tree/main/specs) |
| **Layer 2 External Scanner Orchestration & SARIF Merge** | [`tests/test_security_scan.py`](https://github.com/ctasca/spechatch/blob/main/tests/test_security_scan.py) | [`docs/project-config-reference.md`](./project-config-reference.md) |
| **Cross-IDE Sandbox Policy Compiler** | [`tests/test_sandbox_compiler.py`](https://github.com/ctasca/spechatch/blob/main/tests/test_sandbox_compiler.py) | [`specs/000096-*`](https://github.com/ctasca/spechatch/tree/main/specs) |
| **Marketplace Pre-Install Prompt-Injection Scanner** | [`tests/test_agents_market.py`](https://github.com/ctasca/spechatch/blob/main/tests/test_agents_market.py) | [`docs/ai-agents-and-mcp.md`](./ai-agents-and-mcp.md) |
| **Secure-by-Default Auth, RBAC & Human-Only Approvals** | [`tests/test_incubator_security_and_settings.py`](https://github.com/ctasca/spechatch/blob/main/tests/test_incubator_security_and_settings.py) | [`docs/incubator-setup.md`](./incubator-setup.md) |
| **Secret Isolation & `0600` Storage** | [`tests/test_secrets.py`](https://github.com/ctasca/spechatch/blob/main/tests/test_secrets.py) | [`SECURITY.md`](https://github.com/ctasca/spechatch/blob/main/SECURITY.md) |

- **90-Second Product Demo (MP4):** [spechatch.dev/clips/spechatch-demo-captioned.mp4](https://spechatch.dev/clips/spechatch-demo-captioned.mp4)
- **Live Dogfooding Evidence:** All 160+ specs, architectural decisions, and test links that built SpecHatch itself live in [`specs/ROADMAP.md`](https://github.com/ctasca/spechatch/blob/main/specs/ROADMAP.md).

---

## 4. Known Limitations & Areas for Improvement

Security defenses should state their boundaries clearly:

1. **Governance & IDE Layer, Not a Runtime LLM Firewall:** SpecHatch does not sit inline inside an LLM's token stream to classify arbitrary runtime web pages, emails, or third-party MCP tool outputs at inference time. It is designed to **complement** runtime prompt-injection firewalls by hardening the repository, rule supply chain, IDE sandbox, and approval boundaries.
2. **Heuristic / Pattern-Based Static Scanning:** Layer 1 AI-rule scanning uses deterministic rules (Unicode bidi/zero-width detection, shell pipe patterns, secret regexes). While fast, explainable, and immune to prompt injection itself, purely static patterns can have **false negatives** against novel natural-language social engineering or heavily obfuscated semantic payloads.
3. **IDE Runtime Enforcement Dependency:** `spechatch sandbox compile` compiles accurate least-privilege policy files for each supported IDE, but actual runtime enforcement depends on the target IDE/agent honoring its own sandbox configuration and not being launched with bypass flags.
4. **Local Mode Trust Model:** In solo local-only Git mode (without the optional Incubator server), a developer or local process with unrestricted shell access can bypass Git hooks (`--no-verify`). Enforcing `spechatch verify` and `spechatch security audit` in protected CI branches and using the authenticated Incubator server closes this gap for teams.
5. **Planned Improvements:** Expanding runtime MCP tool-call policy checks, adding semantic/AST-aware inspection for agent skill scripts, and broadening native sandbox compiler targets as more AI IDEs standardize declarative sandbox schemas.
