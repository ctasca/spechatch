---
id: BS-0010
kind: brainstorm
title: Human-AI Agile Planning Poker Skill and Fibonacci Estimation
status: done
created: 2026-12-26 11:38
updated: 2026-12-26 11:46
tests:
  required: false
promoted_to: E-0011
---
# BS-0010 — Human-AI Agile Planning Poker Skill and Fibonacci Estimation

## 1. Problem

In AI-assisted Spec-Driven Development, time-based estimates ("2 hours", "3 days") are noisy and misleading, yet teams still need a fast, structured way to gauge **complexity, ambiguity, blast radius, and verification effort** before committing to implementing a spec or epic.

In classic Agile **Planning Poker** (`1, 2, 3, 5, 8, 13, 21, ?`), the real value is not the number itself — it is **surfacing hidden assumptions when two participants reveal different cards**. SpecHatch already holds all the objective signals needed for an AI agent to play an honest, evidence-backed Planning Poker round with a human (BDD `AC-*` counts, `tasks.md` breakdown, governed `DEC-*` decisions, file-scoped `LL-*` lessons, and historical delivery/friction data from `spechatch retro`), yet there is no interactive estimation skill or Fibonacci estimate field tying planning to retrospectives.

## 2. Options Considered

1. **Option A — Pure Bundled Skill (`spechatch-planning-poker`, Zero Schema Changes):**
   - Ship a 5-locale bundled skill (`spechatch-planning-poker`) that runs an interactive Fibonacci Planning Poker session between the AI agent and the human on any epic, spec, or task list:
     - Calibrates using 2–3 recently shipped specs as reference anchors (e.g., a `1`, a `3`, and an `8`).
     - Reads the target spec's `specification.md`, `plan.md`, `tasks.md`, `AC-*` count, governed `DEC-*` decisions, and matched `LL-*` lessons.
     - Uses an **anti-anchoring reveal**: the agent commits its reasoning internally, asks the human for their Fibonacci card (`1, 2, 3, 5, 8, 13, 21, ?`) first, then reveals its card + rationale.
     - On divergence (e.g., Human `2` vs. Agent `8`), debates hidden constraints or scope cuts; on consensus `>= 13`, recommends splitting the spec/epic into smaller atomic specs.
   - Records the agreed estimate in `metadata.estimate` or as a note in `tasks.md`.
   - **Pros:** Tiny footprint, zero schema/CLI changes.
   - **Cons:** Estimates are invisible to `spechatch retro`, `specs/ROADMAP.md`, and the Live Spec Board.

2. **Option B — Skill + First-Class `estimate` Frontmatter Field + CLI Helper (`spechatch estimate`):**
   - Everything in Option A, plus:
     - Optional `estimate: int | None` (Fibonacci complexity points) in `SpecFrontmatter` (`src/spechatch/specs.py`), with optional per-task `[3]` point tags in `tasks.md` that can roll up to the spec/epic.
     - Lightweight offline-first CLI helper (e.g., `spechatch estimate <id> <points>` or `spechatch estimate --calibrate`) to persist estimates cleanly and sync `specs/ROADMAP.md` / Incubator without hand-editing frontmatter.
     - Zero new MCP tools (preserves the `11 full / 5 core` MCP budget).

3. **Option C — Full Loop Integration (Option B + `spechatch retro` Calibration + Live Spec Board Badges):**
   - Everything in Option B, plus:
     - **`spechatch retro` velocity & calibration:** Report total points delivered per sprint/release/epic and correlate estimated points against actual friction (repair-loop attempts, stalls, post-merge `Change Delta` revisions, and defect rates) — e.g., *"5-point specs averaged 1.1 attempts; 13-point specs stalled 50% of the time."*
     - **Live Spec Board (`--local` & Incubator):** Display a compact Fibonacci badge (`5 pts`) on Kanban cards and sum child points on Epic cards.
     - **Multi-dev concurrency (`DEC-0001`):** Cover Incubator `estimate` sync and board rendering in `tests/test_concurrent_mcp_incubator_simulation.py` when Incubator persistence is added.

## 3. Recommendation

Pursue **Option C in two clean phases**:
- **Phase 1 (Local-first):** First-class optional `estimate` field in `SpecFrontmatter`, offline-first `spechatch estimate` CLI helper (for persistence + calibration anchors from shipped specs), and the 5-locale bundled `spechatch-planning-poker` skill (remembering `LL-0002` to whitelist it in `.gitignore`!).
- **Phase 2 (Retro + Live Board Loop):** Surface Fibonacci point badges and Epic point roll-ups on the Live Spec Board (`--local` & Incubator) and add velocity + estimate-vs-friction calibration metrics to `spechatch retro`.

## 4. Open Questions

All open questions resolved:
- **Skill name & tier:** `spechatch-planning-poker` as a **`methodology` (optional)** skill in `SKILL_CATALOG` (all 5 locales, installable via `spechatch skills add spechatch-planning-poker`, dogfooded in `spechatch.project.yml` and whitelisted in `.gitignore` per `LL-0002`).
- **Estimation granularity:** Support **both** spec-level `estimate:` in YAML frontmatter and optional per-task Fibonacci points in `tasks.md` that roll up cleanly to the spec and parent epic.
- **Allowed card deck:** Strict Fibonacci (`1, 2, 3, 5, 8, 13, 21`) plus `?` (needs clarification) and an explicit split recommendation at `>= 13`.
- **Blind reveal mechanics:** Simple anti-anchoring blind reveal — the agent analyzes the spec/tasks/decisions/lessons, asks the human for their Fibonacci card first, then reveals its own card and rationale so divergences spark discussion.
- **Roadmap & Live Board visibility:** Surface estimates in **both** `specs/ROADMAP.md` (optional `Points` column rendered only when at least one spec has an estimate) and the Live Spec Board (compact point pill on Kanban cards + summed child points on Epic cards), plus velocity & estimate-vs-friction calibration in `spechatch retro`.

Ready to promote to a `spec` (or `epic` with Phase 1 + Phase 2 child specs) whenever approved.

> Promoted to `E-0011` ([specs/epics/E-0011-human-ai-agile-planning-poker-skill-and-fibonacci-estimation/EPIC.md](specs/epics/E-0011-human-ai-agile-planning-poker-skill-and-fibonacci-estimation/EPIC.md)) on 2026-12-26 11:46.
