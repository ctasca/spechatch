---
id: BS-0006
kind: brainstorm
title: Lessons Learned Memory (LL-*) for Git-First Retrospective Learning
status: draft
created: 2026-12-21 14:51
updated: 2026-12-21 14:52
tests:
  required: false
---

# BS-0006 — Lessons Learned Memory (LL-*) for Git-First Retrospective Learning

## 1. Problem

During real-world SDD work, human developers and AI coding agents repeatedly encounter subtle codebase gotchas, platform constraints, API contract quirks, and recurring bugs (e.g., MySQL `utf8mb4` unique-index key-length limits, non-obvious Pydantic field names like `payload_format`, or test helper signatures).

Today, SpecHatch has:
- **`DEC-*` (`specs/decisions/`):** Proactive architectural choices and rejected alternatives.
- **Rules (`.agents/rules/`):** Always-on, high-priority guardrails loaded into every agent prompt (which must remain compact to avoid context-window bloat).

Neither artifact is designed for **retrospective, file-scoped operational memory** captured when something breaks or triggers a bugfix/hotfix. Without a dedicated, scoped mechanism, teams either lose hard-won lessons between sessions or dump them into always-on rules that bloat every prompt.

## 2. Options Considered

1. **Option A — Lean v1 (`specs/lessons/LL-*.md` + `scope:` globs + `spechatch_context` + `spechatch search`):**
   - Standalone Markdown files under `specs/lessons/LL-0001-<slug>.md` (mirroring `specs/decisions/DEC-*`) with strict Pydantic frontmatter (`id`, `title`, `status: active|promoted|retired`, `severity`, `source_spec`, `scope`, `tags`) and structured sections (*What Happened*, *Root Cause*, *Prevention*, *Verification*).
   - Zero new MCP tools (stays within the 11-tool `full` / 5-tool `core` budget): surface top-N matching active lessons via `spechatch_context` (by `scope:` / `tags:` / query), `spechatch search`, and `spechatch verify --staged`/`--diff` (both just-in-time reminders and dead-scope anti-rot checks).
   - CLI lifecycle: `spechatch lessons add|list|show|retire|promote` (promoting recurring lessons into `.agents/rules/` or `DEC-*`), plus a bundled `spechatch-lessons` skill.
2. **Option B — Option A + Automatic `error_signature` Matching in `spechatch test run`:**
   - Adds an optional `error_signature` field (plain substring or regex, e.g., `Specified key was too long` or `unexpected keyword argument 'fetcher'`) to `LL-*` frontmatter.
   - When `spechatch test run` parses JUnit XML `<failure>`/`<error>` tracebacks, it matches failure messages against active `LL-*` `error_signature` patterns and prints matching past lessons directly under the failing test (*"Matched Lesson LL-0001: MySQL utf8mb4 index key length <= 512 chars — see specs/lessons/LL-0001-..."*).
3. **Option C — Phased Epic (Local `LL-*` in Child Spec 1 → Optional `error_signature` in Child Spec 2 → Incubator Cross-Branch / Cross-Project Sync in Child Spec 3):**
   - Ships lean, zero-LLM local `LL-*` first (Option A), adds optional `error_signature` JUnit matching second (Option B), and adds optional Incubator `lessons` table & RBAC REST API third.

## 3. Recommendation

Pursue **Option C (Phased Epic)** — starting with **Option A** as the fast, zero-bloat foundation, and keeping **Option B (`error_signature`)** as an optional frontmatter field + JUnit matcher once the core `LL-*` format is proven in daily use.

Key guardrails to preserve across all phases:
- **Zero-LLM & offline-first:** All indexing, matching, and surfacing are 100% deterministic.
- **No MCP tool bloat:** Surface through existing `spechatch_context` and `spechatch search`; no 12th MCP tool.
- **Anti-bloat & anti-rot:** Bounded top-N surfacing in `spechatch_context`, intentional capture (no auto-dumping typos), and `spechatch verify` checks for dead `scope:` globs.

## 4. Open Questions

- Should `error_signature` JUnit matching be included in v1 or deferred to a second child spec?
- Should `specs/ROADMAP.md` include a compact **Lessons Learned** summary section (similar to `DEC-*`), or keep `ROADMAP.md` focused on specs & decisions?
- Should `spechatch lessons promote LL-0001 --to rule` write directly to `.agents/rules/` (and run `spechatch rules sync`), or require human review first?
- Should Incubator sync support **org-wide lessons** (shared across projects, like Org Agent Packs) in addition to project-scoped lessons?
