# 000084 — Atomic Tasks

- [x] **T1 — Add optional blueprint scaffolding to `wizard.py`:** Extend Step 2 in `src/spechatch/wizard.py` to prompt for optional Architecture Blueprint creation, delegating to `create_blueprint(...)` with idempotent overwrite guard and `--dry-run` support.
- [x] **T2 — Update docs & manpage:** Update `src/spechatch/manpage.py` and regenerate `docs/cli-reference.md`.
- [x] **T3 — Add & update wizard tests:** Add blueprint wizard tests and update scripted confirm sequences in `tests/test_setup_wizard.py`.
- [x] **T4 — Verify gates & finalize:** Run `spechatch verify`, `spechatch_test_run(remote=true)`, check off `AC-1`–`AC-4`, bump MINOR version (`0.77.0`) via MCP `spechatch_version`, sync via MCP `spechatch_roadmap_sync`, and confirm `make check` with the user before committing.
