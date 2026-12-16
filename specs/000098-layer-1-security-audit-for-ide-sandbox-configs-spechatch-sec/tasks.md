# 000098 — Atomic Tasks

- [x] **T1 — Implement `_scan_sandbox_configs()` in `src/spechatch/security_audit.py`:** Audit `.claude/settings.json`, `.cursor/sandbox.json`, `.codex/config.toml`, `.aiignore`, and `.junie/allowlist.json` under `category="workspace"` and integrate into `_scan_workspace()`.
- [x] **T2 — Add comprehensive sandbox security audit tests in `tests/test_security_audit.py`:** Cover `AC-1` through `AC-6` (unsafe configs, clean compiled workspace, MCP `security_audit`, and malformed JSON/TOML).
- [x] **T3 — Verify quality gates and sync roadmap:** Run `make lint`, `make typecheck`, `make test`, `spechatch_verify`, and `make check` (after user confirmation).
