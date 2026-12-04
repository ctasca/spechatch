# 000057 — Tasks

- [x] **T1:** Add `marketplaces: list[str]` to `AgentsConfig` in `src/spechatch/config.py` and document it in `docs/project-config-reference.md`.
- [x] **T2:** Implement `src/spechatch/agents_market.py` (`list_market_skills`, `search_market_skills`, `scan_skill_files`, `install_market_skill`, `update_market_skills`).
- [x] **T3:** Wire `spechatch agents market {list,search,install,update}` in `src/spechatch/cli.py` and update `src/spechatch/manpage.py`.
- [x] **T4:** Update `README.md`, `docs/ai-agents-and-mcp.md`, regenerate `docs/cli-reference.md`, and add `tests/test_agents_market.py`.
