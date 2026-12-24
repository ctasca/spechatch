# Harness Engineering in SpecHatch

> **Other guides:** [Methodology & Philosophy](./methodology-and-philosophy.md) · [Truth-Driven Lifecycle Engineering (TDLE)](./truth-driven-lifecycle-engineering.md) · [Architectural Decision Registry](./architectural-decisions.md) · [AI Agents & Native MCP](./ai-agents-and-mcp.md) · [Project Config Reference](./project-config-reference.md) · [CLI Reference](./cli-reference.md)

> *"Prompting gets an agent started. A deterministic harness keeps a team of agents accurate, bounded, and compounding over months."*

Introduced across **Epic `E-0010`** (`000132`–`000134`), **`000135`**, **`000136`**, and **`000137`** (`v0.121.0`–`v0.125.2`), SpecHatch's **Harness Engineering** layer upgrades Spec-Driven Development (SDD) from static prompt instructions into a closed-loop, deterministic engineering harness with **zero LLM calls**:

1. **Compounding Memory (`LL-*` Lessons Learned):** File-scoped retrospective lessons that auto-surface in `spechatch_context`, match JUnit test failures by `error_signature`, sync to the Incubator & Live Spec Board, and promote into `DEC-*` decisions or repo rules.
2. **Selective Upstream Invalidation (`needs_revalidation`):** Content-hash tracking on `depends_on:` edges so revising an upstream spec surgically flags only affected downstream specs instead of forcing a full-repo re-audit.
3. **Bounded Repair Loop, Stall Detection & Human Review Package:** Deterministic retry caps (`max_attempts`), identical-failure stall detection (`stall_threshold`), `needs_human` escalation, and a one-command review bundle (`spechatch understand <id> --review-package`).

```mermaid
flowchart LR
    CTX["1. Scoped Context<br/>spechatch_context<br/>Active DEC-* + Scoped LL-*"]
    IMPL["2. Agent Implements<br/>Bounded by specs & rules"]
    VERIFY["3. Verify & Test<br/>spechatch verify / test run<br/>JUnit error_signature -> LL-*"]
    LOOP{"4. Repair Loop<br/>accepted | repair_needed<br/>blocked | exhausted"}
    REV["5. Upstream Revise<br/>spechatch revise<br/>depends_on -> needs_revalidation"]
    HUMAN["6. Human Handoff<br/>spechatch understand --review-package<br/>spechatch lessons add / revalidate"]

    CTX --> IMPL --> VERIFY --> LOOP
    LOOP -- "repair_needed" --> IMPL
    LOOP -- "blocked / exhausted (needs_human)" --> HUMAN
    LOOP -- "accepted" --> REV
    REV -- "stale downstream specs" --> HUMAN
    HUMAN -- "new LL-* / revalidated hash" --> CTX
```

---

## 1. Pillar 1 — Retrospective Lessons Learned (`LL-*`) & Compounding Memory

*Implemented in Epic `E-0010`: `000132` (local core), `000133` (JUnit `error_signature` matching), `000134` (Incubator & Live Board sync).*

Architectural decisions (`DEC-*`) capture *deliberate design choices and rejected alternatives*. **Lessons Learned (`LL-*`)** capture *operational gotchas, recurring failure modes, and hard-won debugging insights* scoped to exact file paths so future agent sessions never repeat the same mistake.

### 1.1 Standalone Lesson Files (`specs/lessons/LL-*.md`)

Lessons live in Git under `paths.lessons_dir` (default: `specs/lessons/`) with strict Pydantic-validated YAML frontmatter:

```yaml
---
id: LL-0001
title: Keep spechatch.project.yml in sync when adding ProjectConfig fields
status: active                       # active | retired | promoted
severity: high                       # low | medium | high | critical
scope:
  - src/spechatch/config.py
  - spechatch.project.yml
error_signature: "ValidationError.*ProjectConfig"
source_spec: '000136'
tags:
  - config
  - dogfooding
promoted_to: null                    # Optional DEC-* ID or rule path after promotion
created: '2026-12-24 09:10'
updated: '2026-12-24 09:10'
---

## What Happened
Adding new fields to `VerifyConfig` without updating `spechatch.project.yml` left defaults implicit.

## Prevention / Rule of Thumb
Whenever a spec introduces new `ProjectConfig` keys, explicitly declare them in `spechatch.project.yml` and update `docs/project-config-reference.md`.
```

### 1.2 CLI Workflow (`spechatch lessons`)

```bash
# Capture a new retrospective lesson (auto-syncs to Incubator when auto_sync=true)
spechatch lessons add \
  --title "Avoid server_default on MySQL TEXT columns in Alembic migrations" \
  --severity high \
  --scope "src/spechatch/incubator/migrations/**" \
  --error-signature "BLOB, TEXT, GEOMETRY or JSON column.*can't have a default value" \
  --source-spec 000134 \
  --tags mysql,migrations

# List active lessons (filter by scope, severity, tag, or status)
spechatch lessons list
spechatch lessons list --scope "src/spechatch/incubator/**" --severity high --json

# Retire a lesson once the underlying pitfall is permanently eliminated
spechatch lessons retire LL-0001

# Promote a proven lesson into a formal DEC-* decision or permanent repo rule
spechatch lessons promote LL-0001 --to DEC-0002
```

### 1.3 Automatic JUnit `error_signature` Matching (`000133`)

When `spechatch test run` or the MCP tool `spechatch_test_run` executes your test suite and parses JUnit XML failures, SpecHatch automatically compares each failing test's message and stack trace (`JUnitCase.details`) against every active lesson's `error_signature` (regex or substring match):

- Matching lessons are returned directly under **`matched_lessons`** in CLI JSON output and MCP tool responses.
- Agents immediately receive the exact past fix for that failure signature without searching Git history or repeating failed debugging loops.

### 1.4 Context Injection, Incubator Sync & Live Spec Board (`000134`)

- **MCP `spechatch_context`:** Automatically returns `active_lessons` prioritized by file scope (`focus_paths`), alongside active `DEC-*` decisions.
- **Incubator Server:** Persists lessons in the `spechatch_lessons` table (Alembic migration `0014_lessons_ledger.py`, MySQL/MariaDB/PostgreSQL/SQLite safe) with RBAC (`developer+`) endpoints `GET/PUT/POST /api/spechatch/v1/projects/{slug}/lessons`, `IntegrityError` upsert retry, and post-commit `lesson.created` / `lesson.updated` SSE events.
- **Live Spec Board:** Dedicated **Lessons** tab with severity pills (`critical`, `high`, `medium`, `low`), search filtering, scope chips, and real-time SSE updates.
- **`specs/ROADMAP.md`:** Automatically includes a `## Lessons Learned` table synced by `spechatch roadmap sync`.

---

## 2. Pillar 2 — Selective Upstream Invalidation (`needs_revalidation`)

*Implemented in Spec `000135` (`v0.124.0`).*

In real repositories, specs depend on other specs via `depends_on:`. When an upstream spec changes post-merge (via `spechatch revise` or direct edits), downstream specs that were previously verified against the old upstream contract can silently drift — yet re-verifying every spec in the repository is slow and noisy.

SpecHatch solves this deterministically with **content-hash upstream invalidation**:

### 2.1 How `upstream_hashes` Works

Each spec's frontmatter can store a SHA-256 fingerprint map of its upstream prerequisites:

```yaml
depends_on:
  - '000132'
  - '000134'
upstream_hashes:
  '000132': sha256:9f86d081884c7d65...
  '000134': sha256:4b227777d4dd1fc6...
```

When `compute_upstream_invalidation()` runs (cycle-safe DFS/BFS over the `depends_on:` graph):
- It hashes each upstream spec's specification content and compares it against the downstream spec's recorded `upstream_hashes`.
- Any mismatch marks the downstream spec **`needs_revalidation`** (`stale`) with the exact list of changed upstream IDs.
- Controlled by two `verify:` settings in `spechatch.project.yml`:
  - `verify.invalidation_depth`: `direct` (default — immediate dependents only) or `transitive` (propagates down the full dependency chain).
  - `verify.block_stale_done`: `false` (default — emits a non-blocking warning) or `true` (hard-fails `spechatch verify` if a `done` spec has un-revalidated upstream changes).

### 2.2 Revalidating Downstream Specs (`spechatch revalidate`)

After reviewing or updating a flagged downstream spec to confirm compatibility with the revised upstream spec, re-snapshot its hashes:

```bash
# Revalidate a single downstream spec
spechatch revalidate 000136

# Revalidate all stale specs in the repository
spechatch revalidate --all

# Preview what would be revalidated without writing
spechatch revalidate --all --dry-run --json
```

### 2.3 Visibility Across CLI, MCP, Roadmap & Live Board

| Surface | What You See |
| :--- | :--- |
| **`spechatch verify`** | Emits `[upstream_stale]` findings naming the exact modified upstream spec ID(s). |
| **`spechatch_context`** | Surfaces `stale_specs` so agents know a dependency shifted before writing code. |
| **`specs/ROADMAP.md`** | Marks affected rows as stale in the generated roadmap table. |
| **Incubator & Live Board** | `spechatch revise` publishes a post-commit `spec.needs_revalidation` SSE event; affected cards display a **`stale`** chip and highlighted dependency edges in the Graph view. |

---

## 3. Pillar 3 — Bounded Repair Loop, Stall Detection & Human Review Package

*Implemented in Spec `000136` (`v0.125.0`).*

Autonomous coding agents frequently fall into expensive, unproductive repair loops — re-running the same failing verification check 10+ times with tiny edits while producing the exact same error signature.

SpecHatch introduces a **local, deterministic repair-loop state machine** (`src/spechatch/repair_loop.py`) plus a **one-command Human Review Package** for clean human handoffs.

### 3.1 Repair Loop Outcomes & Escalation

Every `spechatch verify --spec <id>` or `spechatch_verify(spec_id=...)` evaluation records an attempt in a gitignored per-spec ledger at `.spechatch/runs/<spec_id>.json` and computes a deterministic status:

| Status | Meaning | `needs_human` |
| :--- | :--- | :--- |
| **`accepted`** | Verification passed with 0 blocking findings. Attempt counter resets cleanly. | `false` |
| **`repair_needed`** | New or changing findings remain, and attempt count is below `max_attempts`. Agent may retry. | `false` |
| **`blocked`** | **Stall detected:** the exact same sorted finding-signature hash repeated `stall_threshold` consecutive times. | `true` |
| **`exhausted`** | Attempt count reached `max_attempts` without passing verification. | `true` |

When `needs_human: true` is raised:
- Both `spechatch_verify` and `spechatch_context` surface the escalation state (`repair_loop`) so the agent **stops looping** and escalates to a human.
- The Live Spec Board displays a **`needs_human`** badge on the affected spec card.

### 3.2 Global & Per-Spec Limits

Configure repository-wide defaults in `spechatch.project.yml`:

```yaml
verify:
  max_attempts: 5        # Maximum consecutive failed verify attempts before 'exhausted'
  stall_threshold: 2     # Consecutive identical finding-signature hashes before 'blocked'
```

Override limits for an individual high-complexity or high-risk spec in its frontmatter:

```yaml
limits:
  max_attempts: 3
  stall_threshold: 2
```

### 3.3 One-Command Human Review Package (`spechatch understand --review-package`)

When an agent reaches a human checkpoint (`approved`, `done`) or escalates with `needs_human: true`, reviewers don't need to dig across 6 files to understand what happened. Generate a single self-contained review bundle:

```bash
# Print Markdown review package to stdout
spechatch understand 000136 --review-package

# Emit machine-readable JSON (for PR comments, CI summaries, or dashboards)
spechatch understand 000136 --review-package --json

# Write the review package to a file
spechatch understand 000136 --review-package -o review-000136.md
```

The review package aggregates:
1. Spec intent, status, target version, and BDD Acceptance Criteria progress (`checked / total`).
2. Linked test targets and latest verification / repair-loop state (`status`, `attempts`, `needs_human`, last findings).
3. Upstream dependency health (`upstream_hashes` / `needs_revalidation`).
4. Relevant active `DEC-*` architectural decisions and scoped `LL-*` lessons learned.
5. Current Git branch and diff summary.

---

## 4. Complete `spechatch.project.yml` Configuration

All three pillars are configured declaratively in `spechatch.project.yml` (with safe defaults if omitted):

```yaml
paths:
  specs_dir: specs
  decisions_dir: specs/decisions
  lessons_dir: specs/lessons         # Pillar 1: LL-* storage directory

counters:
  lesson:
    counter: lesson
    prefix: LL-
    start: 1
    pad: 4                           # Produces LL-0001, LL-0002, ...
    step: 1

verify:
  live_spec_drift: false
  strict_scope: false
  lint_tests: true
  invalidation_depth: direct         # Pillar 2: direct | transitive
  block_stale_done: false            # Pillar 2: true hard-fails verify on stale 'done' specs
  max_attempts: 5                    # Pillar 3: repair loop retry cap
  stall_threshold: 2                 # Pillar 3: identical-finding stall threshold
```

---

## 5. Multi-Developer Concurrency & Dogfooding (`000137`, `DEC-0001`, `LL-0001`)

All three Harness Engineering pillars are dogfooded directly inside the `spechatch` repository and stress-tested under concurrent multi-developer load:

- **`DEC-0001`** ([`specs/decisions/DEC-0001-...md`](../specs/decisions/DEC-0001-require-multi-developer-concurrency-simulation-c.md)) mandates that every Incubator, MCP, and Live Board feature is covered in `tests/test_concurrent_mcp_incubator_simulation.py` across **SQLite, PostgreSQL, MySQL, and MariaDB** in CI — verifying concurrent `LL-*` upserts, JUnit `matched_lessons`, `revise` → `spec.needs_revalidation` SSE delivery, and `repair_loop` escalation under parallel sessions.
- **`LL-0001`** ([`specs/lessons/LL-0001-...md`](../specs/lessons/LL-0001-keep-spechatch-project-yml-in-sync-when-adding-p.md)) ensures `spechatch.project.yml` is always updated in lockstep whenever new `ProjectConfig` fields are introduced.

---

## Related Guides

- **[Architectural Decision Registry](./architectural-decisions.md)** — `DEC-*` decisions, rejected alternatives, and anti-rot guards
- **[Truth-Driven Lifecycle Engineering (TDLE)](./truth-driven-lifecycle-engineering.md)** — Anti-fake-green test linting and SHA-256 `spechatch attest` Truth Bundles
- **[AI Agents & Native MCP](./ai-agents-and-mcp.md)** — `spechatch_context`, `spechatch_verify`, `spechatch_test_run`, and bundled skills (`spechatch-lessons`, `spechatch-decisions`)
- **[Complete CLI Reference](./cli-reference.md)** — Full flag reference for `spechatch lessons`, `spechatch revalidate`, and `spechatch understand --review-package`
