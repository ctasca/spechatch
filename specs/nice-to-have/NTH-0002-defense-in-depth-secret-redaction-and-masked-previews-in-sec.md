---
id: NTH-0002
kind: nice-to-have
title: Defense-in-depth secret redaction and masked previews in security audit and
  scan outputs
status: done
created: 2026-12-11 15:05
updated: 2026-12-14 14:28
tests:
  required: false
promoted_to: 000087
---
# NTH-0002 — Defense-in-depth secret redaction and masked previews in security audit and scan outputs

## 1. Desire

Guarantee that neither Layer 1 (`spechatch security audit` / `spechatch_security_audit`) nor Layer 2 (`spechatch security scan` / `spechatch_security_scan`) ever echoes raw matched secret values into CLI stdout, JSON, SARIF, or MCP tool responses — where an AI agent's context window or CI log could otherwise ingest the leaked credential — while optionally providing a safe masked preview (`prefix****suffix`, e.g. `sk-a****9f2c`) so developers can immediately recognize which token triggered a finding.

Concretely:
- Add a deterministic redaction helper (`mask_secret_value(raw)` and `redact_secrets_in_text(text)`) in `src/spechatch/security_audit.py`.
- Attach an optional `redacted_preview: str | None = None` field to `SecurityFinding` for `secrets`-category matches (`prefix****suffix`, or `****` for very short tokens) so users can locate the exact match on multi-token lines without exposing the raw value.
- Run a defense-in-depth redaction pass over normalized Layer 2 scanner output (`src/spechatch/security_scan.py`) — since external scanners (e.g. TruffleHog, Semgrep, Bandit) can include raw matched substrings in `message` or `snippet` fields — before serializing to CLI, JSON, SARIF, or MCP responses.
- Add regression tests verifying that raw test tokens never appear anywhere in serialized CLI, JSON, SARIF, or MCP outputs.

## 2. Why Later

- Layer 1 (`src/spechatch/security_audit.py`) already emits static descriptive messages (e.g. `"LLM provider API key (`sk-...`) detected."`) without interpolating matched secret substrings, so there is no active Layer 1 secret-echo bug today.
- Layer 2 external scanners are opt-in and team-configured; adding a unified post-normalization redaction pass plus `redacted_preview` is a clean hardening enhancement rather than an urgent blocker.

## 3. Trigger to Promote

Promote to a full `spec` (`spechatch promote NTH-0002 --to spec`) when:
- Teams adopt `spechatch_security_scan` via MCP with external secret scanners (e.g. TruffleHog/Gitleaks) where raw matched values could enter LLM context windows, or
- Developers request masked match previews (`prefix****suffix`) on `spechatch security audit` findings to disambiguate multiple credentials on the same line or file.

## 4. Candidate Acceptance Criteria

- [ ] **AC-1:** **GIVEN** a file containing a matched secret token (e.g. `shk_...`, `sk-...`, `ghp_...`, or a database URI with embedded password), **WHEN** `spechatch security audit --json` or `spechatch_security_audit` runs, **THEN** the finding includes a masked `redacted_preview` (`prefix****suffix`) and the raw secret substring never appears anywhere in the serialized output.
- [ ] **AC-2:** **GIVEN** a Layer 2 external scanner emits a finding whose `message` or snippet contains a raw secret matching known secret patterns, **WHEN** `spechatch security scan` or `spechatch_security_scan` normalizes the output (CLI, JSON, or SARIF), **THEN** the raw secret is masked (`prefix****suffix`) before leaving SpecHatch.
- [ ] **AC-3:** **GIVEN** a short or malformed secret match (fewer than 10 characters), **WHEN** `mask_secret_value()` runs, **THEN** it returns `"****"` without revealing any characters of the token.

> Promoted to `000087` ([specs/000087-defense-in-depth-secret-redaction-and-masked-previews-in-sec/specification.md](specs/000087-defense-in-depth-secret-redaction-and-masked-previews-in-sec/specification.md)) on 2026-12-14 14:28.
