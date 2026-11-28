---
id: E-0002
kind: epic
title: Executable Hooks, Staged Verification, Drift Guard, CI Regression Attribution,
  and Webhooks
status: done
version: 0.11.0
authors:
- carlo.tasca
created: 2026-11-27 17:03
updated: 2026-11-28 10:53
tests:
  required: true
  pytest:
  - tests/test_hooks_and_step.py
  - tests/test_verify_and_drift.py
  - tests/test_junit_ingest_and_webhooks.py
---

# E-0002 — Executable Hooks, Staged Verification, Drift Guard, CI Regression Attribution, and Webhooks

## 1. Goal

Deliver `spechatch`'s Phase 3 **Enforcement, Automation, and CI Traceability** layer so SDD guardrails are enforced automatically at commit and CI time rather than relying on manual checklists: executable lifecycle hooks, staged commit verification with spec-to-code drift detection, standard JUnit XML regression attribution, and filtered actionable webhook notifications.

## 2. Scope & Child Spec Breakdown

1. **Spec `000008` — Executable Hook Runner, Task Step Sync & Git Hook Installer:**
   - Execute `hooks` declared in `spechatch.project.yml` (`before-spec`, `after-spec`, with optional per-hook `kinds:` filter) with structured JSON payloads and non-zero exit enforcement.
   - `spechatch step <spec_id>` to parse `tasks.md` checkboxes and sync granular progress (`tasks_done/tasks_total`) with optional incubator upsert.
   - `spechatch install-hooks` to idempotently install a managed `.git/hooks/pre-commit` shim invoking `spechatch verify --staged`.
2. **Spec `000009` — Staged Verification & Spec-Implementation Drift Guard (`spechatch verify`):**
   - `spechatch verify [--staged]` combining frontmatter, artifact completeness, Clarify ambiguity gate, dead test-link detection, `executed_count > 0` linked-test execution gate, and roadmap drift check.
   - Optional `files:` / `contracts:` frontmatter ownership declarations: detect when staged changes modify files owned by a `complete` spec without referencing a revised or new spec ID.
   - Respect `mode: advisory | strict` from `spechatch.project.yml` (warnings + exit `0` in `advisory`, hard exit `1` in `strict`).
3. **Spec `000010` — JUnit CI Regression Attribution & Filtered Actionable Webhooks:**
   - Standard JUnit XML parser (`spechatch test ingest --junit <path...> --commit <sha> --branch <name>`) mapping failing test cases back to linked specs and updating live spec `health` (`healthy` | `regressed` | `untested` | `broken_link`) via Alembic migration `0004`.
   - Incubator webhook registry (`POST/GET/DELETE /api/spechatch/v1/projects/{slug}/webhooks`) with per-webhook event filters (`spec.regressed`, `spec.approved`, `spec.claimed`, `epic.unblocked`, etc.) and optional HMAC-SHA256 payload signatures.

### Out of Scope
- Native MCP server (`spechatch mcp`), Claude Code / Codex agent sync targets, and React Web Board with JWT/MFA (Phase 4).
- Language-specific test runner plugins (JUnit XML is the universal adapter).

## 3. Shared Architecture & Contracts

- **Graduated Strictness:** All enforcement commands respect `mode: advisory | strict` in `spechatch.project.yml`.
- **Hook Payload Contract:** Lifecycle hooks receive a JSON object on `stdin` containing `event`, `project`, `spec_id`, `kind`, `status`, and `cwd`.
- **Persistence:** Any new incubator tables/columns (`health`, `last_regression_commit`, `project_webhooks`) are added strictly via Alembic migrations with `SPECHATCH_TABLE_PREFIX` and `render_as_batch=True`.
- **Zero Raw `os.getenv`:** All runtime configuration continues to flow through `SpechatchSettings`.

## 4. Integration Acceptance Criteria

- [x] **IAC-1:** WHEN a developer runs `spechatch install-hooks` and stages a commit touching a file owned by a `done` spec without revising the spec, THE SYSTEM SHALL warn in `advisory` mode and block the commit (exit `1`) in `strict` mode.
- [x] **IAC-2:** WHEN CI runs `spechatch test ingest --junit report.xml --commit <sha> --branch <branch>` with a failing test linked to a `done` spec, THE SYSTEM SHALL mark that spec's `health` as `regressed` in the incubator ledger and emit a `spec.regressed` SSE/webhook notification.
- [x] **IAC-3:** WHEN a project configures `before-spec` / `after-spec` hooks (optionally filtered by `kinds:`) in `spechatch.project.yml`, THE SYSTEM SHALL execute matching hooks deterministically during `spechatch new` and abort on non-zero `before-spec` hook exit codes.
