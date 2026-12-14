---
id: 000087
kind: spec
title: Defense-in-depth secret redaction and masked previews in security audit and
  scan outputs
status: done
version: 0.79.0
created: 2026-12-14 14:28
updated: 2026-12-14 14:32
tests:
  required: true
  paths:
    - tests/test_security_audit.py
    - tests/test_security_scan.py
promoted_from: NTH-0002
---

# 000087 — Defense-in-depth secret redaction and masked previews in security audit and scan outputs

## 1. Intent & Problem

When `spechatch security audit` (Layer 1) or `spechatch security scan` (Layer 2) runs — especially via MCP tools (`spechatch_security_audit`, `spechatch_security_scan`) or CI pipelines — any raw matched secret echoed into stdout, JSON, SARIF, or MCP tool payloads risks leaking live credentials into an AI agent's context window or build logs.

At the same time, when a single file or line contains multiple tokens or credentials, developers benefit from a safe **masked preview** (`prefix****suffix`, e.g. `shk_****9f2c`) so they can immediately identify which credential triggered a finding without ever exposing the raw value.

This spec adds deterministic secret masking helpers (`mask_secret_value`, `redact_secrets_in_text`), attaches `redacted_preview` to Layer 1 `secrets` findings, and enforces a defense-in-depth post-normalization redaction pass across all Layer 2 scanner outputs (messages, remediations, scanner errors, CLI, JSON, SARIF, and MCP).

## 2. Scope & Non-Goals

### In Scope
1. **Deterministic masking helpers (`src/spechatch/security_audit.py`)**:
   - `mask_secret_value(raw: str) -> str`: strips surrounding whitespace; returns `"****"` for values shorter than 10 characters; otherwise returns `f"{cleaned[:4]}****{cleaned[-4:]}"`.
   - `redact_secrets_in_text(text: str) -> str`: replaces every match of `_SECRET_PATTERNS` with `mask_secret_value(...)`, masks passwords in `_DB_URL_RE` connection URIs (preserving scheme/user/host), and masks credentials in `http(s)://user:pass@host` URLs.
2. **Optional `redacted_preview` field on `SecurityFinding` (`src/spechatch/security_audit.py`)**:
   - Add `redacted_preview: str | None = None` to `SecurityFinding`.
   - Populate `redacted_preview` in `_scan_secrets()` for every matched secret pattern (using `mask_secret_value`) and database URL match (masking the password via `mask_secret_value`), and in `_scan_workspace()` for `plaintext_config_secret` matches.
   - Ensure `_scan_workspace()` `insecure_incubator_url` messages pass through `redact_secrets_in_text()` so embedded credentials in `http://user:pass@host` are never echoed.
3. **Defense-in-depth Layer 2 redaction (`src/spechatch/security_scan.py`)**:
   - Redact `message`, `remediation`, and `redacted_preview` on every normalized `SecurityFinding`, plus `ScannerRunResult.error` strings, before returning from `_execute_single_scanner()` / `run_security_scan()`.
   - Include `"redacted_preview"` in SARIF `result["properties"]` when present, and ensure SARIF `rules` / `results` text fields contain only redacted text.
4. **CLI text rendering (`src/spechatch/cli.py`)**:
   - Display `    Preview: {f.redacted_preview}` in `spechatch security audit` and `spechatch security scan` text output when `f.redacted_preview` is present.
5. **Security documentation (`SECURITY.md`)**:
   - Document the defense-in-depth secret redaction guarantee and masked preview behavior (`prefix****suffix` / `****`) under the Layer 1 & Layer 2 security gates baseline in `SECURITY.md`.
6. **Regression tests (`tests/test_security_audit.py`, `tests/test_security_scan.py`)**:
   - Verify raw test tokens never appear anywhere in CLI stdout, JSON, SARIF, or MCP tool responses for both Layer 1 and Layer 2.

### Out of Scope
- Adding new external secret-scanner integrations or changing default `security.scanners` config schema.
- Redacting arbitrary high-entropy strings that do not match known secret/credential patterns.
- Modifying git history or auto-rotating leaked credentials.

## 3. Acceptance Criteria (GIVEN / WHEN / THEN)

- [x] **AC-1:** **GIVEN** a file containing a matched secret token (e.g. `shk_...`, `sk-...`, `ghp_...`, `AKIA...`, or a database URI with embedded password), **WHEN** `spechatch security audit` (text, `--json`, `--sarif`) or `spechatch_security_audit` runs, **THEN** the finding includes a masked `redacted_preview` (`prefix****suffix` or password-masked URI) and the raw secret substring never appears anywhere in the serialized output.
- [x] **AC-2:** **GIVEN** a Layer 2 external scanner (JSON, SARIF, or exit-code fallback) emits a finding whose `message`, snippet, or stderr error contains a raw secret matching known secret or credentialed-URI patterns, **WHEN** `spechatch security scan` (text, `--json`, `--sarif`) or `spechatch_security_scan` normalizes the output, **THEN** the raw secret is masked before leaving SpecHatch and never appears in CLI, JSON, SARIF, or MCP outputs.
- [x] **AC-3:** **GIVEN** a short or empty secret match (fewer than 10 characters after stripping whitespace), **WHEN** `mask_secret_value()` runs, **THEN** it returns `"****"` without revealing any characters of the token.
- [x] **AC-4:** **GIVEN** a Layer 1 finding with `redacted_preview` set, **WHEN** rendered via CLI text output or `render_sarif()`, **THEN** CLI output displays `Preview: <redacted_preview>` and SARIF includes `redacted_preview` in `result.properties` without echoing the raw secret.
- [x] **AC-5:** **GIVEN** the updated codebase and test suite, **WHEN** `make check` and `spechatch verify` execute, **THEN** all linters, type checks, tests, and strict spec verifications pass with zero errors.

## 4. Edge Cases, Empty States & Error Handling

- **Empty or whitespace-only input:** `mask_secret_value("")` and `mask_secret_value("   ")` return `"****"`; `redact_secrets_in_text("")` returns `""`.
- **Short database passwords (< 10 chars):** Password portion of `postgresql://user:<short-pw>@db.example.com/app` is replaced with `"****"` (`postgresql://user:****@db.example.com`), revealing zero password characters while preserving scheme/user/host.
- **Multiple secrets on one line:** `_scan_secrets()` uses `pattern.finditer(line)` (or masks each matched token) and `redact_secrets_in_text()` replaces every occurrence in a single string.
- **Non-secret findings:** Findings in `ai-rules`, `ci`, or non-secret `workspace` checks keep `redacted_preview=None` and are omitted from CLI `Preview:` lines and SARIF `properties`.

## 5. Clarifications / Open Questions

- None. All requirements are carried forward from `NTH-0002` with exact masking rules and backward-compatible schema additions (`redacted_preview: str | None = None`).

## Origin

> Promoted from `NTH-0002` ([specs/nice-to-have/NTH-0002-defense-in-depth-secret-redaction-and-masked-previews-in-sec.md](specs/nice-to-have/NTH-0002-defense-in-depth-secret-redaction-and-masked-previews-in-sec.md)) on 2026-12-14 14:28.
