---
id: 000096
kind: spec
title: Canonical Sandbox Policy Schema and Multi-IDE Compiler (spechatch sandbox)
status: done
epic_id: E-0007
version: 0.88.0
created: 2026-12-16 15:12
updated: 2026-12-16 15:20
tests:
  required: true
  links:
    - tests/test_sandbox_compiler.py
---

# 000096 — Canonical Sandbox Policy Schema and Multi-IDE Compiler (spechatch sandbox)

## 1. Intent & Problem

Teams using multiple AI coding IDEs and CLIs (Claude Code, Cursor, OpenAI Codex CLI, JetBrains / IntelliJ IDEs with Junie & AI Assistant, and VS Code / GitHub Copilot) currently have to hand-maintain incompatible JSON, TOML, and ignore files for each tool — or fall back to prose agent rules that consume prompt tokens on every turn and are only softly enforced.

As Child Spec 1 of Epic `E-0007`, this specification introduces:
1. A canonical, opt-in `sandbox:` policy schema in `spechatch.project.yml` (`SandboxPolicyConfig`), defaulting to safe secret protections (`~/.config/spechatch/secrets.env`, `.env`, `.env.*`, `~/.ssh`, `~/.aws`) with zero impact on existing projects that do not opt in.
2. A deterministic, zero-dependency multi-IDE compiler (`src/spechatch/sandbox.py`) and CLI (`spechatch sandbox compile|sync|targets`) that compiles the canonical policy into IDE-native sandbox/ignore configs with non-destructive key merging, `--dry-run` diffs, `--check` drift detection, and explicit capability warnings for fields unsupported by a target IDE.

## 2. Scope & Non-Goals

### In Scope
- Extending `ProjectConfig` in `src/spechatch/config.py` with an optional `sandbox: SandboxPolicyConfig` model:
  - `enabled: bool = False`
  - `fail_if_unavailable: bool = True`
  - `writable_paths: list[str] = ["."]`
  - `deny_read: list[str] = ["~/.config/spechatch/secrets.env", ".env", ".env.*", "~/.ssh", "~/.aws"]`
  - `deny_write: list[str] = []`
  - `network: SandboxNetworkConfig` (`mode: Literal["none", "allowlist", "full"] = "none"`, `allowed_domains: list[str] = []`)
  - `deny_env_vars: list[str] = []`
  - `allowed_executables: list[str] = []`
  - `targets: list[Literal["claude-code", "cursor", "codex", "jetbrains", "vscode"]] = []`
- Implementing `src/spechatch/sandbox.py` with a pluggable `SandboxTargetAdapter` protocol and 5 built-in adapters:
  - **`claude-code`:** Non-destructive merge into `.claude/settings.json` under the `"sandbox"` key (`enabled`, `failIfUnavailable`, `filesystem`, `network`, `credentials.envVars.DENY`).
  - **`cursor`:** Deterministic generation/merge into `.cursor/sandbox.json` (`type`, `additionalReadwritePaths`, `readBoundary`) with capability warnings for unsupported network-domain / env-var fields.
  - **`codex`:** Non-destructive TOML merge into `.codex/config.toml` (`sandbox_mode`, `[sandbox_workspace_write]` `network_access`, `writable_roots`) preserving unrelated user keys/tables and emitting capability warnings for unsupported fields.
  - **`jetbrains`:** Managed block inside repo-local `.aiignore` (blocking `.env` and repo-relative `deny_read` patterns for IntelliJ IDEA, PyCharm, WebStorm, GoLand, Rider, CLion, AI Assistant & Junie), plus opt-in `~/.junie/allowlist.json` merge ONLY when `--global` (`include_global=True`) is explicitly passed.
  - **`vscode`:** Non-destructive JSON merge into `.vscode/settings.json` for terminal command allowlist rules (`chat.tools.terminal.autoApprove`) with an explicit capability warning noting OS-level isolation requires Dev Containers.
- Adding the `spechatch sandbox` CLI command group in `src/spechatch/cli.py`:
  - `spechatch sandbox compile [--target TARGET ...] [--dry-run] [--check] [--global] [--json]`
  - `spechatch sandbox sync` (alias for `compile`)
  - `spechatch sandbox targets [--json]`
- Regenerating `docs/cli-reference.md` to include the new `spechatch sandbox` subcommands.
- Adding comprehensive unit and CLI tests in `tests/test_sandbox_compiler.py`.

### Out of Scope
- `spechatch config` CLI dot-path/autocompletion tests and UX enhancements for `sandbox.*` (covered in `E-0007` Child Spec 2).
- Layer 1 security audit rules in `spechatch security audit` for unsafe sandbox configs (covered in `E-0007` Child Spec 3).
- `spechatch doctor` OS sandbox prerequisite checks, drift reporting, and `setup wizard` integration (covered in `E-0007` Child Spec 4).
- Adding new third-party runtime dependencies (stdlib `json`, `tomllib`, `difflib`, and existing `pydantic`/`pyyaml` are sufficient).

## 3. Acceptance Criteria (EARS)

- [x] **AC-1:** **GIVEN** an existing `spechatch.project.yml` with no `sandbox:` key, **WHEN** `load_project_config()` loads it, **THEN** `config.sandbox.enabled` defaults to `False`, `config.sandbox.targets` defaults to `[]`, `config.sandbox.deny_read` contains the safe secret defaults (`~/.config/spechatch/secrets.env`, `.env`, `.env.*`, `~/.ssh`, `~/.aws`), and no existing project behavior changes.
- [x] **AC-2:** **GIVEN** a `spechatch.project.yml` with `sandbox.enabled: true` targeting `claude-code`, `cursor`, `codex`, `jetbrains`, and `vscode`, **WHEN** `spechatch sandbox compile` runs, **THEN** it deterministically creates `.claude/settings.json`, `.cursor/sandbox.json`, `.codex/config.toml`, `.aiignore`, and `.vscode/settings.json` with valid JSON/TOML/ignore syntax matching the canonical policy, emits capability warnings for unsupported fields per target, and never writes to `~/.junie/allowlist.json` without `--global`.
- [x] **AC-3:** **GIVEN** pre-existing `.claude/settings.json`, `.codex/config.toml`, `.aiignore`, and `.vscode/settings.json` containing unrelated user keys, tables, or ignore lines, **WHEN** `spechatch sandbox compile` runs, **THEN** all unrelated user keys, TOML sections, and `.aiignore` entries outside the managed block are preserved intact while only the sandbox-managed fields/blocks are updated.
- [x] **AC-4:** **GIVEN** a compiled workspace, **WHEN** `spechatch sandbox compile --dry-run` or `spechatch sandbox compile --check` runs, **THEN** `--dry-run` previews unified diffs without modifying any file on disk, `--check` exits with code `0` when all compiled files are up to date, and `--check` exits with code `1` with drift details when any compiled file is missing or modified.
- [x] **AC-5:** **GIVEN** a repository targeting `jetbrains` with `allowed_executables` configured, **WHEN** `spechatch sandbox compile --global` runs (with injectable `home_dir` in tests), **THEN** it non-destructively merges `defaultBehavior` and `rules.executables` into `<home>/.junie/allowlist.json` (preserving unrelated rules and keeping `readSecretFile` empty unless user-defined), whereas omitting `--global` never creates or modifies `<home>/.junie/allowlist.json`.
- [x] **AC-6:** **GIVEN** invalid inputs — an unknown `--target` name, malformed existing JSON in `.claude/settings.json` or `.vscode/settings.json`, malformed existing TOML in `.codex/config.toml`, or `sandbox.enabled: false` with no `--target` override — **WHEN** `spechatch sandbox compile` runs, **THEN** it fails cleanly with a clear `SandboxError` / stderr message and exit code `1` (or exits `0` with an informational notice when `sandbox.enabled` is `False` and no targets are configured) without corrupting existing files.

## 4. Edge Cases, Empty States & Error Handling

- **Sandbox disabled (`sandbox.enabled: false`):** `spechatch sandbox compile` reports that sandbox compilation is disabled in `spechatch.project.yml` and writes `0` files (exit code `0` unless `--check` is combined with explicit targets).
- **No targets configured (`sandbox.targets: []`):** If `--target` is not passed on the CLI, return a clear message instructing the user to configure `sandbox.targets` or pass `--target`; write `0` files.
- **Malformed existing target file:** If `.claude/settings.json`, `.cursor/sandbox.json`, `.vscode/settings.json`, or `.codex/config.toml` contains invalid JSON/TOML, raise `SandboxError` with the file path and parse error — never overwrite or truncate the user's file.
- **Idempotency:** Running `spechatch sandbox compile` twice in a row produces `action="unchanged"` for every file on the second run (`drift_count == 0`).
- **Path normalization:** Repo-relative paths in `.aiignore` strip leading `./` and skip home-directory (`~/...`) paths (with a capability warning noting `.aiignore` only applies to workspace-relative paths).
- **Network `allowlist` with empty `allowed_domains`:** Emit a warning noting no domains are allowed (`network_access = false` for Codex; empty `allowedDomains: []` for Claude Code).

## 5. Clarifications / Open Questions

- None. Schema fields, target adapters, non-destructive merge rules, and `--global` safety guard are aligned with `E-0007` and `spechatch`'s existing `agent_compiler` patterns.
