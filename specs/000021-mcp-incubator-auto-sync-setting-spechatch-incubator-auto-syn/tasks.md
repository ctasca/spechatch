# 000021 — Atomic Tasks

- [x] **T1 — Add `incubator_auto_sync` (`SPECHATCH_INCUBATOR_AUTO_SYNC`) to `SpechatchSettings` & `manpage.py`:** Update `src/spechatch/settings.py` and `_ENV_DESCRIPTIONS` in `src/spechatch/manpage.py`.
- [x] **T2 — Wire auto-sync with graceful fallback into `SpechatchMCPToolset`:** Update `context`, `new_spec`, `step`, and `roadmap_sync` (and `@mcp.tool()` wrappers) in `src/spechatch/mcp_server.py`.
- [x] **T3 — Tests & docs:** Add `tests/test_mcp_auto_sync.py`, update `.env.example` and `README.md`, and verify with `spechatch verify`.
