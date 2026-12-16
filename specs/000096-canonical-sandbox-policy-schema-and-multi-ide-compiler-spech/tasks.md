# 000096 — Atomic Tasks

- [x] **T1 — Add `SandboxPolicyConfig` schema to `src/spechatch/config.py`:** Define `SandboxTarget`, `SandboxNetworkMode`, `SandboxNetworkConfig`, and `SandboxPolicyConfig` with safe defaults and wire `sandbox:` into `ProjectConfig`.
- [x] **T2 — Implement multi-IDE sandbox compiler (`src/spechatch/sandbox.py`):** Implement `SandboxTargetAdapter`, non-destructive JSON/TOML/managed-block mergers, all 5 adapters (`claude-code`, `cursor`, `codex`, `jetbrains`, `vscode`), `compile_sandbox_policies()`, and `list_sandbox_targets()`.
- [x] **T3 — Add `spechatch sandbox` CLI commands (`src/spechatch/cli.py`):** Add `compile`, `sync`, and `targets` subcommands with `--target`, `--dry-run`, `--check`, `--global`, and `--json`, register in `LOCAL_COMMANDS`, and regenerate `docs/cli-reference.md`.
- [x] **T4 — Write comprehensive unit and CLI tests (`tests/test_sandbox_compiler.py`):** Cover `AC-1` through `AC-6`, non-destructive merges, `--global` safety guard, `--check` drift detection, and malformed-file error handling.
- [x] **T5 — Verify quality gates and sync roadmap:** Run `make lint`, `make typecheck`, `make test`, `spechatch_verify`, and `make check` (after user confirmation).
