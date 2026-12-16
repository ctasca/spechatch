---
id: 000097
kind: spec
title: spechatch config CLI Support and Shell Autocompletion for sandbox Policies
status: done
epic_id: E-0007
version: 0.89.0
depends_on:
- 000096
created: 2026-12-16 15:57
updated: 2026-12-16 16:12
tests:
  required: true
  links:
    - tests/test_config_cli.py
    - tests/test_completion.py
---

# 000097 — spechatch config CLI Support and Shell Autocompletion for sandbox Policies

## 1. Intent & Problem

Spec `000096` added the canonical `sandbox:` policy schema to `spechatch.project.yml` and the `spechatch sandbox compile|sync|targets` compiler. To let developers configure IDE sandboxes **purely from the CLI** without hand-editing YAML — and to discover valid `sandbox.*` keys and target names via tab-completion — `spechatch config` and `spechatch completion` need first-class `sandbox.*` support.

Specifically:
1. Users should be able to inspect, mutate, append/remove list entries, reset to defaults, and validate every `sandbox.*` and `sandbox.network.*` field through `spechatch config show|get|set|add|remove|unset|validate`, with strict Pydantic validation rejecting invalid targets, invalid network modes, or unknown `sandbox.*` keys.
2. Users running `zsh`, `bash`, `fish`, or `powershell` completions (`spechatch completion <shell>`) should get tab-completion for all canonical `spechatch config` dot-path keys (including `sandbox.*` and `sandbox.network.*`) as well as valid `--target` values (`claude-code`, `cursor`, `codex`, `jetbrains`, `vscode`) on `spechatch sandbox compile|sync`.

## 2. Scope & Non-Goals

### In Scope
- Adding `list_config_schema_keys(model_cls=ProjectConfig) -> list[str]` in `src/spechatch/config_ops.py` that recursively introspects `ProjectConfig` (including `SandboxPolicyConfig` and `SandboxNetworkConfig`) to enumerate all canonical dot-path keys in deterministic sorted order.
- Verifying and hardening `spechatch config` operations (`show --section sandbox`, `get`, `set`, `add`, `remove`, `unset`, `validate`) for all `sandbox.*` dot-paths, including:
  - Booleans (`sandbox.enabled`, `sandbox.fail_if_unavailable`)
  - Enum scalars (`sandbox.network.mode`: `none` | `allowlist` | `full`)
  - Enum lists (`sandbox.targets`: `claude-code`, `cursor`, `codex`, `jetbrains`, `vscode`) via both comma-separated `set` and idempotent `add` / `remove`
  - String lists (`sandbox.writable_paths`, `sandbox.deny_read`, `sandbox.deny_write`, `sandbox.network.allowed_domains`, `sandbox.deny_env_vars`, `sandbox.allowed_executables`)
  - Unknown `sandbox.*` key rejection in `validate_config_file()` and `resolve_schema_path()`
  - Resetting fields via `unset` back to their `SandboxPolicyConfig` schema defaults
- Extending `src/spechatch/completion.py` across all 4 supported shells (`zsh`, `bash`, `fish`, `powershell`):
  - Positional `config_key` completion for `spechatch config get|set|add|remove|unset` populated from `list_config_schema_keys()` (covering `sandbox.*` and all other `spechatch.project.yml` keys).
  - Option `--target` value completion on `spechatch sandbox compile|sync` populated from `SANDBOX_ADAPTERS` (`claude-code`, `cursor`, `codex`, `jetbrains`, `vscode`) without altering CLI exit codes for invalid targets.
- Adding unit and CLI tests in `tests/test_config_cli.py` and `tests/test_completion.py` covering `sandbox.*` config operations, validation errors, and all 4 shell completion scripts.

### Out of Scope
- Adding new `sandbox:` schema fields beyond those defined in `000096`.
- Layer 1 security audit checks for IDE sandbox configs (`E-0007` Child Spec 3).
- `spechatch doctor` OS sandbox diagnostics and `setup wizard` integration (`E-0007` Child Spec 4).
- Interactive TUI wizard for `spechatch config`.

## 3. Acceptance Criteria (EARS)

- [x] **AC-1:** **GIVEN** an initialized project with `spechatch.project.yml`, **WHEN** a user runs `spechatch config set sandbox.enabled true`, `spechatch config set sandbox.network.mode allowlist`, `spechatch config add sandbox.targets jetbrains claude-code`, `spechatch config add sandbox.network.allowed_domains pypi.org`, `spechatch config remove sandbox.targets claude-code`, and `spechatch config show --section sandbox --json`, **THEN** each command exits with code `0`, persists canonical YAML, and `get` / `show` return the exact updated `sandbox` values.
- [x] **AC-2:** **GIVEN** an initialized project with customized `sandbox.network.mode` and `sandbox.deny_read`, **WHEN** a user runs `spechatch config unset sandbox.network.mode` or `spechatch config unset sandbox.enabled`, **THEN** the field resets cleanly to its `SandboxPolicyConfig` schema default (`none` / `false`) and `spechatch config validate` exits with code `0`.
- [x] **AC-3:** **GIVEN** invalid `sandbox.*` mutations or hand-edited unknown keys — such as `spechatch config add sandbox.targets bogus`, `spechatch config set sandbox.network.mode invalid`, `spechatch config set sandbox.unknown_key true`, or an unknown `sandbox.extra_field` in `spechatch.project.yml` — **WHEN** `spechatch config set|add|validate` executes, **THEN** each command exits with code `1`, prints a clear validation or unknown-key error to `stderr`, and leaves `spechatch.project.yml` unmodified on failed mutations.
- [x] **AC-4:** **GIVEN** `list_config_schema_keys()` in `src/spechatch/config_ops.py`, **WHEN** called against `ProjectConfig`, **THEN** it returns a sorted, deduplicated list containing all canonical `sandbox.*` and `sandbox.network.*` dot-paths (`sandbox.enabled`, `sandbox.fail_if_unavailable`, `sandbox.writable_paths`, `sandbox.deny_read`, `sandbox.deny_write`, `sandbox.network.mode`, `sandbox.network.allowed_domains`, `sandbox.deny_env_vars`, `sandbox.allowed_executables`, `sandbox.targets`).
- [x] **AC-5:** **GIVEN** `render_completion_script(build_parser(), shell)` for each supported shell (`zsh`, `bash`, `fish`, `powershell`), **WHEN** the completion script is generated, **THEN** all 4 shell scripts include `sandbox.enabled` / `sandbox.targets` / `sandbox.network.mode` completions for `spechatch config` subcommands and include all 5 sandbox targets (`claude-code`, `cursor`, `codex`, `jetbrains`, `vscode`) for `spechatch sandbox compile|sync --target`.

## 4. Edge Cases, Empty States & Error Handling

- **Idempotent `add` / `remove`:** Adding an already-present target (`spechatch config add sandbox.targets jetbrains` twice) results in `changed=False` without duplicates; removing a non-existent target exits `0` with `changed=False`.
- **`--dry-run` on `config set|add|remove|unset`:** Previews the mutation without writing `spechatch.project.yml`.
- **Non-list key with `config add`:** Running `spechatch config add sandbox.enabled true` fails cleanly with exit code `1` ("is not a list; use 'spechatch config set'").
- **CLI exit code preservation:** Providing `--target` completion choices in `completion.py` must not convert `spechatch sandbox compile --target bogus` from exit code `1` (`SandboxError`) to argparse exit code `2`.
- **Cross-shell escaping:** All dot-path config keys and target names in generated `zsh`, `bash`, `fish`, and `powershell` scripts must remain syntactically valid (verified by existing completion tests and shell syntax checks where available).

## 5. Clarifications / Open Questions

- None. All `spechatch config` semantics follow Spec `000065` and all shell completion patterns follow Spec `000027` / `000076`.
