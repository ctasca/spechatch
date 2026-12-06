# 000060 — Tasks

- [x] **T1:** Add `AgentCompilerConfig` to `AgentsConfig` in `src/spechatch/config.py` and document `agents.compiler.*` in `docs/project-config-reference.md`.
- [x] **T2:** Implement `src/spechatch/agent_compiler.py` (Canonical IR models, unified source loader, Layer 1 security gate, and `TargetAdapter` registry for `antigravity`, `cursor`, `claude`, `codex`, `copilot`).
- [x] **T3:** Wire opt-in `compile_and_sync_agents()` into `spechatch agents sync` in `src/spechatch/cli.py` (keeping `enabled: false` legacy path untouched).
- [x] **T4:** Add comprehensive unit & CLI tests in `tests/test_agent_compiler.py` covering AC-1 through AC-4.
