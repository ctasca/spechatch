---
id: '000073'
kind: spec
title: Standalone Decision Registry, Configurable Counters, Templates, and Anti-Rot Verification
status: done
epic_id: E-0004
version: 0.68.0
authors:
  - ctasca
created: '2026-12-11 10:45'
updated: '2026-12-11 11:06'
files:
  - src/spechatch/config.py
  - src/spechatch/decisions.py
  - src/spechatch/templates.py
  - src/spechatch/i18n.py
  - src/spechatch/inspect.py
  - src/spechatch/verify.py
  - src/spechatch/doctor.py
  - src/spechatch/status_view.py
  - src/spechatch/mcp_server.py
  - src/spechatch/cli.py
  - src/spechatch/manpage.py
  - docs/cli-reference.md
  - README.md
tests:
  required: true
  files:
    - tests/test_decisions.py
---

# 000073 — Standalone Decision Registry, Configurable Counters, Templates, and Anti-Rot Verification

## 1. Problem Statement

Spec `000070` introduced architectural decision memory inside individual spec YAML frontmatter (`decisions:`). As teams scale, three limitations emerge:

1. **Cross-cutting decisions have no natural home:** Architectural choices that govern multiple specs (or the entire repo) shouldn't be buried inside a single `specification.md` frontmatter block, and need room for extended Markdown rationale.
2. **Hardcoded ID format (`DEC-001`):** Unlike specs/epics/bugfixes, decisions have no configurable counter in `spechatch.project.yml`, making it impossible to standardize `DEC-0001` (4-digit padding) or custom prefixes like `ADR-0001`, and impossible to validate malformed IDs.
3. **Silent decision rot & missing lifecycle verbs:** Decisions can become stale when scoped files are renamed/deleted, `status: deprecated` has no CLI verb, and there is no `show` command to inspect a decision's full rationale and live matched files.

## 2. Scope & Contracts

### 2.1. Configuration (`spechatch.project.yml`)

- `paths.decisions_dir` (string, optional; defaults to `f"{paths.specs_dir}/decisions"`, i.e. `specs/decisions`).
- `counters.decision` (`CounterConfig`, optional; defaults to `counter: decision`, `prefix: DEC-`, `start: 1`, `pad: 4`, `step: 1`).
- Existing `spechatch.project.yml` files that omit either field remain 100% valid and resolve these defaults transparently.
- `spechatch init` scaffolds `paths.decisions_dir` and `counters.decision`; `spechatch config` reads and updates them cleanly.

### 2.2. Standalone Decision File Format (`specs/decisions/DEC-0001-<slug>.md`)

```yaml
---
id: DEC-0001
status: active                       # active | superseded | deprecated
choice: Store idempotency keys in-memory with an injectable clock
rejected:
  - Redis
reason: Keep local CLI and single-container deployments dependency-free
scope:
  - src/payments/idempotency.py
specs:
  - '000070'
  - '000072'
version: 0.68.0
created: '2026-12-11 10:45'
updated: '2026-12-11 10:45'
authors:
  - ctasca
superseded_by: null
---

# DEC-0001 — Store idempotency keys in-memory with an injectable clock

## Context & Rationale
...
```

- Localized built-in decision templates exist for all 5 supported locales (`en-US`, `es-ES`, `it-IT`, `fr-FR`, `de-DE`).
- Teams can override the template via `<paths.templates_dir>/decision.md` (default `.spechatch/templates/decision.md`), and `spechatch inspect` includes `decision` template discovery.

### 2.3. Unified Decision Collector & Backward Compatibility

- `discover_decisions(config, cwd, specs)` reads **both**:
  1. Standalone Markdown files under `paths.decisions_dir` (`*.md`), and
  2. Legacy inline `decisions:` lists inside spec YAML frontmatter.
- Returns normalized `DecisionEntry` objects carrying: `id`, `source` (`"standalone" | "inline"`), `file_path`, `specs: list[str]`, `spec_id` (first linked spec or `None`), `spec_title`, `status`, `choice`, `rejected`, `reason`, `scope`, `version`, `created`, `updated`, `authors`, `superseded_by`, and `body`.
- `spechatch decisions list`, `spechatch status`, `spechatch verify --staged`, and MCP `spechatch_context` all consume the unified collector (zero new MCP tools).

### 2.4. CLI Contract (`spechatch decisions`)

- `spechatch decisions add [SPEC_ID] --choice ... --reason ... [--rejected ...] [--scope ...] [--specs ID1,ID2] [--id DEC-XXXX] [--inline] [--version X.Y.Z] [--author HANDLE] [--json]`
  - **Default:** Creates a standalone file in `paths.decisions_dir` using the next formatted counter ID (`DEC-0001`), auto-populating `version` (detected project version), `created`/`updated`, and `authors` (from `--author` / `SPECHATCH_AUTHOR` / git user).
  - Backward-compatible positional `[SPEC_ID]` links `specs: [SPEC_ID]` on the standalone file (merged with `--specs`).
  - Passing `--inline` requires `[SPEC_ID]` and writes into that spec's YAML frontmatter (legacy behavior).
- `spechatch decisions show <DEC_ID> [--json]`
  - Displays full metadata, rationale body, affected specs, and the live list of repository files currently matching `scope:` globs.
- `spechatch decisions list [--status active|superseded|deprecated|all] [--file PATH] [--spec SPEC_ID] [--json]`
- `spechatch decisions supersede <DEC_ID> --by <NEW_DEC_ID> [--json]` (works seamlessly across standalone and inline decisions).
- `spechatch decisions deprecate <DEC_ID> [--reason "..."] [--json]` (sets `status: deprecated`, updates `updated` timestamp, works across standalone and inline).

### 2.5. Strict Format Validation & Anti-Rot Checks (`test`, `verify`, `doctor`)

1. **Strict Counter Format:** Every decision ID (standalone or inline) MUST match the configured `counters.decision` format (`prefix` + exactly `pad` digits, or more digits once counter overflows `10**pad`, e.g. `DEC-0001`..`DEC-9999`, `DEC-10000`). Mismatched IDs (e.g. `DEC-001` when `pad: 4` is configured) fail `spechatch test` and `spechatch verify` with a clear actionable error showing the expected format.
2. **Single Canonical Home:** Duplicate decision IDs across standalone files and/or inline spec frontmatter fail `spechatch test` and `spechatch verify`.
3. **Referential Integrity:**
   - `specs:` entries must reference existing discovered spec IDs (error if unknown).
   - `superseded_by` must reference an existing decision ID and must not form a cycle (error if broken/cyclic).
4. **Anti-Rot Stale-Scope Warning:** For every `active` decision with non-empty `scope:`, if a glob pattern matches **0 files** in the repository, `spechatch verify` and `spechatch doctor` emit a **non-blocking warning** (`DEC-0001 scope '<glob>' matches 0 files — update scope or deprecate`).

## 3. Acceptance Criteria

- [x] **AC-1:** **GIVEN** a project with default or custom `paths.decisions_dir` and `counters.decision` in `spechatch.project.yml`, **WHEN** `spechatch decisions add --choice "..." --rejected "..." --reason "..." --scope "..." --specs 000070` runs, **THEN** a localized standalone Markdown file (`specs/decisions/DEC-0001-<slug>.md`, respecting `.spechatch/templates/decision.md` if present) is created with populated `version`, `created`, `updated`, `authors`, and `specs`.
- [x] **AC-2:** **GIVEN** `spechatch decisions add 000070 --inline --choice "..." --reason "..."`, **WHEN** executed, **THEN** it writes into `000070`'s spec frontmatter using the configured `counters.decision` format (`DEC-0001`), while omitting `--inline` writes a standalone file pre-linked to `specs: ['000070']`.
- [x] **AC-3:** **GIVEN** a repository containing both standalone `specs/decisions/DEC-*.md` files and inline spec-frontmatter decisions, **WHEN** `spechatch decisions list`, `spechatch decisions show <DEC_ID>`, `spechatch decisions deprecate <DEC_ID>`, `spechatch decisions supersede`, `spechatch status`, and MCP `spechatch_context` run, **THEN** all decisions are unified, `show` lists live matched repo files, `deprecate` sets `status: deprecated`, and `active_decisions` excludes `superseded` and `deprecated` entries.
- [x] **AC-4:** **GIVEN** a decision with a malformed ID (e.g. `DEC-001` when `pad: 4`), a duplicate ID across standalone and inline, a nonexistent `specs:` entry, or a broken/cyclic `superseded_by` link, **WHEN** `spechatch test` or `spechatch verify` runs, **THEN** validation fails with a clear, actionable error message.
- [x] **AC-5:** **GIVEN** an `active` decision whose `scope:` glob matches 0 files in the repository, **WHEN** `spechatch verify` or `spechatch doctor` runs, **THEN** it emits a non-blocking stale-scope warning without failing the exit code.
- [x] **AC-6:** **GIVEN** `spechatch init`, `spechatch config`, `spechatch inspect`, and updated docs (`manpage.py`, `docs/cli-reference.md`, `README.md`), **WHEN** `make check` and `spechatch verify` run, **THEN** all checks and tests pass with 0 issues and 0 new MCP tools added.

## 4. Out of Scope

- Incubator DB persistence, remote atomic counter allocation, and decision webhooks (Spec `000074`).
- `ROADMAP.md` Architectural Decisions table and `roadmap summarize` integration (Spec `000075`).
- Interactive `-i` wizard, `?keyword` scope picker, and shell autocompletion for `--scope`/`--spec` (Spec `000076`).
