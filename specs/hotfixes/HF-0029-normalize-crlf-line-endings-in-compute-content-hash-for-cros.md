---
id: HF-0029
kind: hotfix
title: Normalize CRLF line endings in compute_content_hash for cross-platform Windows
  CI parity
status: done
version: 0.134.1
created: 2026-12-26 13:17
updated: '2026-12-26 13:21'
tests:
  required: true
  paths:
    - tests/test_upstream_invalidation.py
---

# HF-0029 — Normalize CRLF line endings in compute_content_hash for cross-platform Windows CI parity

## 1. Incident Summary & Impact

On `windows-latest` CI runners (where Git checks out Markdown files with CRLF `\r\n` line endings), `uv run --all-extras spechatch verify` failed with `[WARN] [upstream_needs_revalidation]` on `000146` (claiming upstream `000145` changed) and cascading `[FAIL] [roadmap_drift]` on `specs/ROADMAP.md`, while `ubuntu-latest` and macOS passed cleanly.

## 2. Root Cause & Immediate Fix

- **Root Cause:** `compute_content_hash()` and `compute_constitution_hash()` in `src/spechatch/specs.py` hashed raw `read_bytes()` without normalizing `\r\n` to `\n`. When `upstream_hashes` were recorded on macOS/Linux (LF), Windows CRLF checkouts produced different SHA-256 digests, flagging downstream specs as stale and injecting `· ⚠ stale` into the rendered `ROADMAP.md`.
- **Fix:** Normalize `b"\r\n"` to `b"\n"` before updating SHA-256 in both `compute_content_hash()` and `compute_constitution_hash()`. LF hashes remain byte-for-byte identical, and Windows CRLF checkouts now produce identical hashes.

## 3. Verification & Regression Test

- [x] **AC-1:** **GIVEN** identical single-file and multi-file Markdown specs written with LF (`\n`) vs. CRLF (`\r\n`) line endings, **WHEN** `compute_content_hash()` runs, **THEN** both return the exact same 16-character SHA-256 digest.
- [x] **AC-2:** **GIVEN** identical `specs/constitution.md` content written with LF vs. CRLF line endings, **WHEN** `compute_constitution_hash()` runs, **THEN** both return the exact same SHA-256 digest.
