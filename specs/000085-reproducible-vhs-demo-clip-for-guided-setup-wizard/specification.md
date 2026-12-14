---
id: '000085'
kind: spec
title: Reproducible VHS Demo Clip for Guided Setup Wizard
status: done
version: 0.77.2
depends_on:
  - '000084'
authors:
  - ctasca
created: '2026-12-14 10:43'
updated: '2026-12-14 11:04'
files:
  - media/clips/setup-wizard/clip8-setup-wizard.tape
  - media/clips/setup-wizard/clip8-setup-wizard.gif
  - media/clips/setup-wizard/clip8-setup-wizard.mp4
  - docs/getting-started.md
tests:
  required: true
  files:
    - tests/test_readme_docs.py
---

# 000085 — Reproducible VHS Demo Clip for Guided Setup Wizard

## 1. Intent & Problem

`E-0005` (`000081`–`000083`) and `000084` shipped the 0-to-hero `spechatch setup` command group (`wizard` with optional Architecture Blueprint scaffolding, `summarize`, and `self-update`). Adding a reproducible VHS demo clip (`clip8-setup-wizard`) embedded in `docs/getting-started.md` gives newcomers an immediate visual walkthrough of onboarding a fresh repository in under a minute.

## 2. Scope & Non-Goals

### In Scope
- Author a self-contained, reproducible VHS tape script at `media/clips/setup-wizard/clip8-setup-wizard.tape` matching `clip1`–`clip7` styling (`1200x680`, `Catppuccin Mocha`, `FontSize 18`, `WindowBar Colorful`) in an isolated `/tmp/acme-service` Git sandbox.
- Render both `media/clips/setup-wizard/clip8-setup-wizard.gif` and `media/clips/setup-wizard/clip8-setup-wizard.mp4` using `vhs`.
- Showcase the core `spechatch setup` workflow offline (`SPECHATCH_INCUBATOR_AUTO_SYNC=false`):
  1. Interactive `spechatch setup` stepping through repo scan, `spechatch.project.yml`, constitution + optional Architecture Blueprint, AI IDEs, optional packs, Git pre-commit hook, copy-paste MCP JSON, and `Doctor (local): PASSED`.
  2. `spechatch setup summarize --format text` showing the secret-free onboarding snapshot.
  3. `spechatch status` showing the freshly initialized morning cockpit.
- Embed `../media/clips/setup-wizard/clip8-setup-wizard.gif` near the top of `docs/getting-started.md`.
- Add automated asset and link integrity assertions in `tests/test_readme_docs.py`.

### Out of Scope
- Modifying any Python runtime behavior in `src/spechatch/`.
- Calling PyPI live during VHS recording (keeps recording 100% deterministic offline).

## 3. Acceptance Criteria

- [x] **AC-1:** **GIVEN** a workstation with `vhs`, `ffmpeg`, and the project virtualenv installed, **WHEN** `vhs media/clips/setup-wizard/clip8-setup-wizard.tape` is executed from the repository root, **THEN** the command exits with code `0` and produces non-empty `clip8-setup-wizard.gif` and `clip8-setup-wizard.mp4` files under `media/clips/setup-wizard/`.
- [x] **AC-2:** **GIVEN** `media/clips/setup-wizard/clip8-setup-wizard.tape`, **WHEN** inspected, **THEN** it uses the standard clip settings (`1200x680`, `Catppuccin Mocha`, `FontSize 18`, `WindowBar Colorful`), runs inside an isolated `/tmp/` Git sandbox, and exercises `spechatch setup`, `spechatch setup summarize`, and `spechatch status`.
- [x] **AC-3:** **GIVEN** `docs/getting-started.md`, **WHEN** inspected, **THEN** it embeds `../media/clips/setup-wizard/clip8-setup-wizard.gif` near the top of the guide.
- [x] **AC-4:** **GIVEN** `tests/test_readme_docs.py`, **WHEN** `make test` is executed, **THEN** automated assertions verify that `clip8-setup-wizard.tape`, `.gif`, and `.mp4` exist and are non-empty, and that the relative GIF link in `docs/getting-started.md` resolves cleanly.

## 4. Edge Cases, Empty States & Error Handling

- **Offline / deterministic execution:** Export `SPECHATCH_INCUBATOR_AUTO_SYNC=false` in the hidden VHS setup block so recording never blocks on network calls.
- **Idempotent `/tmp` sandbox:** Run `rm -rf /tmp/acme-service && mkdir -p ...` in the hidden setup block so repeated recordings produce clean output.
- **Interactive pacing in VHS:** Use crisp `Sleep` pauses between interactive wizard answers so viewers can read each step without clipping.

## 5. Clarifications / Open Questions

- None — follows the exact conventions established by `clip7-architectural-decisions` (`000079`).
