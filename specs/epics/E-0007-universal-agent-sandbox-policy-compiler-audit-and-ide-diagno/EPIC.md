---
id: E-0007
kind: epic
title: Universal Agent Sandbox Policy Compiler, Audit, and IDE Diagnostics
status: done
version: 0.91.0
created: 2026-12-16 14:46
updated: 2026-12-16 16:58
tests:
  required: true
  links:
    - tests/test_sandbox_compiler.py
    - tests/test_config_cli.py
    - tests/test_completion.py
    - tests/test_security_audit.py
    - tests/test_doctor_and_cli_auto_sync.py
    - tests/test_setup_wizard.py
---

# E-0007 — Universal Agent Sandbox Policy Compiler, Audit, and IDE Diagnostics

## 1. Goal

Upgrade AI coding guardrails from **soft, token-consuming prompt rules** to **zero-token, OS- and IDE-enforced sandbox policies** managed declaratively from `spechatch.project.yml`.

Today, teams using heterogeneous AI IDEs and CLIs (Claude Code, Cursor, OpenAI Codex CLI, JetBrains / IntelliJ IDEs with Junie & AI Assistant, VS Code / GitHub Copilot, Antigravity) must hand-craft incompatible JSON/TOML sandbox and ignore files per tool — or rely purely on prose rules that consume prompt tokens on every turn and can be ignored by models.

This epic introduces a canonical `sandbox:` policy schema in `spechatch.project.yml`, a pluggable multi-IDE sandbox compiler (`spechatch sandbox compile` / `sync`), Layer 1 security audit checks for dangerous sandbox configs (`spechatch security audit`), and OS/drift diagnostics in `spechatch doctor` — enabling teams to enforce least-privilege filesystem, secret, and network boundaries across IDEs with **0 runtime token overhead**.

## 2. Scope & Non-Goals

### In Scope
1. **Child Spec 1 — Canonical Sandbox Policy Schema & Multi-IDE Compiler (`spechatch sandbox compile` / `sync`)**:
   - Opt-in declarative `sandbox:` configuration block in `spechatch.project.yml` (`enabled`, `fail_if_unavailable`, `writable_paths`, `deny_read`, `deny_write`, `network.mode`, `network.allowed_domains`, `deny_env_vars`, `allowed_executables`, `targets`).
   - Pluggable `SandboxTargetAdapter` registry with deterministic compilation, `--dry-run`, `--check` (drift detection), non-destructive JSON/TOML key merging, and explicit capability warnings for fields unsupported by a target IDE:
     - **Claude Code:** `.claude/settings.json` (`sandbox` object: `enabled`, `failIfUnavailable`, `filesystem.{allowRead,denyRead,allowWrite,denyWrite}`, `network.allowedDomains`, `credentials.envVars.DENY`).
     - **Cursor:** `.cursor/sandbox.json` (`type`, `additionalReadwritePaths`, `readBoundary`).
     - **OpenAI Codex CLI:** `.codex/config.toml` (`sandbox_mode`, `[sandbox_workspace_write]` `network_access`, `writable_roots`).
     - **JetBrains / IntelliJ IDEs (IntelliJ IDEA, PyCharm, WebStorm, GoLand, Rider, CLion):** repo-local `.aiignore` (blocks AI Assistant & Junie from reading sensitive files/secrets) plus opt-in Junie action allowlist export (`~/.junie/allowlist.json` only with explicit `--global` flag, or `.junie/allowlist.json` preview).
     - **VS Code / GitHub Copilot:** non-destructive merge of terminal command allow/deny rules into `.vscode/settings.json` (with capability note that OS-level isolation requires Dev Containers).
   - Safe default secret protections (`~/.config/spechatch/secrets.env`, `.env`, `.env.*`, `~/.ssh`, `~/.aws`) while preserving MCP-based Incubator access.
2. **Child Spec 2 — `spechatch config` CLI Support & Autocompletion for `sandbox.*`**:
   - Full `spechatch config` CLI integration (`get`, `set`, `add`, `remove`, `unset`, `validate`) for all `sandbox.*` dot-paths (e.g., `spechatch config set sandbox.enabled true`, `spechatch config add sandbox.targets jetbrains`, `spechatch config add sandbox.network.allowed_domains pypi.org`, `spechatch config remove sandbox.targets vscode`) so sandboxes can be configured purely via CLI without hand-editing YAML.
   - Typed Pydantic validation and unknown-key detection in `src/spechatch/config_ops.py` for nested `sandbox.*` fields and enum values (`targets`, `network.mode`).
   - Shell autocompletion support (`zsh`, `bash`, `fish`, `powershell`) for `sandbox.*` config keys and valid target names, plus dedicated unit/CLI tests.
3. **Child Spec 3 — Layer 1 Security Audit for IDE Sandbox Configs (`spechatch security audit`)**:
   - Inspect committed `.claude/settings.json`, `.cursor/sandbox.json`, `.codex/config.toml`, `.aiignore`, and `.junie/allowlist.json` under `spechatch security audit`.
   - Flag unsafe/permissive settings with actionable severities: `insecure_none` (Cursor), `danger-full-access` (Codex), `sandbox.enabled: false` or `failIfUnavailable: false` (Claude Code), overly broad `readSecretFile` or wildcard `executables` rules (Junie), and missing deny protections for `secrets.env` / `.env` / `~/.ssh` / `~/.aws`.
4. **Child Spec 4 — Sandbox Health Diagnostics (`spechatch doctor`), Setup Wizard & Docs Integration**:
   - Extend `spechatch doctor` to verify OS sandbox prerequisites (`sandbox-exec` on macOS, `bubblewrap`/`bwrap` + `socat` on Linux, WSL2/AppContainer advisory on Windows) and report drift between `spechatch.project.yml` `sandbox:` and compiled IDE files.
   - Add an optional sandbox policy step to `spechatch setup wizard` and document the zero-token OS guardrail + MCP bridge workflow in `README.md`, `docs/ai-agents-and-mcp.md`, and `docs/project-config-reference.md`.

### Out of Scope
- Building a custom OS-level sandbox wrapper/hypervisor binary (SpecHatch compiles native configs for each IDE/CLI's own OS sandbox runtime).
- Silently modifying user-global home directory files (`~/.claude/settings.json`, `~/.cursor/sandbox.json`, `~/.codex/config.toml`, `~/.junie/allowlist.json`, `~/.gemini/antigravity-cli/settings.json`) without an explicit `--global` flag and human confirmation.
- Bypassing IDE trust prompts or enterprise-managed sandbox policies.
- Adding new MCP tools that would increase the 11-tool MCP schema token budget (sandbox audit and doctor checks surface automatically through existing `spechatch_security` and `spechatch_doctor` tools).

## 3. Shared Architecture & Contracts

- **Core module:** `src/spechatch/sandbox.py` — typed Pydantic models (`SandboxPolicyConfig`, `SandboxNetworkConfig`, `CompiledSandboxFile`, `SandboxCompileReport`), `SandboxTargetAdapter` protocol, and target adapter registry (`claude-code`, `cursor`, `codex`, `jetbrains`, `vscode`).
- **Config contract (`spechatch.project.yml` & `spechatch config`):** Optional top-level `sandbox:` key validated by `ProjectConfig` (defaults to disabled/omitted for 100% backward compatibility) and fully manageable through `src/spechatch/config_ops.py` (`spechatch config get|set|add|remove|unset|validate`) with typed validation and unknown-key detection.
- **Non-destructive merge guarantee:** Compiling into shared IDE config files (`.claude/settings.json`, `.codex/config.toml`, `.vscode/settings.json`) preserves all unrelated user/team keys and formatting; `--dry-run` shows unified diffs without writing.
- **Zero-token invariant:** Compiled sandbox files are consumed exclusively by host IDE/CLI runtimes and never injected into LLM prompt context, keeping `spechatch doctor --tokens` overhead at `0` additional tokens.
- **MCP surface stability:** Reuses existing `spechatch_security(mode="audit")` and `spechatch_doctor` MCP tools (preserving the `000094` 11-tool / `<= 14,500`-char schema budget).

## 4. Integration Acceptance Criteria

- [x] **AC-1:** **GIVEN** a repository with a `sandbox:` policy declared in `spechatch.project.yml` targeting `claude-code`, `cursor`, `codex`, `jetbrains`, and `vscode`, **WHEN** `spechatch sandbox compile --dry-run` and `spechatch sandbox compile` are executed, **THEN** SpecHatch deterministically generates/merges `.claude/settings.json`, `.cursor/sandbox.json`, `.codex/config.toml`, `.aiignore`, and `.vscode/settings.json` without clobbering unrelated keys, emits capability warnings for unsupported fields, and passes `spechatch sandbox compile --check` with exit code `0`.
- [x] **AC-2:** **GIVEN** an initialized project, **WHEN** a user configures sandbox policy via `spechatch config` (`set sandbox.enabled true`, `add sandbox.targets jetbrains`, `add sandbox.network.allowed_domains pypi.org`, `remove sandbox.targets vscode`, `get sandbox`, and `validate`), **THEN** each command validates against the typed `SandboxPolicyConfig` schema, persists canonical YAML updates cleanly, rejects invalid values or unknown `sandbox.*` keys with a non-zero exit code, and `spechatch config validate` passes with exit code `0`.
- [x] **AC-3:** **GIVEN** a JetBrains / IntelliJ project using `jetbrains` target, **WHEN** `spechatch sandbox compile` runs locally (without `--global`), **THEN** it generates/updates repo-local `.aiignore` blocking `.env` and secret paths for IntelliJ IDEA / PyCharm / WebStorm / Junie and never writes to `~/.junie/allowlist.json` unless `--global` is explicitly passed.
- [x] **AC-4:** **GIVEN** a repository containing unsafe committed sandbox configs (e.g., Cursor `insecure_none`, Codex `danger-full-access`, Claude Code `sandbox.enabled: false`, or missing `.env` / `secrets.env` protection), **WHEN** `spechatch security audit` (CLI or `spechatch_security` MCP tool) runs, **THEN** it reports structured security findings with severities and remediation guidance without reading or printing secret values.
- [x] **AC-5:** **GIVEN** a workspace with `sandbox:` configured in `spechatch.project.yml`, **WHEN** `spechatch doctor` (CLI or `spechatch_doctor` MCP tool) runs, **THEN** it reports OS sandbox runtime readiness and flags any drift between `spechatch.project.yml` and compiled IDE sandbox files while keeping `spechatch doctor --tokens` MCP schema counts unchanged (`11` full / `5` core).
- [x] **AC-6:** **GIVEN** all child specs of `E-0007` are complete, **WHEN** `make check` and `spechatch verify` execute, **THEN** all linters, type checks, tests, and strict spec verifications pass with zero errors.
