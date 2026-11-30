---
id: '000029'
kind: spec
title: Out-of-the-Box Optional Skills and Rules Catalog
status: done
version: 0.28.0
authors:
- ctasca
created: '2026-11-30 15:22'
updated: '2026-11-30 15:48'
promoted_from: BS-0001
files:
  - src/spechatch/agents.py
  - src/spechatch/scanner.py
  - src/spechatch/cli.py
  - src/spechatch/locales/en-US.json
  - src/spechatch/locales/es-ES.json
  - src/spechatch/locales/it-IT.json
  - src/spechatch/locales/fr-FR.json
  - src/spechatch/locales/de-DE.json
  - src/spechatch/manpage.py
  - README.md
tests:
  required: true
  files:
    - tests/test_agent_catalog.py
---

# 000029 — Out-of-the-Box Optional Skills and Rules Catalog

## 1. Intent & Problem

Currently `spechatch` ships only 3 SDD workflow skills (`spechatch-driven-development`, `spechatch-context`, `spechatch-sync-cursor`) and 4 rule packs (`spechatch-core`, `gitflow`, `quality-gate`, `release`), with no discovery command (`catalog`) and no CLI way to enable/disable packs without editing `spechatch.project.yml` by hand.

Following the Layered Hybrid strategy resolved in `BS-0001` (Phase A), this specification introduces:
1. **Tier 1 — Timeless Methodology Skills & Rule Packs** (opt-in, stack-agnostic).
2. **Tier 2 — Thin Language/Tooling Invariant Rule Packs** (opt-in, stack-detected by `spechatch init --scan`).
3. **Catalog & Toggle CLI (`spechatch agents|skills|rules catalog|add|remove`)** so developers can browse and manage packs cleanly from the terminal.
4. **Dual-Mode `spechatch init --scan`** (suggest detected packs by default, or auto-enable via `--auto-packs` / explicit `--packs`).
5. **Full BCP 47 Localization** across all 5 supported locales (`en-US`, `es-ES`, `it-IT`, `fr-FR`, `de-DE`) while keeping YAML frontmatter keys/triggers canonical English.

## 2. Scope & Non-Goals

### In Scope
- **Catalog Metadata Registry (`SKILL_CATALOG`, `RULE_PACK_CATALOG` in `src/spechatch/agents.py`):**
  - Every bundled skill and rule pack has structured metadata: `name`, `kind` (`"skill" | "rule_pack"`), `tier` (`"core" | "methodology" | "tooling"`), and `summary`.
  - **Tier 1 Methodology Skills (4 new, opt-in):**
    - `spechatch-code-review` — Spec-to-diff review checklist (correctness, edge cases, contract drift, test coverage).
    - `spechatch-bug-triage` — Reproduce → root-cause → failing regression test → `bugfix` spec → fix.
    - `spechatch-safe-refactor` — Characterization tests first, small behavior-preserving steps.
    - `spechatch-security-review` — Authn/authz, secret hygiene, input validation, dependency audit checklist.
  - **Tier 1 Methodology Rule Packs (5 new, opt-in):**
    - `conventional-commits` — Atomic commits & Conventional Commits format.
    - `tdd-first` — Write failing tests before implementation; never weaken assertions to make tests pass.
    - `security-hygiene` — Never commit secrets, validate untrusted input, parameterized queries, least privilege.
    - `sql-migrations` — Forward-only/reversible migrations, never mutate already-applied migrations.
    - `docs-sync` — Keep `README.md`, `.env.example`, and API contracts synchronized with behavioral changes.
  - **Tier 2 Tooling-Invariant Rule Packs (4 new, opt-in):**
    - `python-uv` — Always `uv run` / `uv add`, typed Python, `pyproject.toml` as source of truth.
    - `typescript-strict` — Strict TypeScript (`noImplicitAny`), lockfile discipline, no unsafe `any` casts.
    - `go-standard` — `gofmt`, `go vet`, table-driven tests, explicit `%w` error wrapping.
    - `rust-cargo` — `cargo fmt`, `cargo clippy`, prefer `Result` over `.unwrap()` in library code.
- **BCP 47 Localization (`src/spechatch/locales/*.json`):**
  - All new Tier 1 & Tier 2 skills and rule packs render localized prose in `en-US`, `es-ES`, `it-IT`, `fr-FR`, and `de-DE` (resolving via `config.locale` / `--lang` / `SPECHATCH_LOCALE`) while keeping YAML frontmatter keys (`trigger:`, `description:`, `name:`) and `<!-- managed-by: spechatch -->` canonical English.
- **CLI Ergonomics (`src/spechatch/cli.py`):**
  - `spechatch <agents|skills|rules> catalog [--tier core|methodology|tooling]` — Lists all available skills and/or rule packs with tier, enabled/available status, and summary.
  - `spechatch <agents|skills|rules> add <name...> [--sync]` — Adds one or more skills/rule packs to `spechatch.project.yml` (idempotent; validates against catalog; optionally runs `sync` immediately with `--sync`).
  - `spechatch <agents|skills|rules> remove <name...>` — Removes one or more skills/rule packs from `spechatch.project.yml`.
- **Dual-Mode `spechatch init --scan` (`src/spechatch/scanner.py` + `src/spechatch/cli.py`):**
  - Scanner recommends matching Tier 2 packs based on detected stack (`python` + `uv` → `python-uv`, `typescript` → `typescript-strict`, `go` → `go-standard`, `rust` → `rust-cargo`).
  - Default `spechatch init --scan`: keeps `rule_packs: [spechatch-core]` and prints suggested opt-in packs + the exact `spechatch agents add ...` command.
  - `spechatch init --scan --auto-packs`: automatically includes detected Tier 2 packs in `agents.rule_packs`.
  - `spechatch init --packs <csv>`: explicitly enables the given comma-separated rule packs / skills.
- **Tests (`tests/test_agent_catalog.py`):**
  - Verify every Tier 1/2 skill and rule pack renders cleanly across all 5 locales and syncs to Antigravity, Cursor, Claude Code, and Codex.
  - Verify `catalog`, `add`, `remove` (and `--sync`) update `spechatch.project.yml` idempotently and reject unknown pack names.
  - Verify `init --scan` (suggest-only) vs `init --scan --auto-packs` vs `init --packs ...`.

### Non-Goals
- Deep opinionated framework packs (`nextjs`, `django`, `react-tanstack-redux`, etc.) — deferred to Tier 3 external/team-owned pack sources (`Phase B`).
- Auto-deleting previously synced files on `remove` (users manage unmanaged/removed files explicitly or via git).

## 3. Acceptance Criteria

- [x] **AC-1:** `spechatch agents catalog` (and `skills catalog` / `rules catalog`) displays all 7 skills and 13 rule packs grouped by tier (`core`, `methodology`, `tooling`) with enabled status.
- [x] **AC-2:** `spechatch agents add <name...> [--sync]` and `remove <name...>` idempotently update `spechatch.project.yml` and reject unknown names with exit code `1`.
- [x] **AC-3:** `spechatch init --scan` prints detected Tier 2 pack suggestions without auto-enabling them, while `spechatch init --scan --auto-packs` auto-enables them and `--packs` enables explicit selections.
- [x] **AC-4:** All 4 new Tier 1 skills and 9 new Tier 1/2 rule packs render localized prose across `en-US`, `es-ES`, `it-IT`, `fr-FR`, and `de-DE` with canonical English frontmatter and sync cleanly across all 4 agent targets.
- [x] **AC-5:** `tests/test_agent_catalog.py`, `tests/test_cli_help_and_man.py`, `tests/test_readme_docs.py`, and `spechatch verify` all pass with 0 issues.

## Origin

> Promoted from `BS-0001` ([specs/brainstorms/BS-0001-out-of-the-box-optional-skills-and-rules-strategy.md](specs/brainstorms/BS-0001-out-of-the-box-optional-skills-and-rules-strategy.md)) on 2026-11-30 15:22.
