# Security Policy

## Supported Versions

Security fixes are released on the latest minor version of `spechatch`:

| Version | Supported |
| :--- | :--- |
| Latest `0.x` release (`>= 0.47.x`) | ✅ Yes |
| Older `0.x` releases | ❌ No |

---

## Reporting a Vulnerability

**Please do not report security vulnerabilities through public GitHub issues, pull requests, or discussions.**

Instead, report vulnerabilities privately using **GitHub Private Vulnerability Reporting**:

- Open a private advisory at: https://github.com/ctasca/spechatch/security/advisories/new

Please include as much detail as possible to help reproduce and triage the issue:
- Affected `spechatch` version (`spechatch --version`) and Python version
- Component affected (CLI, MCP server, Incubator API, secrets store, webhooks, or Docker image)
- Step-by-step reproduction instructions or minimal proof of concept
- Potential impact and any suggested remediation

### Response Timeline

- **Acknowledgement:** within **72 hours**
- **Triage & status update:** within **7 days**
- **Coordinated disclosure:** we will work with you to validate, patch, publish a release to PyPI, and credit you (if desired) in the GitHub Security Advisory.

---

## Security Baseline for Operators & Teams

When running `spechatch` in team or production environments, follow these built-in guardrails:

1. **Always enable authentication on non-loopback Incubator deployments:**
   - Set `SPECHATCH_AUTH_ENABLED=true`. `spechatch serve` refuses non-loopback binds (`0.0.0.0`) without `SPECHATCH_AUTH_ENABLED=true` unless `--allow-insecure-open-mode` is explicitly passed.
2. **Keep `SPECHATCH_DATABASE_URL` strictly server/operator-only:**
   - Configure `SPECHATCH_DATABASE_URL` in your hosting platform's secret manager or container runtime environment. Only the superuser operator should temporarily hold it locally for one-time `spechatch admin init` or break-glass `spechatch admin` recovery. Regular developers and AI agents should **only** configure `SPECHATCH_URL` and their personal `SPECHATCH_API_KEY` (`shk_*`).
3. **Separate `human`, `agent`, and `ci` API keys:**
   - API keys are stored as SHA-256 hashes (plaintext shown once at creation) and enforce `actor_type`. Checkpoint approvals (`spechatch approve`) require a `human` key and reject `agent`/`ci` keys with `403 Forbidden`.
   - Revoke compromised keys immediately with `spechatch incubator key revoke <key_id>` or `spechatch admin reset-password <user> --rotate-key`.
4. **Local secret stores:**
   - `spechatch secret` writes `~/.config/spechatch/.env` and `.spechatch/.env` with `0600` permissions (and auto-generates `.spechatch/.gitignore` so `.spechatch/.env` is never committed).
5. **Webhook integrity:**
   - Configure a `--secret` on custom HTTP webhooks and verify the `X-Spechatch-Signature: sha256=<hex>` HMAC-SHA256 header using constant-time comparison (`hmac.compare_digest`).
6. **Non-root container execution:**
   - Both the repository `Dockerfile` and `spechatch incubator init` run the Incubator server as a dedicated unprivileged `USER spechatch`.
