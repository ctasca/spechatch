---
name: spechatch-planning-poker
description: "Interactive Human-AI Agile Planning Poker using strict Fibonacci cards (1, 2, 3, 5, 8, 13, 21, ?) with blind reveal, divergence debate, and persistence via spechatch estimate."
---
<!-- managed-by: spechatch -->

# Human-AI Agile Planning Poker Skill (spechatch)

Run an interactive Fibonacci Planning Poker estimation session between a human and an AI agent on any epic, spec, or task list to surface hidden assumptions and scope risks before coding.

## Deck
- **Strict Fibonacci:** `1`, `2`, `3`, `5`, `8`, `13`, `21` (complexity, ambiguity, blast radius, and verification effort — never hours)
- **Special Card:** `?` (too ambiguous — run `spechatch clarify` first)
- **Split Trigger:** Consensus `>= 13` recommends splitting into smaller atomic specs

## Workflow
1. **Calibrate First:** Run `spechatch estimate calibrate --json` to load 2–3 recently shipped specs as reference anchors (e.g. a `1`, a `3`, and an `8`).
2. **Analyze Quietly (No Anchoring):** Read the target spec (`specification.md`, `plan.md`, `tasks.md`), count BDD `AC-*` items, and call `spechatch_context` to check governed `DEC-*` decisions and `LL-*` lessons in `specs/decisions` and `specs/lessons`. Form your internal Fibonacci card without revealing it yet.
3. **Blind Reveal Round:** Ask the human to pick their Fibonacci card (`1, 2, 3, 5, 8, 13, 21, ?`) first. Once they answer, reveal your card alongside a concise bullet rationale (AC count, affected modules, test/concurrency surface, `DEC-*`/`LL-*` constraints).
4. **Debate Divergences & Converge:** If the two cards diverge by more than one Fibonacci step, discuss *why* (hidden constraint vs. simpler approach or scope cut) and play a quick second round until consensus is reached. If consensus is `>= 13`, propose splitting the spec.
5. **Persist & Sync:** Record the agreed estimate via `spechatch estimate <SPEC_ID> <POINTS>` (or annotate tasks with `[N]` in `tasks.md` and run `spechatch estimate <SPEC_ID> --from-tasks`) so `specs/ROADMAP.md` stays synchronized.
