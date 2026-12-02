---
id: BS-0001
kind: brainstorm
title: Out-of-the-Box Optional Skills and Rules Strategy
status: done
authors:
- ctasca
created: 2026-11-30 14:50
updated: 2026-11-30 15:22
tests:
  required: false
promoted_to: 000029
---
# BS-0001 — Out-of-the-Box Optional Skills and Rules Strategy

## 1. Problem & Opportunity

Today `spechatch` ships 3 SDD workflow skills (`spechatch-driven-development`, `spechatch-context`, `spechatch-sync-cursor`) and 4 rule packs (`spechatch-core`, `gitflow`, `quality-gate`, `release`) via `spechatch agents sync` across Antigravity, Cursor, Claude Code, and Codex.

When a developer adopts `spechatch` in a new or existing repo, they often end up hand-authoring the same recurring AI agent guardrails (e.g., structured code reviews, bug triage, TDD discipline, security hygiene, `uv`-only Python rules, migration safety). Providing a curated catalog of **opt-in** skills and rule packs out of the box could make `spechatch init --scan` dramatically more valuable on day one — *provided* it does not bloat core maintenance or ship stale framework opinions.

## 2. Options Considered

### Option A — Generic & Methodology-Only Packs
Ship exclusively language-agnostic engineering workflows and discipline packs (e.g., `code-review`, `debugging-triage`, `tdd-first`, `security-hygiene`, `conventional-commits`, `api-contract-design`).

- **Pros:** Zero framework churn; applies to every repository regardless of stack; minimal maintenance burden; aligns directly with `spechatch`'s language-agnostic SDD philosophy.
- **Cons:** Leaves obvious ecosystem friction unsolved (e.g., agents running raw `python`/`pytest` instead of `uv run`, or editing applied SQL migrations).

### Option B — Deep Language & Framework-Specific Packs
Ship comprehensive packs for major frameworks (`fastapi`, `django`, `react-tanstack-redux`, `nextjs`, `rails`, `spring-boot`, etc.).

- **Pros:** High immediate appeal for teams using those exact stacks.
- **Cons:** Severe maintenance drag — frameworks evolve rapidly (React 19, Next.js App Router, Pydantic v2, Tailwind v4), causing bundled rules to go stale and contradict current best practices; invites endless PRs for niche stacks; risks turning `spechatch` into a prompt-template registry instead of an SDD engine.

### Option C — Layered Hybrid Strategy (Recommended)
Combine **timeless methodology packs** in core, **thin tooling-invariant language packs** suggested by `spechatch init --scan`, and **extensible custom/org pack sources** for opinionated framework rules:

1. **Tier 1 — Methodology & Engineering Discipline (Core, Opt-in):**
   - *Skills:*
     - `spechatch-code-review` — Spec-to-diff review checklist (correctness, edge cases, contract drift, test coverage).
     - `spechatch-bug-triage` — Reproduce → isolate root cause → failing regression test → `bugfix` spec → fix.
     - `spechatch-safe-refactor` — Characterization tests first, small verifiable steps, zero behavior drift.
     - `spechatch-security-review` — Authz/authn, secret handling, injection, dependency hygiene checklist.
   - *Rule Packs:*
     - `conventional-commits` — Commit message format & atomic commit discipline.
     - `tdd-first` — Write failing tests before implementation; no skipping or weakening assertions.
     - `security-hygiene` — Never commit secrets, validate untrusted input, parameterized queries, least privilege.
     - `sql-migrations` — Forward-only/reversible migrations, never mutate already-applied migrations.
     - `docs-sync` — Keep `README.md`, `.env.example`, and API contracts in sync with behavior changes.

2. **Tier 2 — Thin Language/Tooling Invariant Packs (Core, Opt-in, Suggested by `--scan`):**
   Focus strictly on **durable tooling invariants** rather than fast-changing framework APIs:
   - `python-uv` — Always `uv run` / `uv add`, typed code, `pyproject.toml` as source of truth.
   - `typescript-strict` — Strict TS (`noImplicitAny`), lockfile discipline, no silent type casts.
   - `go-standard` — `gofmt`, `go vet`, table-driven tests, explicit error wrapping.
   - `rust-cargo` — `cargo fmt`, `cargo clippy`, prefer `Result` over `.unwrap()` in library code.

3. **Tier 3 — External / Team-Owned Pack Registry (Future Extension):**
   Allow `spechatch.project.yml` to declare local (`.spechatch/packs/`) or Git/URL pack sources so teams maintain their own opinionated framework rules (e.g., `react-tanstack-redux`, `fastapi-sqlmodel`) while `spechatch agents sync` renders and mirrors them uniformly to Antigravity, Cursor, Claude Code, and Codex.

## 3. Recommendation

Adopt **Option C (Layered Hybrid)** in two incremental phases:

1. **Phase A (High ROI, Low Maintenance):** Add a discoverable catalog & toggle CLI (`spechatch agents catalog`, `spechatch agents add/remove <pack>`) plus **Tier 1 methodology packs** and **3–4 thin Tier 2 tooling packs** (`python-uv`, `typescript-strict`, `go-standard`, `rust-cargo`). Support **both** onboarding modes in `spechatch init --scan`:
   - **Default (`spechatch init --scan`):** Non-intrusive — prints detected Tier 2 packs as suggested opt-ins without enabling them automatically.
   - **Auto-enable (`spechatch init --scan --auto-packs`):** Automatically adds all detected Tier 2 packs directly into `agents.rule_packs` in `spechatch.project.yml` (plus optional `--packs a,b` for explicit selection).
2. **Phase B (Extensibility):** Support team-owned pack directories/sources in `spechatch.project.yml` so framework-specific opinions live close to the teams that use them rather than inside `spechatch` core.

## 4. Open Questions

- *(Resolved)* `spechatch init --scan` will support **both** modes: suggest-only by default, and auto-enable via `--auto-packs` (or explicit `--packs <list>`).
- *(Resolved)* Introduce `spechatch agents catalog`, `spechatch agents add <name>`, and `spechatch agents remove <name>` (updating `spechatch.project.yml` automatically and optionally syncing immediately) so developers don't have to edit YAML by hand.
- *(Resolved)* Localize Tier 1/2 skills and rules via the existing BCP 47 `locales/` catalog (`en-US`, `es-ES`, `it-IT`, `fr-FR`, `de-DE`), while keeping YAML frontmatter keys/triggers (`trigger:`, `description:`, `<!-- managed-by: spechatch -->`) canonical English.
- *(Resolved in `BUG-0004`)* `spechatch.project.yml` defaults now set `prefix: "BS-"` (`pad: 4`) for `brainstorm` and `prefix: "NTH-"` (`pad: 4`) for `nice-to-have` so they never collide with `global` IDs.

> Promoted to `000029` ([specs/000029-out-of-the-box-optional-skills-and-rules-strategy/specification.md](specs/000029-out-of-the-box-optional-skills-and-rules-strategy/specification.md)) on 2026-11-30 15:22.
