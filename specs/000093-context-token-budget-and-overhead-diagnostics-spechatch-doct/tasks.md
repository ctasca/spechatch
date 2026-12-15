# Tasks — 000093: Context Token Budget & Overhead Diagnostics (`spechatch doctor --tokens`)

- [x] **T-1:** Implement `TokenBreakdownItem`, `TokenBudgetReport`, `compute_token_budget()`, `_check_tokens()`, and `render_token_budget_table()` in `src/spechatch/doctor.py` and wire `include_tokens` / `token_budget` into `run_doctor()`.
- [x] **T-2:** Add `--tokens` and `--token-budget` flags to `spechatch doctor` in `src/spechatch/cli.py` and render the breakdown table in human-readable output.
- [x] **T-3:** Update `src/spechatch/manpage.py`, regenerate `docs/cli-reference.md`, and document `--tokens` in `README.md`.
- [x] **T-4:** Add tests for AC-1 through AC-5 in `tests/test_doctor_and_cli_auto_sync.py` and run `make test`.
- [x] **T-5:** Run `make check`, `spechatch verify`, bump `0.84.0` → `0.85.0`, sync roadmap & Incubator, and merge into local `develop`.
