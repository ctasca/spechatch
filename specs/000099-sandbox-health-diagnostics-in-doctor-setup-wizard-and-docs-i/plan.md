# 000099 — Technical Plan

## 1. Architecture & Modules

- **`src/spechatch/doctor.py`:**
  - Add `_check_sandbox(config: ProjectConfig, cwd: Path, *, platform_name: str | None = None, which_fn: Callable[[str], str | None] = shutil.which) -> DoctorCheck`:
    - Checks `config.sandbox.enabled` (opt-in `ok` when `False`).
    - Warns if `config.sandbox.targets` is empty.
    - Checks OS runtime primitives (`darwin` → `sandbox-exec`; `linux` → `bwrap` + `socat`; `win32` → WSL2/AppContainer advisory).
    - Runs `compile_sandbox_policies(config, cwd, check_only=True)` to detect drift (`drift_count > 0` → `warn`) or parse errors (`SandboxError` → `error`).
  - Call `_check_sandbox(config, resolved_cwd)` inside `run_doctor()` when `config is not None`.
- **`src/spechatch/wizard.py`:**
  - Add `_SANDBOX_TARGET_OPTIONS = ("claude-code", "cursor", "codex", "jetbrains", "vscode")`.
  - Right after the brownfield hatch block (before Step 7), when `not config.sandbox.enabled`:
    - Prompt `prompter.confirm("Configure zero-token IDE sandbox policies now?", default=False)`.
    - If confirmed: select targets via `prompter.multiselect(...)`, set `config.sandbox.enabled = True`, `config.sandbox.targets = chosen`, save `spechatch.project.yml` (if not `dry_run`), run `compile_sandbox_policies(config, resolved_cwd, dry_run=dry_run)`, and append `WizardAction(step=6, action="compile_sandbox", ...)`.
- **`docs/ai-agents-and-mcp.md`:**
  - Add a concise section explaining **Zero-Token OS Sandboxes & the MCP Bridge** (`spechatch config set sandbox.enabled true`, `spechatch sandbox compile`, `spechatch security audit`, `spechatch doctor`, and Antigravity's global `~/.gemini/antigravity-cli/settings.json` / **Settings > Projects** model).

## 2. Data Contracts & Dependencies

- **Doctor check name:** `"sandbox"` (`DoctorCheck(name="sandbox", status="ok"|"warn"|"error", summary=..., hint=...)`).
- **Wizard action name:** `"compile_sandbox"` (`WizardAction(step=6, action="compile_sandbox", detail=..., applied=not dry_run)`).
- **Dependencies:** Zero new dependencies (stdlib `shutil`, `sys`).

## 3. Test Strategy

- **`tests/test_doctor_and_cli_auto_sync.py`:**
  - Test `AC-1` (disabled sandbox passes `doctor --strict`), `AC-2` (drifted vs. compiled sandbox via CLI & MCP `doctor`), `AC-3` (`_check_sandbox` across simulated Linux missing `bwrap`/`socat`, macOS `sandbox-exec`, Windows, malformed JSON error, and empty targets).
- **`tests/test_setup_wizard.py`:**
  - Test `AC-4` (wizard confirming sandbox prompt enables `sandbox:` and compiles targets; `--dry-run` writes nothing; declining leaves `sandbox.enabled: false`).
- **Quality Gate:** Run `make lint`, `make typecheck`, `make test`, `spechatch_verify`, and `make check` (after user confirmation).
