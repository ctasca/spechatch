---
id: NTH-0005
kind: nice-to-have
title: Opt-In Automatic CHANGELOG.md Sync on Roadmap Sync and Version Bump
status: done
created: 2026-12-19 11:32
updated: 2026-12-29 12:37
tests:
  required: false
estimate: 5
promoted_to: 000148
---
# NTH-0005 — Opt-In Automatic `CHANGELOG.md` Sync on Roadmap Sync and Version Bump

## 1. Desire

Today `spechatch changelog -o CHANGELOG.md` is strictly manual, so `CHANGELOG.md` can silently drift behind `specs/ROADMAP.md` and `pyproject.toml` (as happened between `v0.71.5` and `v0.99.x`) unless every contributor or AI agent remembers to invoke it before committing.

Add an opt-in configuration setting in `spechatch.project.yml` (e.g. `paths.changelog_file: CHANGELOG.md` + `changelog.auto_sync: true`) and CLI flags (`--changelog` / `--no-changelog`) on `spechatch roadmap sync` and `spechatch version bump` (plus `spechatch_roadmap_sync` / `spechatch_version` MCP tools):
- When `changelog.auto_sync: true` (or `--changelog` is passed), regenerating `specs/ROADMAP.md` or bumping the project version also deterministically regenerates `CHANGELOG.md` (honoring `--dry-run`).
- Optionally add a `changelog_drift` check to `spechatch verify` when `changelog.auto_sync: true` so CI catches stale `CHANGELOG.md` files before merge.

## 2. Why Later

Running `spechatch changelog -o CHANGELOG.md` manually (or via repo rules / release CI) already works today without adding extra file writes to `roadmap sync` or `version bump`. Keeping this opt-in avoids surprising teams that maintain hand-edited changelogs or use external release tools (e.g., Release Please / Changesets).

## 3. Trigger to Promote

Promote via `spechatch promote NTH-0005 --to spec` when:
- Teams want zero-drift `CHANGELOG.md` updates automatically alongside `spechatch roadmap sync` and `spechatch version bump`, or
- We want `spechatch verify` to guard `CHANGELOG.md` freshness automatically in CI.

## 4. Candidate Acceptance Criteria (for Promotion)

- [ ] **AC-1:** **GIVEN** `changelog.auto_sync: true` in `spechatch.project.yml` (or `--changelog` passed to `spechatch roadmap sync` / `spechatch version bump`), **WHEN** the command runs, **THEN** `CHANGELOG.md` (or configured `paths.changelog_file`) is deterministically regenerated from completed specs.
- [ ] **AC-2:** **GIVEN** `--dry-run` with `changelog.auto_sync: true`, **WHEN** `spechatch roadmap sync --dry-run` or `spechatch version bump --dry-run` runs, **THEN** `CHANGELOG.md` is not modified on disk and the preview notes whether `CHANGELOG.md` would change.
- [ ] **AC-3:** **GIVEN** `changelog.auto_sync: false` (default) and no `--changelog` flag, **WHEN** `spechatch roadmap sync` or `spechatch version bump` runs, **THEN** `CHANGELOG.md` is untouched with zero breaking changes to existing repositories.
- [ ] **AC-4:** **GIVEN** `changelog.auto_sync: true` and a stale `CHANGELOG.md`, **WHEN** `spechatch verify` runs, **THEN** it flags `changelog_drift` with remediation instructions (`spechatch changelog -o CHANGELOG.md`).

> Promoted to `000148` ([specs/000148-opt-in-automatic-changelog-md-sync-on-roadmap-sync-and-versi/specification.md](specs/000148-opt-in-automatic-changelog-md-sync-on-roadmap-sync-and-versi/specification.md)) on 2026-12-29 12:37.
