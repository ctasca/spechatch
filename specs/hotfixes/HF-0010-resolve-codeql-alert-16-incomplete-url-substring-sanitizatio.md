---
id: HF-0010
kind: hotfix
title: Resolve CodeQL alert 16 incomplete URL substring sanitization in test_setup_summarize
status: done
version: 0.77.3
created: 2026-12-14 11:16
updated: 2026-12-14 11:16
tests:
  required: true
  paths:
    - tests/test_setup_summarize.py
---

# HF-0010 — Resolve CodeQL alert 16 incomplete URL substring sanitization in test_setup_summarize

## 1. Incident Summary & Impact

GitHub CodeQL code-scanning alert **#16** (`py/incomplete-url-substring-sanitization`) flagged
`tests/test_setup_summarize.py:93` on `main`:

```python
assert "https://incubator.example.com:8443" in out
```

Although the assertion lives in a unit test verifying CLI summary output, CodeQL treats any
substring membership check (`in`) with a URL literal as incomplete URL sanitization. Leaving the
alert open pollutes the repository's Security tab and blocks a clean CodeQL scan.

## 2. Root Cause & Immediate Fix

In `test_setup_summarize_never_leaks_secrets_or_db_credentials`, the loop over `("text", "markdown", "json")`
used a single loose substring check (`assert "https://incubator.example.com:8443" in out`) instead
of asserting the exact rendered field for each output format.

Replace the substring check with exact format-specific equality checks:
- **`text`**: locate the `Incubator:` line in `out.splitlines()` and assert exact line equality
  including `host=https://incubator.example.com:8443`.
- **`markdown`**: locate the `| **Incubator** |` table row in `out.splitlines()` and assert exact
  row equality including `` `https://incubator.example.com:8443` ``.
- **`json`**: parse `json.loads(out)` and assert `payload["incubator_url_host"] == "https://incubator.example.com:8443"`.

This eliminates the URL substring `in` check that triggers CodeQL `py/incomplete-url-substring-sanitization`
while strengthening test coverage for every output format.

## 3. Verification & Regression Test

- [x] **AC-1:** **GIVEN** `tests/test_setup_summarize.py`, **WHEN** inspecting `test_setup_summarize_never_leaks_secrets_or_db_credentials`, **THEN** no URL literal is tested with a raw substring `in` check against CLI output.
- [x] **AC-2:** **GIVEN** a credentialed `SPECHATCH_URL` (`https://incuser:IncPass123@incubator.example.com:8443/api?token=leak`), **WHEN** `spechatch setup summarize` runs in `text`, `markdown`, and `json` formats, **THEN** each format's rendered incubator host field equals `https://incubator.example.com:8443` exactly and no credentials or query tokens leak.
- [x] **AC-3:** **GIVEN** the updated test suite, **WHEN** `make check` and `spechatch verify` execute, **THEN** all linters, type checks, tests, and spec verifications pass with zero errors.
