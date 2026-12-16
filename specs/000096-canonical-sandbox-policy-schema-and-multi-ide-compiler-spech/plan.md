# 000096 — Technical Plan

## 1. Architecture & Modules

- **`src/spechatch/config.py`:**
  - Add `SandboxTarget = Literal["claude-code", "cursor", "codex", "jetbrains", "vscode"]` and `SandboxNetworkMode = Literal["none", "allowlist", "full"]`.
  - Add `SandboxNetworkConfig(BaseModel)` (`mode`, `allowed_domains`) and `SandboxPolicyConfig(BaseModel)` (`enabled`, `fail_if_unavailable`, `writable_paths`, `deny_read`, `deny_write`, `network`, `deny_env_vars`, `allowed_executables`, `targets`).
  - Add `sandbox: SandboxPolicyConfig = Field(default_factory=SandboxPolicyConfig)` to `ProjectConfig`.
- **`src/spechatch/sandbox.py` (new module):**
  - Define `SandboxError`, `CompiledSandboxFile`, `SandboxCompileReport`, `SandboxTargetInfo`, and `SandboxTargetAdapter` ABC.
  - Implement non-destructive helpers:
    - `_load_existing_json(path)` / `_merge_json_key(...)` (raises `SandboxError` on invalid JSON).
    - `_merge_codex_toml(existing_text, sandbox_mode, network_access, writable_roots)` using stdlib `tomllib.loads` to validate existing TOML, preserving unrelated top-level keys/tables while deterministically updating `sandbox_mode` and `[sandbox_workspace_write]`.
    - `_merge_managed_block(existing_text, start_marker, end_marker, block_body)` for `.aiignore` (`# spechatch:sandbox:start` / `# spechatch:sandbox:end`).
  - Implement 5 target adapters registered in `SANDBOX_ADAPTERS`:
    - `ClaudeCodeSandboxAdapter` → `.claude/settings.json`
    - `CursorSandboxAdapter` → `.cursor/sandbox.json`
    - `CodexSandboxAdapter` → `.codex/config.toml`
    - `JetBrainsSandboxAdapter` → `.aiignore` (+ `<home>/.junie/allowlist.json` only when `include_global=True`)
    - `VSCodeSandboxAdapter` → `.vscode/settings.json`
  - Expose `compile_sandbox_policies(config, cwd, *, targets=None, dry_run=False, check_only=False, include_global=False, home_dir=None) -> SandboxCompileReport` and `list_sandbox_targets() -> list[SandboxTargetInfo]`.
- **`src/spechatch/cli.py`:**
  - Add `sandbox` command group (`compile`, `sync`, `targets`) and handler `_cmd_sandbox()`.
  - Add `"sandbox"` to `LOCAL_COMMANDS` in CLI help grouping and regenerate `docs/cli-reference.md`.

## 2. Data Contracts & Dependencies

- **Canonical `spechatch.project.yml` block:**
  ```yaml
  sandbox:
    enabled: true
    fail_if_unavailable: true
    writable_paths:
      - "."
    deny_read:
      - "~/.config/spechatch/secrets.env"
      - ".env"
      - ".env.*"
      - "~/.ssh"
      - "~/.aws"
    deny_write: []
    network:
      mode: none # none | allowlist | full
      allowed_domains: []
    deny_env_vars: []
    allowed_executables: []
    targets:
      - claude-code
      - cursor
      - codex
      - jetbrains
      - vscode
  ```
- **Dependencies:** Zero new dependencies (uses stdlib `json`, `tomllib`, `difflib`, `re`, `pathlib`, plus existing `pydantic` and `pyyaml`).

## 3. Test Strategy

- **`tests/test_sandbox_compiler.py` (new):**
  - Default `ProjectConfig.sandbox` backward-compatibility test (`AC-1`).
  - Full compilation across all 5 targets (`claude-code`, `cursor`, `codex`, `jetbrains`, `vscode`) asserting valid JSON/TOML/`.aiignore` output and capability warnings (`AC-2`).
  - Non-destructive merge preservation for pre-existing `.claude/settings.json`, `.codex/config.toml`, `.aiignore`, and `.vscode/settings.json` (`AC-3`).
  - Idempotency, `--dry-run` no-write guarantee, and `--check` exit codes (`0` when clean, `1` when drifted) (`AC-4`).
  - JetBrains `--global` opt-in guard for `<home>/.junie/allowlist.json` (`AC-5`).
  - Error handling for unknown targets, malformed JSON/TOML, disabled sandbox, and empty targets (`AC-6`).
  - CLI tests for `spechatch sandbox compile`, `sync`, `targets`, `--json`, `--dry-run`, `--check`, and `--global`.
- **Quality Gate:** Run `spechatch_test_run`, `spechatch_verify`, and `make check` (after user confirmation).
