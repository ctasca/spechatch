---
id: NTH-0004
kind: nice-to-have
title: Spec-to-Code Scope Guard and Living-Spec Drift Detection
status: done
created: 2026-12-14 15:33
updated: 2026-12-20 12:02
tests:
  required: false
promoted_to: '000113'
---
# NTH-0004 — Spec-to-Code Scope Guard and Living-Spec Drift Detection

## 1. Desire

Today Architectural Decisions (`DEC-*`) support `scope:` path globs that remind contributors when governed files are staged, and `spechatch verify` catches spec-to-roadmap drift — **but** specifications themselves have no declared file scope, leaving two real gaps in Spec-Driven Development:
1. **Living-spec drift:** A developer or AI agent edits production code governed by an already-shipped spec without revising that spec or linking a new spec/bugfix/hotfix.
2. **AI agent scope creep:** While implementing an active spec, an agent silently modifies unrelated modules outside the spec's declared plan/scope.

Add optional `scope:` path globs to spec frontmatter (mirroring `DEC-*` syntax, e.g. `scope: ["src/payments/refund.py", "src/payments/models.py"]`) and a `--diff <base>` mode on `spechatch verify` (plus `--staged` support):
- **Living-spec drift check:** When changed files match a completed (`done`) spec's `scope:` globs and neither that spec nor any newly added/updated spec, bugfix, or hotfix is included in the same diff, emit a `living_spec_drift` warning (or failure in strict mode).
- **Scope-creep check:** When an active (`implementing` / `in_progress`) spec declares `scope:` globs and the diff touches production files outside those globs (excluding `specs/`, `tests/`, and lockfiles/manifests), emit a `spec_scope_creep` warning (or failure when `--strict-scope` is enabled).

## 2. Why Later

ADR governed-path reminders and `spechatch verify --staged` already provide a baseline guardrail today. Adding spec-level `scope:` globs and `--diff <base>` enforcement is a progressive CI/pre-commit hardening feature that works best as opt-in once teams have active specs in place.

## 3. Trigger to Promote

Promote via `spechatch promote NTH-0004 --to spec` when:
- Teams want CI pull-request checks (`spechatch verify --diff origin/develop`) to enforce that behavioral changes to governed modules update or reference a spec, or
- Developers want automated detection of AI agent scope creep against a spec's declared file boundaries.

## 4. Candidate Acceptance Criteria (for Promotion)

- [ ] **AC-1:** **GIVEN** a completed spec `000042` with frontmatter `scope: ["src/payments/**"]` and a diff modifying `src/payments/refund.py` without touching `000042` or any other spec/bugfix/hotfix, **WHEN** `spechatch verify --diff <base>` (or `--staged`) runs, **THEN** it reports a `living_spec_drift` finding naming `src/payments/refund.py` and `000042`.
- [ ] **AC-2:** **GIVEN** the same diff also revises `000042` or introduces/updates a linked bugfix/hotfix/spec, **WHEN** `spechatch verify --diff <base>` runs, **THEN** no `living_spec_drift` finding is emitted.
- [ ] **AC-3:** **GIVEN** an active spec with `scope: ["src/payments/refund.py"]` and a diff that also edits an unrelated module `src/auth/tokens.py`, **WHEN** `spechatch verify --diff <base>` runs, **THEN** it reports a `spec_scope_creep` finding listing `src/auth/tokens.py`.
- [ ] **AC-4:** **GIVEN** existing specs without a `scope:` field, **WHEN** `spechatch verify` runs, **THEN** existing verification passes with zero breaking regressions.

> Promoted to `000113` ([specs/000113-spec-to-code-scope-guard-and-living-spec-drift-detection/specification.md](specs/000113-spec-to-code-scope-guard-and-living-spec-drift-detection/specification.md)) on 2026-12-20 12:02.
