---
name: spechatch-security
description: "Run SpecHatch's defense-in-depth security & sandbox workflow: security audit, security scan (SARIF), sandbox compile --dry-run, and doctor --tokens."
---
<!-- managed-by: spechatch -->

# Security Audit & IDE Sandbox Hardening Skill (spechatch)

Run SpecHatch's defense-in-depth security posture check across static SDD/prompt-injection rules, external SARIF scanners, cross-IDE sandboxes, and masked token diagnostics without exposing raw secrets.

## Workflow
1. **Layer 1 Static Audit:** Run `spechatch security audit --json` (`spechatch_security(mode="audit")`) to inspect for leaked secrets, unsafe external links, prompt-injection patterns in rules/skills, and misconfigured permissions.
2. **Layer 2 External Scanners (When Configured):** If `security.scanners` is configured in `spechatch.project.yml`, run `spechatch security scan --json` (`spechatch_security(mode="scan")`) and summarize SARIF findings by severity.
3. **IDE Sandbox Policy Preview:** Run `spechatch sandbox compile --dry-run` (or `--check`) to verify whether canonical `sandbox:` read/write/network guardrails are compiled cleanly across configured IDE targets; ask for confirmation before writing or enabling `sandbox.enabled: true`.
4. **Token & Environment Hygiene:** Run `spechatch doctor --tokens` to audit masked auth/token configuration and recommend minimal, prioritized remediations without ever printing raw secret values.
