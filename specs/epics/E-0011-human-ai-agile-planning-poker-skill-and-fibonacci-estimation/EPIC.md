---
id: E-0011
kind: epic
title: Human-AI Agile Planning Poker Skill and Fibonacci Estimation
status: done
created: 2026-12-26 11:46
updated: '2026-12-26 13:02'
tests:
  required: true
  paths:
    - tests/test_estimate.py
    - tests/test_retro.py
    - tests/test_incubator_migrations.py
    - tests/test_concurrent_mcp_incubator_simulation.py
promoted_from: BS-0010
---
# E-0011 — Human-AI Agile Planning Poker Skill and Fibonacci Estimation

## 1. Goal

Introduce interactive, evidence-grounded Human + AI Agile Planning Poker (`1, 2, 3, 5, 8, 13, 21, ?`) and first-class Fibonacci complexity estimation across SpecHatch's local CLI, `ROADMAP.md`, `spechatch retro`, and Live Spec Board — surfacing hidden assumptions before implementation and closing the calibration loop after delivery.

## 2. Scope & Non-Goals

### In Scope
- **Phase 1 (`000145` — Local-First Core & Skill):**
  - Optional `estimate: int | None` (strict Fibonacci `1, 2, 3, 5, 8, 13, 21`) in `SpecFrontmatter` plus optional per-task Fibonacci tags in `tasks.md` (`[3]`) that roll up to spec and epic totals.
  - Offline-first `spechatch estimate` CLI helper (`set`, `show`, `calibrate`, `rollup`) with zero LLM calls and zero new MCP tools.
  - Optional `Points` column in `specs/ROADMAP.md` (rendered only when at least one spec has an estimate) and Epic total point roll-up.
  - Bundled 5-locale `methodology` (optional) skill `spechatch-planning-poker` (installable via `spechatch skills add spechatch-planning-poker`, dogfooded in `spechatch.project.yml` and whitelisted in `.gitignore` per `LL-0002`).
- **Phase 2 (`000146` — Retro Calibration, Live Board & Incubator Sync):**
  - Velocity & estimate-vs-friction calibration in `spechatch retro` (points delivered, average repair-loop attempts/stalls/revisions per point tier).
  - Compact Fibonacci point badges (`5 pts`) on Live Spec Board (`--local` & Incubator) Kanban cards and summed child points on Epic cards.
  - Incubator DB schema/migration, sync/upsert, SSE event propagation, and multi-DB concurrency tests (`DEC-0001`).

### Out of Scope
- Time-based estimation (hours/days) or T-shirt sizes in v1 (strict Fibonacci complexity deck only).
- Adding new MCP tools (strictly preserves the `11 full / 5 core` MCP tool budget).

## 3. Shared Architecture & Contracts

- **Allowed Fibonacci Deck:** `(1, 2, 3, 5, 8, 13, 21)` — strictly validated by Pydantic in `SpecFrontmatter` and `spechatch estimate`.
- **Task Roll-Up Convention:** Optional `[N]` point marker on `- [ ] **T1 — ...** [3]` lines in `tasks.md` sums deterministically; explicit spec frontmatter `estimate:` takes precedence or can be synced from tasks via `spechatch estimate rollup <id>`.
- **Epic Roll-Up:** Epics aggregate child spec estimates automatically when displaying `ROADMAP.md`, `spechatch retro`, and Live Spec Board cards.
- **Zero MCP Surface Bloat:** Estimates are exposed as optional fields inside existing `spechatch_context` / board payloads without adding new MCP tools.

## 4. Integration Acceptance Criteria

- [x] **AC-1:** **GIVEN** child specs `000145` and `000146` are completed, **WHEN** a user runs a Planning Poker session with `spechatch-planning-poker` and records Fibonacci estimates via `spechatch estimate`, **THEN** `specs/ROADMAP.md`, `spechatch retro`, and the Live Spec Board (`--local` and Incubator) all display consistent spec estimates and epic point roll-ups.
- [x] **AC-2:** **GIVEN** multiple developers/agents concurrently sync estimated specs to Incubator across SQLite, PostgreSQL, MySQL, and MariaDB, **WHEN** `tests/test_concurrent_mcp_incubator_simulation.py` executes (`DEC-0001`), **THEN** estimates persist and broadcast over SSE with zero race conditions or stale reads.

## Child Specs

1. `000145` (`v0.133.0`) — Fibonacci Spec and Task Estimation CLI, ROADMAP Points, and Planning Poker Skill
2. `000146` (`v0.134.0`, depends on `000145`) — Retro Velocity Calibration, Live Spec Board Point Badges, and Incubator Estimate Sync

## Origin

> Promoted from `BS-0010` ([specs/brainstorms/BS-0010-human-ai-agile-planning-poker-skill-and-fibonacci-estimation.md](specs/brainstorms/BS-0010-human-ai-agile-planning-poker-skill-and-fibonacci-estimation.md)) on 2026-12-26 11:46.
