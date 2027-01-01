---
id: HF-0037
kind: hotfix
title: Rotate Sliding Board Session Cookie to Eliminate CodeQL Taint
status: done
version: 0.142.1
created: 2027-01-01 12:51
updated: '2027-01-01 12:57'
scope:
  - src/spechatch/incubator/routes_board.py
  - tests/test_incubator_board_backend.py
  - tests/test_concurrent_mcp_incubator_simulation.py
tests:
  required: true
  paths:
    - tests/test_incubator_board_backend.py
    - tests/test_concurrent_mcp_incubator_simulation.py
---

# HF-0037 — Rotate Sliding Board Session Cookie to Eliminate CodeQL Taint

## 1. Incident Summary & Impact

GitHub Advanced Security / CodeQL flagged a **Medium** alert (`py/cookie-injection` — *Construction of a cookie using user-supplied input*) on `src/spechatch/incubator/routes_board.py` in the `develop -> main` release PR (`v0.140.0 -> v0.142.0`).

`_maybe_slide_board_session()` passed `raw_cookie` (read from `request.cookies.get(BOARD_COOKIE_NAME)`) directly back into `response.set_cookie(key=BOARD_COOKIE_NAME, value=raw_cookie, ...)`, creating a tainted dataflow from HTTP request cookies into `Set-Cookie`.

## 2. Root Cause & Immediate Fix

- **Root Cause:** Re-issuing the existing `raw_cookie` string from the incoming request to refresh `Max-Age` during sliding session renewal (`000157`) propagates user-controlled input into `response.set_cookie()`.
- **Immediate Fix:** Rotate to a freshly generated CSPRNG token (`new_token = secrets.token_urlsafe(32)`) on sliding renewal:
  1. Create a new `BoardSession` row with `session_hash = hash_secret(new_token)`, preserving `created_at = board_sess.created_at` (so the absolute `board_session_max_lifetime_seconds` cap is strictly enforced) and setting `session_expires_at = target_expires`.
  2. Shorten the previous `BoardSession` row's `session_expires_at` to a 60-second grace window (`min(current_expires, now + timedelta(seconds=60))`) so concurrent in-flight browser tabs or `DEC-0001` multi-client requests using the previous cookie never experience transient `401` errors.
  3. Pass `value=new_token` (100% server-generated, zero user-input taint) to `response.set_cookie(...)`, removing the `raw_cookie` parameter from `_maybe_slide_board_session()` entirely.

## 3. Verification & Regression Test

- [x] **AC-1:** **GIVEN** an active `BoardSession` crossing the `< 50%` remaining TTL threshold, **WHEN** `GET /api/spechatch/v1/projects/{slug}/board/data` or `GET /ui/projects/{slug}/board` triggers sliding renewal, **THEN** `_maybe_slide_board_session()` rotates to a freshly generated `secrets.token_urlsafe(32)` cookie value (strictly different from the incoming cookie), persists a new `BoardSession` row preserving `created_at` and extended `session_expires_at`, and issues `Set-Cookie` (`HttpOnly; SameSite=Strict`) with zero user-supplied input flowing into `response.set_cookie()`.
- [x] **AC-2:** **GIVEN** a rotated session where the previous cookie is still in flight on concurrent requests (and a subsequent request uses the newly rotated cookie), **WHEN** both cookies hit `/board/data` within the 60-second grace window and then the rotated cookie is logged out via `POST .../board/logout`, **THEN** concurrent requests succeed with `200`, the rotated cookie works with the extended TTL (respecting the `created_at + max_lifetime` absolute cap), and logout revokes the rotated session (`401`).
- [x] **AC-3:** **GIVEN** 5 concurrent board readers crossing the `< 50%` sliding renewal threshold in `tests/test_concurrent_mcp_incubator_simulation.py` (`DEC-0001`), **WHEN** the concurrency simulation runs, **THEN** all 5 concurrent requests succeed with `200` and zero DB errors.
