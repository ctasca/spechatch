# 000087 — Technical Plan

## 1. Architecture & Modules

1. **`src/spechatch/security_audit.py`**:
   - Add `mask_secret_value(raw: str) -> str`:
     - `cleaned = raw.strip()`
     - If `len(cleaned) < 10`: return `"****"`.
     - Else: return `f"{cleaned[:4]}****{cleaned[-4:]}"`.
   - Add `_CREDENTIALED_HTTP_URL_RE` for `https?://user:pw@host` patterns and `redact_secrets_in_text(text: str) -> str`:
     - Empty string fast-path.
     - Replace every `_SECRET_PATTERNS` match with `mask_secret_value(m.group(0))`.
     - Replace `_DB_URL_RE` matches by replacing the `pw` group with `mask_secret_value(m.group("pw"))`.
     - Replace `_CREDENTIALED_HTTP_URL_RE` matches by replacing the `pw` group with `mask_secret_value(m.group("pw"))`.
   - Extend `SecurityFinding` with `redacted_preview: str | None = None`.
   - Update `_scan_secrets()`:
     - Iterate `pattern.finditer(line)` and attach `redacted_preview=mask_secret_value(m.group(0))`.
     - For `_DB_URL_RE`, attach `redacted_preview=redact_secrets_in_text(db_match.group(0))`.
   - Update `_scan_workspace()`:
     - For `plaintext_config_secret`, attach `redacted_preview=mask_secret_value(m.group(1))`.
     - For `insecure_incubator_url`, redact `url` via `redact_secrets_in_text(url)` before interpolating into `message`.

2. **`src/spechatch/security_scan.py`**:
   - Import `redact_secrets_in_text` from `spechatch.security_audit`.
   - Add `_redact_finding(finding: SecurityFinding) -> SecurityFinding` applying `redact_secrets_in_text()` to `message`, `remediation`, and `redacted_preview` (if non-None).
   - Apply `_redact_finding()` to all parsed findings in `_execute_single_scanner()` and redact `ScannerRunResult.error` when present.
   - Update `render_sarif()`:
     - Apply `redact_secrets_in_text()` defensively when building `rules` and `results` text fields.
     - Add `"redacted_preview": finding.redacted_preview` to `result["properties"]` when `finding.redacted_preview is not None`.

3. **`src/spechatch/cli.py`**:
   - In `_handle_security()` text output loops (both `audit` and `scan`), print `    Preview: {f.redacted_preview}` when `f.redacted_preview` is truthy.

4. **`SECURITY.md`**:
   - Add a bullet under **Built-in Layer 1 & Layer 2 security gates** documenting that both layers apply defense-in-depth secret redaction (`prefix****suffix` / `****`) so raw matched credentials are never echoed into CLI, JSON, SARIF, or MCP responses.

## 2. Data Contracts & Dependencies

- **Pydantic model:** `SecurityFinding.redacted_preview: str | None = None` (fully backward compatible; defaults to `None`).
- **SARIF 2.1.0:** Optional `properties.redacted_preview` string on SARIF results when present.
- **MCP tools:** `spechatch_security_audit` and `spechatch_security_scan` automatically inherit the new field and redaction via `report.model_dump(mode="json")`.
- No new external dependencies.

## 3. Test Strategy

- **`tests/test_security_audit.py`**:
  - Unit tests for `mask_secret_value()` (empty, whitespace, <10 chars, >=10 chars) and `redact_secrets_in_text()` (API keys, GitHub tokens, AWS keys, DB URIs, credentialed HTTP URLs).
  - End-to-end Layer 1 audit tests (CLI text, `--json`, `--sarif`, and MCP `SpechatchMCPService.security_audit`) verifying `redacted_preview` is populated and raw secret tokens never appear anywhere in serialized outputs.
- **`tests/test_security_scan.py`**:
  - Layer 2 tests simulating external scanners (SARIF, Bandit JSON, Ruff JSON, exit-code stderr) that emit raw secrets (`shk_...`, `sk-...`, `ghp_...`, DB URI) and verifying CLI text, `--json`, `--sarif`, and MCP `SpechatchMCPService.security_scan` redact every raw secret before output.
