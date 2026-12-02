# 000019 — Atomic Tasks

- [x] **T1 — Add `author` (`SPECHATCH_AUTHOR`) to `SpechatchSettings`:** Update `src/spechatch/settings.py` and `_ENV_DESCRIPTIONS` in `src/spechatch/manpage.py`.
- [x] **T2 — Wire default author into CLI & MCP:** Resolve `--author` / `author` > `SPECHATCH_AUTHOR` > unset in `src/spechatch/cli.py` (`_cmd_new`) and `src/spechatch/mcp_server.py` (`new_spec`).
- [x] **T3 — Tests & docs:** Add `tests/test_default_author.py`, update `.env.example` and `README.md`, and verify with `spechatch verify`.
