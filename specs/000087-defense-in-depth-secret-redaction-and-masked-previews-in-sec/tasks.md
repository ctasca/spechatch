# 000087 — Atomic Tasks

- [x] **T1 — Masking helpers & Layer 1 `redacted_preview` (`src/spechatch/security_audit.py`):** Implement `mask_secret_value()`, `redact_secrets_in_text()`, add `redacted_preview: str | None = None` to `SecurityFinding`, and populate/redact in `_scan_secrets()` and `_scan_workspace()`.
- [x] **T2 — Layer 2 post-normalization redaction & SARIF (`src/spechatch/security_scan.py`):** Redact all normalized scanner findings and `ScannerRunResult.error`, and include `redacted_preview` in SARIF properties.
- [x] **T3 — CLI preview output & `SECURITY.md` (`src/spechatch/cli.py`, `SECURITY.md`):** Display `Preview: <redacted_preview>` in `spechatch security audit` and `spechatch security scan` text output when present, and document the defense-in-depth redaction guarantee in `SECURITY.md`.
- [x] **T4 — Regression tests (`tests/test_security_audit.py`, `tests/test_security_scan.py`):** Cover `mask_secret_value`, `redact_secrets_in_text`, Layer 1 & Layer 2 CLI/JSON/SARIF/MCP outputs asserting zero raw secret leakage.
- [x] **T5 — Finalize, verify & sync Incubator:** Mark `000087` `done`, bump `0.78.1` → `0.79.0`, run MCP `spechatch_roadmap_sync` & `spechatch_test_run`, run `make check` and `spechatch verify`, and merge into local `develop`.
