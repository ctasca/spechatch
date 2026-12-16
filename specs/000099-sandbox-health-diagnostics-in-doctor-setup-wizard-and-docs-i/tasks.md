# 000099 — Atomic Tasks

- [x] **T1 — Add `_check_sandbox()` to `src/spechatch/doctor.py`:** Check OS sandbox prerequisites (`sandbox-exec`, `bwrap`/`socat`, Windows advisory) and compiled sandbox drift (`compile_sandbox_policies(..., check_only=True)`), wired into `run_doctor()`.
- [x] **T2 — Add optional sandbox setup step to `src/spechatch/wizard.py`:** Prompt to opt into `sandbox:` policy compilation (`default=False`), persist `spechatch.project.yml`, compile selected targets (honoring `--dry-run`), and record `compile_sandbox` `WizardAction`.
- [x] **T3 — Document zero-token OS sandbox + MCP bridge workflow in `docs/ai-agents-and-mcp.md`:** Cover `spechatch config`, `spechatch sandbox compile`, `spechatch security audit`, `spechatch doctor`, and Antigravity's global/UI sandbox model.
- [x] **T4 — Add doctor and setup wizard tests (`tests/test_doctor_and_cli_auto_sync.py`, `tests/test_setup_wizard.py`) and verify quality gates:** Cover `AC-1` through `AC-5` and run `make lint`, `make typecheck`, `make test`, `spechatch_verify`, and `make check` (after user confirmation).
