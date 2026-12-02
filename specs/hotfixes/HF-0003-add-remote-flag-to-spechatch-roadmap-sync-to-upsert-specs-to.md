---
id: HF-0003
kind: hotfix
title: Add --remote flag to spechatch roadmap sync to upsert specs to incubator DB
status: done
version: 0.14.1
authors:
- carlo.tasca
created: 2026-11-28 13:59
updated: 2026-11-28 13:59
tests:
  required: true
  pytest:
  - tests/test_client_and_cli_incubator.py
---

# HF-0003 — Add --remote flag to spechatch roadmap sync to upsert specs to incubator DB

## 1. Incident / Symptom

Developers updating spec statuses locally could only push the full roadmap to the incubator database via `spechatch bootstrap`, which requires `maintainer+` role and is framed as a one-time onboarding command. `spechatch roadmap sync` only regenerated local `specs/ROADMAP.md`.

## 2. Fix

- Add `--remote` flag to `spechatch roadmap sync` in `src/spechatch/cli.py`.
- When `--remote` is passed (and `--dry-run` is not set), discover all local specs and upsert each one to `POST /api/spechatch/v1/projects/{slug}/roadmap` (which requires only `developer+` role) along with `constitution_hash`.
- Document `--remote` in `README.md`.

## 3. Acceptance Criteria (EARS)

- [x] **AC-1:** WHEN a developer runs `spechatch roadmap sync --remote`, THE SYSTEM SHALL update local `specs/ROADMAP.md` and upsert every discovered spec to the incubator ledger via `POST /projects/{slug}/roadmap`.
- [x] **AC-2:** WHEN `spechatch roadmap sync --remote --dry-run` is run, THE SYSTEM SHALL preview local diff and print how many specs would be synced without mutating disk or calling the incubator.
