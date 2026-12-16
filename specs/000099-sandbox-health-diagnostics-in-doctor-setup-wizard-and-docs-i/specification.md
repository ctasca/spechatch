---
id: 000099
kind: spec
title: Sandbox Health Diagnostics in doctor, Setup Wizard, and Docs Integration
status: done
epic_id: E-0007
version: 0.91.0
depends_on:
- 000096
- 000097
- 000098
created: 2026-12-16 16:43
updated: 2026-12-16 16:58
tests:
  required: true
  links:
    - tests/test_doctor_and_cli_auto_sync.py
    - tests/test_setup_wizard.py
---

# 000099 — Sandbox Health Diagnostics in doctor, Setup Wizard, and Docs Integration

## 1. Intent & Problem

Specs `000096`, `000097`, and `000098` delivered the canonical `sandbox:` schema, multi-IDE compiler (`spechatch sandbox`), `spechatch config` + shell autocompletion, and Layer 1 security audit rules. To complete Epic `E-0007`, developers also need:
1. **Runtime & Drift Diagnostics (`spechatch doctor` & `spechatch_doctor` MCP tool):** Detect missing OS sandbox prerequisites (e.g., `bwrap` / `socat` on Linux, `sandbox-exec` on macOS) and flag drift between `spechatch.project.yml`'s `sandbox:` policy and compiled IDE sandbox files — while keeping `spechatch doctor --tokens` MCP schema counts unchanged (`11` full / `5` core) and adding zero warnings when `sandbox.enabled` is `false`.
2. **Guided Onboarding (`spechatch setup wizard`):** Offer an optional, opt-in sandbox configuration step (`default=False`) during setup that lets teams pick targets, enable `sandbox:` in `spechatch.project.yml`, and compile IDE sandbox files in one flow.
3. **Documentation (`docs/ai-agents-and-mcp.md`):** Document the zero-token OS sandbox + MCP bridge workflow across Claude Code, Cursor, Codex, JetBrains/IntelliJ, VS Code, and Antigravity (explicitly noting why Antigravity uses global `~/.gemini/antigravity-cli/settings.json` and **Settings > Projects** rather than a committed repo file).

## 2. Scope & Non-Goals

### In Scope
- Adding `_check_sandbox(config, cwd, *, platform_name=None, which_fn=shutil.which) -> DoctorCheck` in `src/spechatch/doctor.py` and wiring it into `run_doctor()` when `config` is loaded:
  - When `config.sandbox.enabled` is `False`: returns `status="ok"` (`opt-in / disabled`) so existing projects and `doctor --strict` are unaffected.
  - When `config.sandbox.enabled` is `True`:
    - Checks OS sandbox primitives (`sandbox-exec` on macOS `darwin`; `bwrap` + `socat` on Linux `linux`; advisory note on Windows `win32`).
    - Runs `compile_sandbox_policies(config, cwd, check_only=True)` to detect drift (`drift_count > 0` → `status="warn"` with `spechatch sandbox compile` hint; `SandboxError` → `status="error"`).
    - Returns `status="ok"` when OS primitives are available and `drift_count == 0`.
  - Surfaces automatically through `spechatch doctor` (CLI) and `spechatch_doctor` (MCP) with zero MCP schema changes.
- Adding an optional sandbox policy step in `run_setup_wizard()` (`src/spechatch/wizard.py`):
  - Prompts `Configure zero-token IDE sandbox policies now?` (`default=False`) when `not config.sandbox.enabled`.
  - When confirmed, prompts for targets (`claude-code`, `cursor`, `codex`, `jetbrains`, `vscode`), updates `config.sandbox`, writes `spechatch.project.yml` (unless `dry_run`), compiles sandbox configs via `compile_sandbox_policies(..., dry_run=dry_run)`, and records a `compile_sandbox` `WizardAction`.
- Documenting the zero-token OS sandbox + MCP bridge workflow (including Antigravity's global/UI sandbox model) in `docs/ai-agents-and-mcp.md`.
- Adding unit and CLI tests in `tests/test_doctor_and_cli_auto_sync.py` and `tests/test_setup_wizard.py`.

### Out of Scope
- Installing OS packages (`bubblewrap`, `socat`) automatically on Linux.
- Modifying `spechatch doctor --tokens` MCP schema counts or adding new MCP tools (`11` full / `5` core remain unchanged).
- Adding `"antigravity"` as a repo-local compiler target in `SANDBOX_ADAPTERS`.

## 3. Acceptance Criteria (EARS)

- [x] **AC-1:** **GIVEN** a project where `sandbox.enabled` is `false` (default), **WHEN** `spechatch doctor --skip-remote --strict --json` runs, **THEN** the `sandbox` check reports `status="ok"` (opt-in disabled) and `doctor --strict` still passes with `0` warnings.
- [x] **AC-2:** **GIVEN** a project with `sandbox.enabled: true` and configured targets, **WHEN** `spechatch doctor --skip-remote --json` (or `spechatch_doctor(skip_remote=True)`) runs before `spechatch sandbox compile` (or after modifying a compiled file), **THEN** the `sandbox` check reports `status="warn"` mentioning drift and hinting `spechatch sandbox compile`, and once compiled with `0` drift on a supported OS it reports `status="ok"`.
- [x] **AC-3:** **GIVEN** `_check_sandbox()` evaluated with simulated platform and binary lookup (`platform_name="linux"` missing `bwrap` or `socat`; `platform_name="darwin"` with `sandbox-exec`; `platform_name="win32"`), **WHEN** `sandbox.enabled` is `true` and files are synced, **THEN** Linux missing `bwrap`/`socat` returns `status="warn"` with install guidance, macOS with `sandbox-exec` returns `status="ok"`, and Windows returns `status="ok"` with WSL2/AppContainer note.
- [x] **AC-4:** **GIVEN** `spechatch setup wizard` running on a repository with `sandbox.enabled: false`, **WHEN** the user confirms the optional sandbox prompt and selects targets (e.g., `claude-code`, `jetbrains`), **THEN** `run_setup_wizard()` enables `sandbox:` in `spechatch.project.yml`, compiles the selected IDE sandbox files (respecting `--dry-run`), and records a `compile_sandbox` action; when declined (`default=False`), no sandbox files are created.
- [x] **AC-5:** **GIVEN** the updated `docs/ai-agents-and-mcp.md` and `spechatch doctor --tokens --skip-remote`, **WHEN** `tests/test_readme_docs.py` and `tests/test_mcp_server.py` run, **THEN** docs cover the zero-token OS sandbox + MCP bridge workflow (including Antigravity's global/UI model) and `doctor --tokens` continues reporting `11` full / `5` core MCP tools within the `000094` budget.

## 4. Edge Cases, Empty States & Error Handling

- **Malformed compiled sandbox file during `doctor`:** If `compile_sandbox_policies(..., check_only=True)` raises `SandboxError` (e.g., corrupted `.claude/settings.json`), `_check_sandbox()` catches it and returns `DoctorCheck(name="sandbox", status="error", ...)` rather than crashing `doctor`.
- **Enabled sandbox with empty `targets`:** `_check_sandbox()` returns `status="warn"` advising the user to add targets via `spechatch config add sandbox.targets ...`.
- **Wizard `--dry-run`:** Selecting sandbox targets in `run_setup_wizard(..., dry_run=True)` records the planned `compile_sandbox` action (`applied=False`) without writing `spechatch.project.yml` or any IDE sandbox file.
- **Wizard non-interactive `--yes`:** Default for the optional sandbox prompt is `False`, keeping existing `--yes` wizard flows 100% backward compatible.

## 5. Clarifications / Open Questions

- None. All doctor, wizard, and documentation hooks follow existing `doctor.py`, `wizard.py`, and `docs/ai-agents-and-mcp.md` conventions.
