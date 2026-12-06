# 000061 — Tasks

- [x] **T1:** Add `SPECHATCH_AGENT_TARGETS` to `src/spechatch/settings.py`, `.env.example`, and `README.md`.
- [x] **T2:** Add `WindsurfAdapter`, `ClineAdapter`, `RooAdapter`, `ContinueAdapter`, `resolve_compiler_targets()`, `.gitignore` sync (`gitignore_targets: true`), and `check_agent_compiler_drift()` in `src/spechatch/agent_compiler.py`.
- [x] **T3:** Wire `spechatch agents check` into `src/spechatch/cli.py`, hook drift check into `src/spechatch/verify.py`, and regenerate `docs/cli-reference.md`.
- [x] **T4:** Add tests in `tests/test_agent_compiler.py` covering AC-1 through AC-4.
