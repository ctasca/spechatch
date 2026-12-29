---
id: BS-0015
kind: brainstorm
title: Spec Context and Token-Budget Estimator (spechatch context --budget)
status: draft
created: 2026-12-29 10:39
updated: 2026-12-29 10:39
tests:
  required: false
---

# BS-0015 — Spec Context and Token-Budget Estimator (`spechatch context --budget`)

## 1. Problem

When sizing a spec before launching an AI coding agent, developers and agents currently rely on qualitative judgment (or Fibonacci complexity points in `/spechatch-planning-poker`) without knowing the **actual static context footprint** the agent will need to load:
- `specs/constitution.md`
- The spec folder (`specification.md`, `plan.md`, `tasks.md`)
- Governed source files matched by the spec's `scope:` globs
- Linked test files (`tests.paths`)
- Matching active Architectural Decisions (`DEC-*`) and Lessons Learned (`LL-*`)

A spec whose `scope:` pulls in 45k tokens of source code + tests before the agent writes a single line is a concrete, objective warning sign for context rot and wasted turns — even if the spec description itself looks short.

## 2. Options Considered

1. **Option A — Zero-Dependency Deterministic Context Budget CLI (`spechatch context <id> --budget` / `--json`) (Recommended):**
   - Compute a fast, 100% offline, deterministic token estimate using a transparent heuristic (`ceil(len(text) / 4)` — no `tiktoken` or external runtime dependency, preserving core CLI's zero-extra constraint).
   - Break down the footprint by category:
     - Constitution (`specs/constitution.md`)
     - Spec artifacts (`specification.md`, `plan.md`, `tasks.md`)
     - Scoped source files (`scope:` globs, with file count + top largest files)
     - Linked test files (`tests.paths`)
     - Matching `DEC-*` decisions & `LL-*` lessons
   - Compare total estimated tokens against configurable thresholds (e.g., `green <= 16k`, `warn 16k..40k`, `split_recommended > 40k`, or user-specified `--window 128000` showing `% of context window`).
   - Surface in `/spechatch-planning-poker` (Phase 1 context check) so the agent cites hard numbers (`~14.2k tokens across 6 files`) during the blind-reveal debate and backs up `13+` split recommendations with objective data.
   - Support `--json` so CI, MCP (`spechatch_context`), or custom scripts can consume the breakdown cleanly without adding any new MCP tool (preserving the 11-tool / 5-tool MCP surface budget).

2. **Option B — Exact Model Tokenizer via Optional Extra (`tiktoken` / `transformers`):**
   - Use model-specific BPE tokenizers.
   - *Rejected for core:* Adds heavy native/Rust dependencies and network-fetched BPE vocab files that break offline-first core CLI guarantees; a `chars / 4` estimate is within ~10–15% across Claude/GPT/Gemini and is completely deterministic offline.

3. **Option C — Standalone `spechatch budget` Top-Level Command:**
   - Add a brand-new top-level command.
   - *Trade-off:* Expands CLI surface unnecessarily when `context` (or `estimate --budget`) is already the natural home for pre-implementation context inspection.

## 3. Recommendation

Pursue **Option A**:
- Keep core CLI 100% zero-dependency and offline-first (`chars / 4` heuristic, clearly labeled as an estimate `~14.2k tokens`).
- Integrate directly with `scope:` globs, `tests.paths`, `DEC-*`, and `LL-*` — rewarding teams that write accurate `scope:` lists with immediate pre-flight visibility.
- Wire into `/spechatch-planning-poker` so Planning Poker debates combine human intuition, historical `spechatch estimate calibrate` anchors, and actual static token footprint.

## 4. Open Questions

- Where should the flag live: `spechatch context <id> --budget` (new lightweight CLI command mirroring `spechatch_context` MCP), or `spechatch estimate <id> --budget` (or `spechatch inspect <id> --budget`)?
- What should the default warning/split thresholds be (e.g., `warn >= 20k` tokens, `high/split >= 50k` tokens), and should they be configurable under `spechatch.project.yml`?
- When a spec has no `scope:` globs yet (e.g. early `draft`), should the estimator report the spec + constitution + global docs footprint and explicitly note `scope: unset (source files not counted)`?
- Should we also show the **top 3–5 largest files** in `scope:` so developers can immediately spot a monolithic file (like `cli.py`) driving up context cost?
