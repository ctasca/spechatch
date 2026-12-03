# 000054 — Tasks

- [x] **T1:** Add `SecurityScannerConfig` and `SecurityConfig` to `src/spechatch/config.py` and extend `Category` in `src/spechatch/security_audit.py`.
- [x] **T2:** Implement `src/spechatch/security_scan.py` (all 6 format parsers, `run_security_scan`, `render_sarif`).
- [x] **T3:** Wire `spechatch security scan` and `--sarif`/`-o` in `cli.py`, update `manpage.py`, and add `spechatch_security_scan` in `mcp_server.py`.
- [x] **T4:** Update `README.md`, `docs/ai-agents-and-mcp.md`, regenerate `docs/cli-reference.md`, and add `tests/test_security_scan.py` + update `tests/test_security_audit.py` and `tests/test_mcp_server.py`.
