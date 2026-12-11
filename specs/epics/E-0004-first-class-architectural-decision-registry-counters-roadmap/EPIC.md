---
id: E-0004
kind: epic
title: First-Class Architectural Decision Registry, Counters, Roadmap Ledger, and Interactive CLI
status: done
version: 0.71.0
authors:
  - ctasca
created: '2026-12-11 10:23'
updated: '2026-12-11 12:19'
tests:
  required: true
  files:
    - tests/test_decisions.py
    - tests/test_incubator_decisions.py
    - tests/test_roadmap_decisions.py
    - tests/test_decisions_wizard.py
---

# E-0004 — First-Class Architectural Decision Registry, Counters, Roadmap Ledger, and Interactive CLI

> *Evolve `spechatch decisions` from inline spec-frontmatter notes into a team-grade, conflict-free Architectural Decision Registry — with atomic Incubator counters, localized templates, stale-scope verification, an auto-synced `ROADMAP.md` ledger, zero new MCP tools, and an effortless interactive CLI.*

## 1. Goal

Building on Spec `000070` (`spechatch decisions`), eliminate cross-branch decision ID collisions, support repo-wide architectural decisions that span multiple specs, surface decisions automatically in `specs/ROADMAP.md`, `spechatch status`, and `spechatch roadmap summarize`, catch stale scopes before decisions silently rot, and make authoring accurate `--scope` globs effortless from the terminal — while keeping the MCP tool surface strictly at **19 tools** and preserving 100% backward compatibility with existing inline spec-frontmatter `decisions:` lists.

## 2. Scope & Non-Goals

### In Scope (4-Spec Breakdown)

- **Phase A (Spec 1) — Standalone Decision Registry, Config, Templates & Anti-Rot Verification:**
  - Add configurable decision path & counter to `spechatch.project.yml` (and expose in `spechatch init` and `spechatch config` without breaking existing configs that omit them):
    - `paths.decisions_dir` (default: `specs/decisions`)
    - `counters.decision` (default: `prefix: DEC-`, `start: 1`, `pad: 4`, `step: 1`)
  - Support standalone Markdown decision files (`specs/decisions/DEC-0001-<slug>.md`) with rich YAML frontmatter (`id`, `status`, `choice`, `rejected`, `reason`, `scope`, `specs`, `version`, `created`, `updated`, `authors`, `superseded_by`) and optional long-form Markdown rationale body.
  - Localized built-in decision templates across all 5 locales (`en-US`, `es-ES`, `it-IT`, `fr-FR`, `de-DE`), overridable via `.spechatch/templates/decision.md` and inspectable via `spechatch inspect`.
  - Add `spechatch decisions show <DEC_ID>` (full rationale, rejected options, affected specs, and live list of matched repo files) and `spechatch decisions deprecate <DEC_ID>` (retires a decision without needing a replacement `DEC-*`).
  - Unified decision collector reading **both** standalone `specs/decisions/DEC-*.md` files and legacy inline `decisions:` lists inside spec frontmatter, wired automatically into `spechatch decisions list`, `spechatch status`, `spechatch verify --staged`, and MCP `spechatch_context`.
  - **Integrity & anti-rot validation (`spechatch test`, `spechatch verify`, `spechatch doctor`):**
    - Duplicate `DEC-*` IDs across standalone + inline fail validation.
    - Decision IDs that do not match the configured `counters.decision` format (default `DEC-0001`, `pad: 4`) fail validation in `spechatch test` and `spechatch verify` with a clear error indicating the expected format.
    - `specs: [...]` references validated against known spec IDs; `superseded_by` validated for existence and acyclicity.
    - Non-blocking stale-scope warning in `verify` and `doctor` whenever an `active` decision's `scope:` glob matches 0 repository files.
- **Phase B (Spec 2, depends on Phase A) — Incubator Decision Ledger, Atomic Counters, Sync & Webhooks:**
  - Atomic decision ID allocation & Incubator decision persistence (Alembic migration supporting SQLite, PostgreSQL/Neon, and MySQL/MariaDB).
  - FastAPI endpoints + `client.py` + piggybacked auto-sync during `spechatch decisions add|supersede|deprecate`, `spechatch sync`, `spechatch roadmap sync`, and `spechatch_context` merge (with graceful offline fallback and strict `--local` / `--dry-run` opt-out).
  - Optional decision webhook events (`decision.created`, `decision.superseded`, `decision.deprecated`).
  - **Zero new MCP tools:** MCP surface stays strictly at 19 tools.
- **Phase C (Spec 3, depends on Phase A) — `ROADMAP.md` Architectural Decisions Ledger & Summary Reports:**
  - Deterministically render an `## Architectural Decisions` section inside `specs/ROADMAP.md` during `spechatch roadmap sync` across all 5 supported locales (`en-US`, `es-ES`, `it-IT`, `fr-FR`, `de-DE`).
  - Active decisions rendered in a clean, scannable Markdown table (`ID | Version | Date | Status | Choice | Rejected | Affected Specs | Scope`) with clickable links to each decision file or owning spec.
  - Superseded and deprecated decisions tucked into a collapsible `<details><summary>Superseded / Deprecated Decisions (N)</summary>` block so `ROADMAP.md` stays concise as history grows.
  - Omitted cleanly when a repository has `0` decisions.
  - Surface decisions recorded during the target release/date window inside `spechatch roadmap summarize` (especially for `--audience engineering`).
- **Phase D (Spec 4, depends on Phase A) — Interactive Decision Wizard, `?keyword` Scope Picker & Shell Autocompletion:**
  - Interactive creation mode (`spechatch decisions add -i` / `--interactive`, or auto-triggered when `spechatch decisions add` is invoked with no flags in a TTY).
  - Zero-dependency step-by-step prompts (`Choice`, `Rejected`, `Reason`, `Affected Specs`, `Scope`) with:
    - `readline` path Tab-completion (macOS/Linux),
    - built-in `?keyword` file/directory search right inside the `Scope` prompt (numbered selection, e.g. `1,3`),
    - live glob match preview (`✓ Matches 4 files` or `⚠ Matches 0 files — keep anyway?`).
  - Native shell autocompletion (`spechatch completion`) wired for `--scope` (file paths) and `--spec` (live spec IDs).

### Out of Scope

- Adding new MCP tools (MCP surface remains strictly 19 tools).
- Adding heavy third-party TUI dependencies (`textual`, `curses`, `prompt_toolkit`) unless explicitly approved later.
- Breaking or deprecating existing inline `decisions:` YAML lists in spec frontmatter (both storage modes coexist seamlessly).

## 3. Shared Architecture & Contracts

### 3.1. `spechatch.project.yml` Configuration Additions

```yaml
paths:
  specs_dir: specs
  decisions_dir: specs/decisions     # NEW (optional; defaults to <specs_dir>/decisions)
  constitution_file: specs/constitution.md
  roadmap_file: specs/ROADMAP.md

counters:
  decision:                          # NEW (optional; defaults to DEC-0001)
    counter: decision
    prefix: DEC-
    start: 1
    pad: 4
    step: 1
```

### 3.2. Standalone Decision File Contract (`specs/decisions/DEC-0001-<slug>.md`)

```yaml
---
id: DEC-0001
status: active                       # active | superseded | deprecated
choice: Store idempotency keys in-memory with an injectable clock
rejected:
  - Redis
  - SQLite-backed TTL cache
reason: Keep local CLI and single-container deployments dependency-free
scope:
  - src/payments/idempotency.py
  - tests/test_idempotency.py
specs:                               # optional list of affected spec IDs
  - '000070'
  - '000072'
version: 0.68.0                      # project version when recorded
created: '2026-12-11 10:30'
updated: '2026-12-11 10:30'
authors:
  - ctasca
superseded_by: null
---

# DEC-0001 — Store idempotency keys in-memory with an injectable clock

Optional extended rationale, trade-offs, benchmarks, or links.
```

### 3.3. Invariants

1. **Single Canonical Home per ID:** Each `DEC-*` ID MUST exist in at most one place (either a standalone file in `paths.decisions_dir` or an inline spec frontmatter entry); duplicates fail `spechatch test` and `spechatch verify`.
2. **Local-First, Incubator-Enhanced:** Every command works 100% offline from Git; when `SPECHATCH_INCUBATOR_AUTO_SYNC=true` (or `--remote`), ID allocation and sync talk to the Incubator with graceful offline fallback and strict `--local` / `--dry-run` opt-out.
3. **Zero New MCP Tools:** All existing 19 MCP tools keep their names and schemas; `spechatch_context` and `spechatch_roadmap_sync` transparently benefit from the upgraded decision registry.
4. **Deterministic `ROADMAP.md`:** Identical decision files always produce byte-for-byte identical Markdown output sorted by decision ID.
5. **Anti-Rot Scope Guard:** Active decisions with 0-match `scope:` globs emit non-blocking warnings in `spechatch verify` and `spechatch doctor` without breaking commits.

## 4. Resolved Design Decisions

1. **Incubator counter storage:** Reuse the existing `spec_counters` table with `counter_name = "decision"` (zero counter-table migration), paired with a dedicated `decisions` ledger table (Alembic migration) for synced decision records.
2. **Default write location for `spechatch decisions add`:** Standalone `specs/decisions/DEC-XXXX-<slug>.md` by default (with optional `--specs 000070,000072` or backward-compatible positional `<SPEC_ID>` linking to `specs: [<SPEC_ID>]`), plus explicit `--inline <SPEC_ID>` to write into spec frontmatter.
3. **Counter format & padding:** Strictly enforce the configured `counters.decision` format (default `prefix: DEC-`, `pad: 4` → `DEC-0001`). Legacy 3-digit IDs (`DEC-001`) are NOT silently accepted; any decision with a mismatched ID format produces a validation error in `spechatch test` and `spechatch verify` explaining how to fix it.
4. **Incubator webhooks for decisions:** Emit `decision.created`, `decision.superseded`, and `decision.deprecated` webhook events on actual state transitions in the Incubator DB (never re-firing on unchanged re-syncs).

## 5. Integration Acceptance Criteria

- [x] **AC-1:** **GIVEN** a project with `paths.decisions_dir` and `counters.decision` configured (or using defaults), **WHEN** a user runs `spechatch decisions add` locally or with Incubator auto-sync enabled, **THEN** a unique monotonically incremented decision ID is allocated (atomically via Incubator when online, locally when offline) and a valid localized standalone `DEC-*.md` file (respecting `.spechatch/templates/decision.md` if present) is written without breaking existing inline spec-frontmatter decisions.
- [x] **AC-2:** **GIVEN** a repository with both standalone `specs/decisions/DEC-*.md` files and inline spec-frontmatter `decisions:`, **WHEN** `spechatch decisions list`, `spechatch decisions show`, `spechatch decisions deprecate`, `spechatch status`, `spechatch verify --staged`, `spechatch doctor`, and MCP `spechatch_context` run, **THEN** all decisions are unified, duplicate IDs and invalid `specs:`/`superseded_by` links fail validation, 0-match active scopes emit a non-blocking warning, and superseded/deprecated decisions are excluded from `active_decisions`.
- [x] **AC-3:** **GIVEN** active and superseded/deprecated decisions linked to affected specs and versions, **WHEN** `spechatch roadmap sync` (or MCP `spechatch_roadmap_sync`) and `spechatch roadmap summarize` run, **THEN** `specs/ROADMAP.md` deterministically renders an `## Architectural Decisions` table for active decisions and a collapsible `<details>` section for superseded/deprecated decisions across all 5 supported locales, `roadmap summarize` includes in-window decisions, and zero new MCP tools are added.
- [x] **AC-4:** **GIVEN** `spechatch roadmap sync`, `spechatch sync`, or `spechatch decisions add|supersede|deprecate` with Incubator auto-sync active (and not `--local` or `--dry-run`), **WHEN** executed, **THEN** decisions sync alongside specs with clear status output, while `--local` and `--dry-run` perform zero network calls.
- [x] **AC-5:** **GIVEN** a developer running `spechatch decisions add -i` in a terminal, **WHEN** they use the interactive wizard and `?keyword` file search for `--scope`, **THEN** the wizard previews matched repo files live, warns on 0-match globs, and writes a valid decision file with zero new third-party TUI dependencies.
- [x] **AC-6:** **GIVEN** `spechatch init` and `spechatch config`, **WHEN** run on new or existing repositories, **THEN** `paths.decisions_dir` and `counters.decision` are cleanly configurable and backward-compatible with existing `spechatch.project.yml` files.
