---
id: HF-0022
kind: hotfix
title: Use Bundled spechatch-icon.svg as Spec Board Header Logo and Favicon
status: done
version: '0.111.1'
created: 2026-12-22 13:02
updated: 2026-12-22 13:02
tests:
  required: true
  paths:
  - tests/test_board_ui_and_cli.py
  - tests/test_incubator_board_backend.py
---

# HF-0022 — Use Bundled `spechatch-icon.svg` as Spec Board Header Logo and Favicon

## 1. Incident Summary & Impact

The Live Spec Board (`spechatch board`) currently renders a generic inline SVG rectangle icon in the top-left header and has no browser favicon instead of using SpecHatch's brand icon (`media/spechatch-icon.svg`).

## 2. Root Cause & Immediate Fix

`media/spechatch-icon.svg` lives outside `src/spechatch/` and was not bundled in `src/spechatch/incubator/static/` or allowlisted on `/ui/static/{asset}`.

Fix:
- Bundle `src/spechatch/incubator/static/spechatch-icon.svg` (copied from `media/spechatch-icon.svg`) so it ships inside the Python wheel.
- Add `"spechatch-icon.svg": "image/svg+xml"` to `_STATIC_ALLOWLIST` in both `src/spechatch/incubator/routes_board.py` and `src/spechatch/board_local.py` (remains 100% compatible with strict CSP `img-src 'self' data:`).
- Add `<link rel="icon" type="image/svg+xml" href="/ui/static/spechatch-icon.svg" />` to `board.html` and render `<img src="/ui/static/spechatch-icon.svg" alt="SpecHatch" class="sh-logo-img" />` via `document.createElement("img")` in `board.js`.
- Align `board.js` SSE `EventSource` listeners with all actual Incubator event names (`roadmap.upserted`, `spec.approved`, `spec.revised`, `spec.claimed`, `spec.released`, `spec.tested`, `spec.regressed`, `spec.recovered`, `spec.abandoned`, `spec.linked`, `spec.unlinked`, `version.bumped`, `decision.*`) so new/updated cards appear and move live without manual refresh.

## 3. Verification & Regression Test

- [x] **AC-1:** **GIVEN** the Incubator server and the local loopback board server, **WHEN** requesting `GET /ui/static/spechatch-icon.svg`, **THEN** both return `200 OK` with `Content-Type: image/svg+xml` and `X-Content-Type-Options: nosniff` while continuing to reject non-allowlisted or traversal paths with `404`.
- [x] **AC-2:** **GIVEN** `board.html` and `board.js`, **WHEN** inspected by `tests/test_board_ui_and_cli.py`, **THEN** `board.html` declares `/ui/static/spechatch-icon.svg` as its favicon, `board.js` renders `/ui/static/spechatch-icon.svg` in the header brand mark via safe DOM APIs, subscribes to all real Incubator SSE events (`roadmap.upserted`, `spec.claimed`, `spec.regressed`, `version.bumped`, etc.), and passes the zero-XSS static audit with 0 findings.
