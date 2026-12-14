# 000081 — Atomic Tasks

- [x] **T1 — Build `WizardPrompter` & `run_setup_wizard`:** Implement `src/spechatch/wizard.py` with `WizardPrompter`, `StdlibAnsiPrompter`, `DefaultsPrompter`, MCP snippet renderer, and the 7-step idempotent setup orchestrator (including opt-in Incubator URL/DB/API key secrets and `--dry-run` support).
- [x] **T2 — Wire `spechatch setup [wizard]` CLI & docs:** Register `setup` in `LOCAL_COMMANDS` and `build_parser()` in `src/spechatch/cli.py`, add manpage entry in `src/spechatch/manpage.py`, regenerate `docs/cli-reference.md`, and document `spechatch setup` in `README.md`.
- [x] **T3 — Add comprehensive tests:** Create `tests/test_setup_wizard.py` covering `AC-1`–`AC-5`, `StdlibAnsiPrompter` edge cases, compiler/brownfield import, and secret redaction.
- [x] **T4 — Verify gates & finalize:** Run `spechatch verify`, `spechatch doctor`, check off `AC-1`–`AC-5`, bump MINOR version (`0.74.0`), and confirm `make check` with the user before committing.
