# Architectural Decision Registry (`spechatch decisions`)

> *Specs tell AI agents **what** to build. Decisions tell them **why** — and what was explicitly rejected so fresh or post-compaction sessions never cheerfully re-propose a dead end.*

---

## 1. Why Architectural Decision Memory?

Most Spec-Driven Development (SDD) tools only track *what* to build. Two weeks later, a fresh AI coding agent opens your repository (or resumes after context compaction), looks at your code, thinks *"Redis / a different abstraction would be cleaner here,"* and silently refactors away a deliberate engineering constraint — while every single unit test still passes.

`spechatch decisions` solves this with a **two-layer, lifecycle-managed Architectural Decision Registry**:

1. **Layer 1 — Probabilistic Steering (MCP `spechatch_context`):** Every fresh agent session automatically receives only **`active`** decisions (prioritized by file scope) — never stale superseded or deprecated history.
2. **Layer 2 — Deterministic Guardrails (CLI & Git Hooks):** `spechatch verify --staged` prints a non-blocking pre-commit heads-up whenever a staged diff touches a governed file, `verify` & `doctor` warn on 0-match stale scopes, and `spechatch test` enforces strict counter format and referential integrity.

---

## 2. Configuration & Storage (`spechatch.project.yml`)

Decisions live in Git alongside your specs with zero server required. Configure their directory and ID format in `spechatch.project.yml` (both optional — existing configs automatically resolve these defaults):

```yaml
paths:
  specs_dir: specs
  decisions_dir: specs/decisions     # Default: <paths.specs_dir>/decisions

counters:
  decision:
    counter: decision
    prefix: DEC-
    start: 1
    pad: 4                           # Produces DEC-0001, DEC-0002, ...
    step: 1
```

### Standalone Decision Files (Default)

By default, `spechatch decisions add` writes a standalone Markdown file under `paths.decisions_dir` (`specs/decisions/DEC-0001-<slug>.md`) with structured YAML frontmatter and optional long-form Markdown rationale:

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
specs:
  - '000070'
  - '000073'
version: 0.71.0
created: '2026-12-11 10:30'
updated: '2026-12-11 10:30'
authors:
  - ctasca
superseded_by: null
---

# DEC-0001 — Store idempotency keys in-memory with an injectable clock

## 1. Context & Rationale
...
```

- **Localized Templates & Overrides:** Built-in decision templates are localized across all 5 supported locales (`en-US`, `es-ES`, `it-IT`, `fr-FR`, `de-DE`). To customize the body for your team, create `.spechatch/templates/decision.md`.
- **Legacy Inline Mode (`--inline`):** Decisions stored inline inside a spec's `specification.md` YAML frontmatter (`decisions:`) remain 100% supported and are unified transparently with standalone files across every command.

---

## 3. Authoring & Inspecting Decisions

### Interactive Wizard (`-i` / `--interactive`)

Run `spechatch decisions add -i` (or simply `spechatch decisions add` in an interactive terminal) for a zero-dependency step-by-step wizard:

```bash
spechatch decisions add -i
```

- **POSIX `readline` Tab-completion** for file paths at the `Scope>` prompt.
- **Built-in `?keyword` search:** Type `?payments` or `?auth` to list numbered repository files and directories and pick `1,3`.
- **Live glob preview:** Immediately prints `✓ Matches 4 file(s): ...` or `⚠ Matches 0 repository files — keep anyway? [y/N]` so typos are caught on the spot.
- **CI-safe:** Calling `spechatch decisions add` without `--choice`/`--reason` in a non-TTY stream fails fast with exit `1` instead of hanging.

### Non-Interactive CLI Flags

```bash
# Create a standalone decision linked to one or more specs
spechatch decisions add \
  --choice "Use pydantic-settings for all SPECHATCH_* env vars" \
  --rejected "Direct os.getenv()" \
  --reason "Centralized typed validation and test isolation" \
  --scope "src/spechatch/**" \
  --specs 000070,000073

# Legacy inline mode (writes into a single spec's YAML frontmatter)
spechatch decisions add 000070 --inline \
  --choice "Keep local CLI dependency-free" \
  --reason "Fast startup without external brokers"
```

### Querying & Inspecting

```bash
# List active decisions (filter by --status active|superseded|deprecated|all, --file, --spec, --json)
spechatch decisions list
spechatch decisions list --file src/payments/idempotency.py
spechatch decisions list --spec 000070 --status all

# Show full rationale, affected specs, and live matched repository files
spechatch decisions show DEC-0001
```

Native shell autocompletion (`spechatch completion zsh|bash|fish|powershell --install`) automatically completes live `DEC-*` IDs for `show`, `supersede`, `deprecate`, and `--by`, spec IDs for `--spec`/`--specs`, and repo paths for `--scope`/`--file`.

---

## 4. Retirement Without Deletion (`supersede` & `deprecate`)

In `spechatch`, **retiring a decision never deletes it**. The historical trail (*"we chose X, then moved to Y because Z"*) stays intact in Git and in `ROADMAP.md`, while retired decisions are immediately excluded from fresh AI agent prompts.

```bash
# Replace DEC-0001 with a newer decision DEC-0002
spechatch decisions supersede DEC-0001 --by DEC-0002

# Retire a decision whose subsystem was removed (no replacement needed)
spechatch decisions deprecate DEC-0003 --reason "Legacy XML webhook adapter removed"
```

### Why MCP Has Zero Decision-Mutation Tools

`spechatch mcp` deliberately exposes **read-only** `active_decisions` via `spechatch_context` and **never** exposes `add`, `supersede`, or `deprecate` over MCP. An AI agent cannot silently retire an architectural constraint behind your back — retirement is always a Git-tracked CLI change reviewed by a human.

---

## 5. Anti-Rot & Integrity Guardrails

| Check | Command | Severity | What It Catches |
| :--- | :--- | :--- | :--- |
| **Governed-file reminder** | `spechatch verify --staged` | Warning (non-blocking) | Staged diff touches a file matching an `active` decision's `scope:` — prints choice, rejected alternatives, and reason right before commit. |
| **Stale-scope detection** | `spechatch verify`, `spechatch doctor` | Warning (non-blocking) | An `active` decision's `scope:` glob matches **0 repository files** (e.g. after a refactor or deletion), catching zombie decisions automatically. |
| **Strict counter format** | `spechatch test`, `spechatch verify` | Error | Decision ID does not match `counters.decision` (e.g. legacy 3-digit `DEC-001` when `pad: 4` is configured). |
| **Duplicate & broken links** | `spechatch test`, `spechatch verify` | Error | Duplicate `DEC-*` ID across standalone/inline, unknown `specs:` ID, dangling `superseded_by`, or cyclic supersession chain. |

---

## 6. `ROADMAP.md` Ledger, Reports & Team Incubator Sync

### Automatic `ROADMAP.md` Ledger & Summary Reports

- **`spechatch roadmap sync`** (and MCP `spechatch_roadmap_sync`) deterministically appends a localized `## Architectural Decisions` table (`ID | Version | Date | Status | Choice | Rejected | Affected Specs | Scope`) with clickable relative links for all active decisions, plus a collapsible `<details>` block for superseded and deprecated decisions (omitted cleanly when a repo has 0 decisions).
- **`spechatch roadmap summarize`** surfaces decisions recorded inside the requested `--from`/`--to` date window or `--epic` across Markdown, HTML, JSON, and plain-text reports.
- **`spechatch status`** displays active decision counts and governed scopes right inside the morning cockpit.

### Optional Multi-Branch Incubator Sync & Webhooks

When `SPECHATCH_INCUBATOR_AUTO_SYNC=true` (or `--remote` is passed):

- **Atomic cross-branch IDs:** `spechatch decisions add` atomically allocates the next `DEC-0001` via the Incubator's `spec_counters` (`counter_name="decision"`), preventing merge-time ID collisions across parallel branches (with graceful local fallback + warning when offline, and strict `--local` opt-out).
- **Piggybacked sync (0 new MCP tools):** Decisions sync automatically during `decisions add|supersede|deprecate`, `spechatch sync`, and `spechatch roadmap sync` (skipped on `--local` and `--dry-run`).
- **Cross-branch MCP visibility:** `spechatch_context` merges remote-only active decisions from the Incubator so agents on one branch see newly recorded decisions from teammates immediately.
- **State-transition-only webhooks:** Subscribing a project webhook to `decision.*` (or `decision.created`, `decision.superseded`, `decision.deprecated`) sends Slack, Discord, Microsoft Teams, or JSON notifications **only** when a decision is created or changes status — repeated syncs emit zero duplicate alerts.
