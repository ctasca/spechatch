---
id: HF-0031
kind: hotfix
title: Eliminate Starlette TestClient per-request cookies DeprecationWarning in test_incubator_lessons.py
status: done
version: 0.134.3
created: 2026-12-26 13:54
updated: '2026-12-26 13:58'
tests:
  required: true
  paths:
    - tests/test_incubator_lessons.py
---

# HF-0031 — Eliminate Starlette TestClient per-request cookies DeprecationWarning in test_incubator_lessons.py

## 1. Incident Summary & Impact

CI (`windows-latest` and `ubuntu-latest`) emits a Starlette `DeprecationWarning` during `tests/test_incubator_lessons.py::test_incubator_lessons_rbac_sync_upsert_board_context_and_sse`:
`Setting per-request cookies=<...> is being deprecated, because the expected behaviour on cookie persistence is ambiguous. Set cookies directly on the client instance instead.`

## 2. Root Cause & Immediate Fix

- **Root Cause:** Line 186 of `tests/test_incubator_lessons.py` passes `cookies=r_board.cookies` directly into `incubator_client.get(...)`, which triggers Starlette's `TestClient` deprecation warning.
- **Fix:** Set cookies on the client instance (`incubator_client.cookies.update(r_board.cookies)`) before calling `incubator_client.get("/api/spechatch/v1/projects/demo/board/data")`, then clear client cookies (`incubator_client.cookies.clear()`) afterward so subsequent requests remain unpolluted.

## 3. Verification & Regression Test

- [x] **AC-1:** **GIVEN** `tests/test_incubator_lessons.py::test_incubator_lessons_rbac_sync_upsert_board_context_and_sse`, **WHEN** `make test` / `spechatch test run` executes, **THEN** the test passes with `0` Starlette `DeprecationWarning` warnings.
