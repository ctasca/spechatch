# Security Policy

## Supported Versions

Security fixes are released on the latest minor version of `spechatch`:

| Version | Supported |
| :--- | :--- |
| Latest `0.x` release (`>= 0.72.x`) | ✅ Yes |
| Older `0.x` releases | ❌ No |

---

## Reporting a Vulnerability

**Please do not report security vulnerabilities through public GitHub issues, pull requests, or discussions.**

Instead, report vulnerabilities privately using **GitHub Private Vulnerability Reporting**:

- Open a private advisory at: https://github.com/ctasca/spechatch/security/advisories/new

Please include as much detail as possible to help reproduce and triage the issue:
- Affected `spechatch` version (`spechatch --version`) and Python version
- Component affected (CLI, MCP server, Agent Compiler / rules & skills packs, Security audit/scan engine, Incubator API, secrets store, webhooks, or Docker image)
- Step-by-step reproduction instructions or minimal proof of concept
- Potential impact and any suggested remediation

### Response Timeline

- **Acknowledgement:** within **72 hours**
- **Triage & status update:** within **7 days**
- **Coordinated disclosure:** we will work with you to validate, patch, publish a release to PyPI, and credit you (if desired) in the GitHub Security Advisory.

---

## Security Baseline for Operators & Teams

When running `spechatch` in team or production environments, follow these built-in guardrails:

1. **Authentication is enabled by default (`SPECHATCH_AUTH_ENABLED=true`):**
   - `spechatch serve` enforces Bearer API keys and RBAC by default on both loopback and non-loopback interfaces. Even when `SPECHATCH_AUTH_ENABLED=false` is explicitly set, `spechatch serve` refuses non-loopback binds (`0.0.0.0`) unless `--allow-insecure-open-mode` is explicitly passed.
2. **Keep `SPECHATCH_DATABASE_URL` strictly server/operator-only:**
   - Configure `SPECHATCH_DATABASE_URL` in your hosting platform's secret manager or container runtime environment. Only the superuser operator should temporarily hold it locally for one-time `spechatch admin init` or break-glass `spechatch admin` recovery. Regular developers and AI agents should **only** configure `SPECHATCH_URL` and their personal `SPECHATCH_API_KEY` (`shk_*`).
3. **Separate `human`, `agent`, and `ci` API keys:**
   - API keys are stored as SHA-256 hashes (plaintext shown once at creation) and enforce `actor_type`. Checkpoint approvals (`spechatch approve`) require a `human` key and reject `agent`/`ci` keys with `403 Forbidden`.
   - Revoke compromised keys immediately with `spechatch incubator key revoke <key_id>` or `spechatch admin reset-password <user> --rotate-key`.
4. **Local secret stores:**
   - `spechatch secret put` writes `~/.config/spechatch/.env` (project-prefixed `SPECHATCH_<SECRET_PREFIX>_<KEY>` isolation) and `.spechatch/.env` with `0600` permissions, and auto-generates `.spechatch/.gitignore` so `.spechatch/.env` is never committed.
5. **Built-in Layer 1 & Layer 2 security gates:**
   - Run `spechatch security audit` (Layer 1, pure Python, zero subprocesses) to detect hardcoded secrets, hidden Unicode / prompt-injection payloads in AI agent rules and skills, insecure workspace permissions, and unpinned GitHub Actions.
   - Configure `spechatch security scan` (Layer 2) to orchestrate external scanners (e.g. Bandit, Semgrep, TruffleHog, Trivy) with normalized severity thresholds and SARIF export.
   - **Defense-in-depth secret redaction:** Both Layer 1 and Layer 2 apply deterministic redaction so raw matched secrets and embedded URI passwords are never echoed into CLI stdout, JSON, SARIF, or MCP tool responses — findings instead expose safe masked previews (`prefix****suffix`, or `****` for tokens shorter than 10 characters).
   - Keep `agents.compiler.security_gate: true` enabled when using the Universal Agent Compiler so rules and skills are scanned before compilation across IDE targets.
6. **MCP Server least-privilege controls:**
   - Use `spechatch mcp --profile core` (or `SPECHATCH_MCP_PROFILE=core`) on smaller models or restricted environments to expose only the 5 essential lifecycle tools instead of the full 19-tool surface.
   - All 19 MCP tools publish explicit `ToolAnnotations` (`readOnlyHint`, `destructiveHint`, `idempotentHint`, `openWorldHint`) for client/guard policy enforcement.
   - Architectural Decision Memory (`active_decisions` via `spechatch_context`) is intentionally **read-only** over MCP; creating, superseding, or deprecating decisions is restricted to CLI + Git + human review.
   - Direct SQLite healthchecks (`spechatch_healthcheck(db_only=true)` / `ping_database()`) open SQLite in strict read-only URI mode (`mode=ro`) without modifying journal modes or creating files on disk.
7. **Webhook integrity:**
   - Configure a `--secret` on custom HTTP webhooks and verify the `X-Spechatch-Signature: sha256=<hex>` HMAC-SHA256 header using constant-time comparison (`hmac.compare_digest`).
8. **Non-root container execution:**
   - Both the repository `Dockerfile` and `spechatch incubator init` run the Incubator server as a dedicated unprivileged `USER spechatch`.
