# 000008 — Atomic Tasks

- [x] **T1 — Simplified `HooksConfig` (`kinds:` filter) & Blueprint Sync:** Update `src/spechatch/config.py`, `spechatch.project.yml`, and `spechatch-incubator-blueprint.md`.
- [x] **T2 — Executable Hook Runner & Git Hook Installer (`src/spechatch/hooks.py`):** Implement `HookPayload`, `run_hooks()`, `install_git_hooks()`, and `uninstall_git_hooks()`.
- [x] **T3 — CLI Integration (`src/spechatch/cli.py`):** Wire `before-spec`/`after-spec` + `--no-hooks` into `spechatch new`, add `spechatch step <spec_id> [--remote]`, and add `spechatch install-hooks [--force] [--uninstall]`.
- [x] **T4 — Tests & Verification:** Add `tests/test_hooks_and_step.py`, verify `make check`, `spechatch test`, and `spechatch roadmap sync`.
