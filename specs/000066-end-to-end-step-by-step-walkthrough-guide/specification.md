---
id: '000066'
kind: spec
title: End-to-end step-by-step walkthrough guide
status: done
version: 0.62.1
authors:
- ctasca
created: '2026-12-07 11:41'
updated: '2026-12-07 11:57'
files:
  - docs/step-by-step-guide.md
  - README.md
  - docs/getting-started.md
tests:
  required: true
  files:
    - tests/test_readme_docs.py
---

# 000066 — End-to-End Step-by-Step Walkthrough Guide

## 1. Problem Statement

`spechatch` has thorough reference documentation (`cli-reference.md`, `project-config-reference.md`, `universal-agent-compiler.md`, `ai-agents-and-mcp.md`), plus a brief install page (`getting-started.md`). However, first-time users lack a single, linear, realistic walkthrough that takes them from an empty or existing repository all the way through specifying, clarifying, implementing with an AI agent, verifying drift/security, and shipping a versioned feature using modern `spechatch` commands (including `spechatch config`, the 9-IDE Universal Agent Compiler, the 19-tool MCP server, and `spechatch serve --auth`).

## 2. Scope & Structure

Create `docs/step-by-step-guide.md` structured around a concrete running example (**"Add API Rate Limiting"**) across 8 progressive stages:

1. **Stage 1 — Install, Shell Autocompletion & Bootstrap the Repository** (`uv tool install`, cross-platform shell autocompletion setup for **macOS** (`zsh`/`bash`/`fish`), **Linux** (`bash`/`zsh`/`fish`), and **Windows** (`powershell`) via `spechatch completion <shell> --install` + `spechatch man --install`, `spechatch init --scan`, `spechatch constitute --scan`, `spechatch create blueprint` — explaining what an architecture blueprint is, why it matters before splitting into epics/specs, template override precedence `--template` > `.spechatch/templates/blueprint.md` > built-in localized template, and `{{name}}`/`{{slug}}`/`{{project}}`/`{{date}}` tokens — plus `spechatch doctor --skip-remote`).
2. **Stage 2 — Configure Safely via CLI** (`spechatch config set`, `add`, `show`, `validate` — zero manual YAML editing).
3. **Stage 3 — Install Core SpecHatch Skills & Rules, Compile to Your IDEs & Connect MCP** (explaining explicitly how to inspect available bundled SDD skills/rules with `spechatch agents list`, enable core packs like `spechatch-core` / `acceptance-criteria` / `gitflow` via `spechatch config add agents.rule_packs ...` or `spechatch init --scan --auto-packs`, optionally add custom project rules under `.spechatch/agents/rules/`, install & compile everything into your IDE(s) with `spechatch agents sync` — or `spechatch skills sync` / `spechatch rules sync` — and wire the 19-tool MCP server via `spechatch mcp`).
4. **Stage 4 — Author Your First Spec** (branching off `develop`, `spechatch new spec`, writing GIVEN/WHEN/THEN Acceptance Criteria, `plan.md`, and `tasks.md`).
5. **Stage 5 — Clarify & Approve (Human Checkpoint)** (`spechatch clarify`, `spechatch resolve`, `spechatch inspect`, transitioning `draft → clarified → approved`).
6. **Stage 6 — Implement with an AI Agent & Track Progress** (MCP `spechatch_context`, atomic task execution, `spechatch step`).
7. **Stage 7 — Verify Drift, Tests & Security Gates** (`spechatch install-hooks`, `spechatch verify --staged`, `spechatch security audit`, `spechatch test run`).
8. **Stage 8 — Ship & Scale to a Team** (marking `done`, `spechatch version bump`, `spechatch roadmap sync`, `spechatch changelog`, plus pointers to `spechatch ci init` and `spechatch serve --auth`).

Also:
- Include a top-level Mermaid flowchart illustrating the 8-stage loop.
- Include "Why this matters" rationale and "Common Pitfalls" callouts at key decision points.
- Link `docs/step-by-step-guide.md` prominently from `README.md` and `docs/getting-started.md`.
- Add an automated test in `tests/test_readme_docs.py` asserting `docs/step-by-step-guide.md` exists, is linked from `README.md`, and covers the core lifecycle commands.

## 3. Acceptance Criteria

- [x] **AC-1:** **GIVEN** `docs/step-by-step-guide.md`, **WHEN** a reader follows the guide from top to bottom, **THEN** all 8 stages are present with a Mermaid workflow diagram, concrete running example, exact CLI commands, and practical decision/pitfall notes.
- [x] **AC-2:** **GIVEN** the commands documented in `docs/step-by-step-guide.md`, **WHEN** verified against the current `spechatch` CLI (`v0.62+`), **THEN** it uses current canonical commands including `spechatch completion` (macOS/Linux/Windows), `spechatch create blueprint` (with template override & placeholder docs), `spechatch config`, `spechatch agents list` & `spechatch agents sync` (installing core SpecHatch SDD skills/rules), `spechatch clarify`, `spechatch inspect`, `spechatch step`, `spechatch verify`, `spechatch test run`, `spechatch version bump`, `spechatch roadmap sync`, `spechatch changelog`, and `spechatch serve --auth`.
- [x] **AC-3:** **GIVEN** `README.md` and `docs/getting-started.md`, **WHEN** inspected, **THEN** both link directly to `docs/step-by-step-guide.md`.
- [x] **AC-4:** **GIVEN** `tests/test_readme_docs.py`, **WHEN** `make check` and `spechatch verify` run, **THEN** an automated test verifies `docs/step-by-step-guide.md` coverage and README linkage, and all checks pass with 0 issues.

## 4. Out of Scope

- Deep-dive Incubator Docker/Cloudflare deployment instructions (tracked separately as item #5).
- Exhaustive flag-by-flag CLI reference (already auto-generated in `docs/cli-reference.md`).
