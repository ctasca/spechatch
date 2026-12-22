---
id: HF-0023
kind: hotfix
title: Eliminate CodeQL Path-Expression Taint in Spec Board Static Asset Handlers
status: done
version: 0.114.3
created: 2026-12-22 15:26
updated: '2026-12-22 15:28'
tests:
  required: true
  files:
  - tests/test_board_ui_and_cli.py
  - tests/test_incubator_board_backend.py
---

# HF-0023 — Eliminate CodeQL Path-Expression Taint in Spec Board Static Asset Handlers

## 1. Incident Summary & Impact

GitHub CodeQL Code Scanning reported 4 **High** severity `py/path-injection` ("Uncontrolled data used in path expression") alerts on `main`:
- `#17` & `#18`: `src/spechatch/board_local.py` (lines 248–249)
- `#19` & `#20`: `src/spechatch/incubator/routes_board.py` (lines 420–422)

## 2. Root Cause & Immediate Fix

Both static asset handlers validated the HTTP `asset` parameter against `_STATIC_ALLOWLIST.get(asset)` and then constructed `asset_path = _STATIC_DIR / asset`. Because the untrusted HTTP `asset` string still flowed into a `Path` join expression, CodeQL flagged `.is_file()` and `.read_text()`/`.read_bytes()` as tainted path expressions.

**Fix:** Replace `_STATIC_ALLOWLIST: dict[str, str]` with `_STATIC_ASSETS: dict[str, tuple[Path, str]]` mapping each allowlisted asset key (`board.js`, `board.css`, `spechatch-icon.svg`) directly to a pre-constructed constant `(Path, media_type)` tuple in both `src/spechatch/incubator/routes_board.py` and `src/spechatch/board_local.py`. The untrusted HTTP `asset` string is used exclusively as a dictionary lookup key and never enters any path expression.

## 3. Verification & Regression Test

- [x] **AC-1:** **GIVEN** `src/spechatch/incubator/routes_board.py` and `src/spechatch/board_local.py`, **WHEN** serving `/ui/static/{asset}`, **THEN** both modules resolve `asset_path` and `media_type` strictly from pre-constructed constant `(Path, media_type)` tuples in `_STATIC_ASSETS` with zero `_STATIC_DIR / asset` path joins using request input.
- [x] **AC-2:** **GIVEN** requests to `/ui/static/board.js`, `/ui/static/board.css`, `/ui/static/spechatch-icon.svg`, and disallowed/traversal paths (e.g., `/ui/static/board.html`, `/ui/static/..%2F..%2Fetc%2Fpasswd`), **WHEN** served by both the Incubator FastAPI route and the `--local` loopback server, **THEN** allowlisted assets return `200 OK` with expected `Content-Type` and security headers while disallowed/traversal paths return `404 Not Found`.
