---
id: BS-0006
kind: brainstorm
title: Lessons Learned Memory (LL-*) for Git-First Retrospective Learning
status: done
created: 2026-12-21 14:51
updated: 2026-12-24 08:43
tests:
  required: false
promoted_to: E-0010
---
# BS-0006 — Lessons Learned Memory (LL-*) for Git-First Retrospective Learning

## 1. Problem

During real-world SDD work, human developers and AI coding agents repeatedly encounter subtle codebase gotchas, platform constraints, API contract quirks, and recurring bugs (e.g., MySQL `utf8mb4` unique-index key-length limits, MySQL `REPEATABLE READ` stale-read lease bugs, SSE publish-before-commit races, or non-obvious Pydantic field names).

Today, SpecHatch has:
- **`DEC-*` (`specs/decisions/`):** Proactive architectural choices and rejected alternatives.
- **Rules (`.agents/rules/`):** Always-on, high-priority guardrails loaded into every agent prompt (which must remain compact to avoid context-window bloat).

Neither artifact is designed for **retrospective, file-scoped operational memory** captured when something breaks or triggers a bugfix/hotfix. Without a dedicated, scoped mechanism, teams either lose hard-won lessons between sessions or dump them into always-on rules that bloat every prompt — preventing a true **self-improving engineering loop** (failure → root cause → scoped guardrail → automatic surfacing → rule/decision promotion).

## 2. Options Considered

1. **Option A — Lean v1 (`specs/lessons/LL-*.md` + `scope:` globs + `spechatch_context` + `spechatch search` + Live Board + Skills/Templates):**
   - Standalone Markdown files under `specs/lessons/LL-0001-<slug>.md` (mirroring `specs/decisions/DEC-*`) with strict Pydantic frontmatter (`id`, `title`, `status: active|promoted|retired`, `severity`, `source_spec`, `scope`, `tags`, optional `error_signature`) and structured sections (*What Happened*, *Root Cause*, *Prevention*, *Verification*).
   - **Zero new MCP tools** (stays strictly within the 11-tool `full` / 5-tool `core` budget): surface top-N matching active lessons via `spechatch_context(touched_files=...)`, `spechatch search`, and `spechatch verify --staged`/`--diff` (just-in-time reminders + dead-scope anti-rot checks).
   - **CLI lifecycle:** `spechatch lessons add|list|show|retire|promote` (promoting recurring lessons into `.agents/rules/` or `DEC-*`).
   - **Live Spec Board (`spechatch board --local` & Incubator Web UI):** Add a **Lessons** tab alongside `Board | Graph | Decisions` showing active/promoted/retired `LL-*` cards, severity badges, `scope:` globs, `source_spec` links, and filter/search.
   - **Bundled Skills, Rules & Generated `.md` Templates (all 5 locales: `en-US`, `it-IT`, `es-ES`, `fr-FR`, `de-DE`):**
     - New bundled **`spechatch-lessons`** skill (query, record, retire, promote `LL-*`).
     - Update **`spechatch-context`**, **`spechatch-triage`** (prompt to capture `LL-*` + `error_signature` when closing bugfixes/hotfixes), **`spechatch-review`** (surface scoped `LL-*` reminders during PR/diff review), and **`spechatch-driven-development`** (Phase 0 & Phase 5–6).
     - Add localized `LL-*` Markdown template in `src/spechatch/templates.py` (all 5 locales), `Lessons Directory` (`specs/lessons`) in `specs/constitution.md` (`constitution.py`) and consolidated agent instructions (`agent_compiler.py`), and optional `lessons_dir` in `spechatch.project.yml` (`config.py`).
2. **Option B — Option A + Automatic `error_signature` Matching in `spechatch test run`:**
   - Uses the optional `error_signature` field (plain substring or regex, e.g., `Specified key was too long` or `unexpected keyword argument`) in `LL-*` frontmatter.
   - When `spechatch test run` parses JUnit XML `<failure>`/`<error>` tracebacks, it matches failure messages against active `LL-*` `error_signature` patterns and prints matching past lessons directly under the failing test (*"Matched Lesson LL-0001: MySQL utf8mb4 index key length <= 512 chars — see specs/lessons/LL-0001-..."*), closing the self-improving failure-to-fix loop deterministically.
3. **Option C — Phased Epic (Child Spec 1: Local `LL-*` + Skills/Templates + Local Board → Child Spec 2: `error_signature` JUnit Matcher → Child Spec 3: Incubator Sync, Live Board SSE & Multi-Dev Concurrency):**
   - Ships lean, zero-LLM local `LL-*` + templates/skills + local board tab first (Option A), adds deterministic `error_signature` JUnit matching second (Option B), and adds optional Incubator `lessons` table, RBAC REST API, live SSE updates, and multi-developer concurrency coverage third.
   - **Multi-Developer Concurrency (`tests/test_concurrent_mcp_incubator_simulation.py`):** Extend the 5-dev concurrent simulation (SQLite, PostgreSQL 16, MySQL 8.4, MariaDB 11.4) to stress-test concurrent `LL-*` ID allocation, simultaneous lesson creation/updates/promotions without duplicate IDs or lost updates, `spechatch_context(touched_files=...)` read consistency, and Live Board SSE propagation for `lesson.*` events.

## 3. Recommendation

Pursue **Option C (Phased Epic)** — starting with **Option A** as the fast, zero-bloat local foundation, followed by **Option B (`error_signature`)** and **Option C (Incubator + Live Board SSE + multi-DB concurrency)**.

Key guardrails to preserve across all phases:
- **Zero-LLM & offline-first:** All indexing, `scope:` matching, and `error_signature` matching are 100% deterministic.
- **No MCP tool bloat:** Surface through existing `spechatch_context` and `spechatch search`; preserve 11 `full` / 5 `core` tools.
- **Anti-bloat & anti-rot:** Bounded top-N surfacing in `spechatch_context`, intentional capture (no auto-dumping typos), and `spechatch verify` checks for dead `scope:` globs.
- **5-Locale & Concurrency Parity:** Keep all bundled skills/templates synchronized across all 5 locales and cover Incubator `LL-*` concurrency across SQLite, PostgreSQL, MySQL, and MariaDB in `tests/test_concurrent_mcp_incubator_simulation.py`.

## 4. Open Questions

All open questions resolved:
- **`error_signature` JUnit matching:** **Keep in Child Spec 2** — ship lean `LL-*` core, 5-locale skills/templates, `ROADMAP.md` summary, and local board tab first in Child Spec 1, then add deterministic JUnit `error_signature` matching cleanly in Child Spec 2.
- **`specs/ROADMAP.md` section:** **Yes** — include a compact active **Lessons Learned (`LL-*`)** summary section mirroring `DEC-*`.
- **`spechatch lessons promote LL-0001 --to rule`:** **Require human confirmation** (or explicit `--yes` flag for non-interactive CLI) before writing to `.agents/rules/` and running `spechatch rules sync`.
- **Incubator org-wide lessons:** **Project-scoped in Child Spec 3**, with an optional org-wide scope/flag designed into the schema so cross-project org sharing can be enabled cleanly without breaking migrations.

> Promoted to `E-0010` ([specs/epics/E-0010-lessons-learned-memory-ll-for-git-first-retrospective-learni/EPIC.md](specs/epics/E-0010-lessons-learned-memory-ll-for-git-first-retrospective-learni/EPIC.md)) on 2026-12-24 08:43.
