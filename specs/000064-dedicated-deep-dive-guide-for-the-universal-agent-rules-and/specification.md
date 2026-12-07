---
id: '000064'
kind: spec
title: 'Dedicated Deep-Dive Guide for the Universal Agent Rules and Skills Compiler (docs/universal-agent-compiler.md)'
status: done
version: 0.61.1
authors:
- ctasca
created: '2026-12-07 08:03'
updated: '2026-12-07 08:26'
files:
  - docs/universal-agent-compiler.md
  - README.md
  - docs/ai-agents-and-mcp.md
tests:
  required: true
  files:
    - tests/test_readme_docs.py
---

# 000064 — Dedicated Deep-Dive Guide for the Universal Agent Rules and Skills Compiler (`docs/universal-agent-compiler.md`)

## 1. Intent & Problem

Epic `E-0003` (`000060`–`000063`) shipped the complete **Universal Agent Rules & Skills Compiler** (*"USB-C for AI agent rules & skills"*): opt-in `agents.compiler` configuration, Canonical IR (`CanonicalRule` / `CanonicalSkill`), 9 pluggable IDE target adapters, hybrid single-file compilation, deterministic multi-file skill copying, Layer 1 security gate, drift detection (`spechatch agents check` & `verify`), zero-clutter local-compile mode (`gitignore_targets: true` + `SPECHATCH_AGENT_TARGETS`), brownfield importer (`spechatch agents import`), and the Incubator Org Pack Registry (`spechatch agents push` / `pull` / `registry`).

Currently this entire subsystem is only summarized in a short section at the bottom of `docs/ai-agents-and-mcp.md`. Developers and teams adopting the compiler need a dedicated, authoritative deep-dive guide (`docs/universal-agent-compiler.md`) explaining the full architecture, frontmatter schema, per-IDE compilation matrix, team modes, security guarantees, brownfield migration, and multi-repo org-pack distribution — plus an automated doc integrity check in `tests/test_readme_docs.py` ensuring the guide stays linked from `README.md` and covers all 9 registered adapters in `ADAPTER_REGISTRY`.

## 2. Scope & Non-Goals

### In Scope
- **New Guide `docs/universal-agent-compiler.md`:**
  1. **Overview & Architecture Pipeline (Mermaid diagram):** Shows the 3 unified input tiers (bundled SDD packs, Tier 3 `.spechatch/packs/`, standalone `agents.compiler.source_dir`) → Canonical IR → Layer 1 Security Gate → 9 `TargetAdapter`s.
  2. **Opt-In Configuration (`agents.compiler.*`):** Explains explicit opt-in (`enabled: false` default for zero breaking changes), `source_dir`, `gitignore_targets`, and `security_gate`.
  3. **Canonical Frontmatter Specification:** Complete reference and examples for `CanonicalRule` (`name`, `kind`, `scope: always | glob | model | manual`, `globs`, `description`, `targets`, `priority`) and multi-file `CanonicalSkill` (`SKILL.md` + `scripts/`, `references/`, `assets/`).
  4. **9-IDE Adapter Compilation Matrix:** Exact file paths, frontmatter dialect, hybrid root-file strategy (`<!-- spechatch:start --> ... <!-- spechatch:end -->` preserving user prose), and deterministic copy vs. pointer fallback for all 9 targets (`antigravity`, `cursor`, `claude`, `codex`, `copilot`, `windsurf`, `cline`, `roo`, `continue`).
  5. **Two Team Distribution Modes:** Committed mode + drift guard (`spechatch agents check` & `spechatch verify`) vs. Zero-clutter local-compile mode (`gitignore_targets: true` + `SPECHATCH_AGENT_TARGETS` precedence).
  6. **Brownfield Migration Walkthrough (`spechatch agents import`):** `--from auto|<ide>`, `--dry-run`, `--force`, managed-file skipping, cross-IDE deduplication, with embedded `images/agents-import-dry-run.png` screenshot.
  7. **Multi-Repo Org Pack Registry (`spechatch agents push` / `pull` / `registry`):** RBAC roles, SHA-256 checksum verification, `.spechatch-source.json` provenance, and end-to-end publisher + consumer repo workflow.
  8. **Security Gate & Troubleshooting:** Explains Layer 1 secret, hidden-Unicode/bidi, and prompt-injection checks (both client-side and server-side) plus common error resolutions.
- **Navigation & Cross-Links (`README.md`, `docs/ai-agents-and-mcp.md`):**
  - Add `docs/universal-agent-compiler.md` to the Documentation Guides table in `README.md` (with PyPI-safe full GitHub URL) and link to it from Section 6 of `docs/ai-agents-and-mcp.md`.
- **Automated Drift Test (`tests/test_readme_docs.py`):**
  - Include `docs/universal-agent-compiler.md` in `expected_guides` (verifying file existence, PyPI-safe `README.md` link, and valid image references).
  - Add a test asserting that every target registered in `ADAPTER_REGISTRY` (all 9 IDEs) and every `AgentCompilerConfig` field is documented in `docs/universal-agent-compiler.md`.

### Out of Scope
- Modifying compiler runtime behavior or adding new IDE adapters.
- Editing the separate `spechatch-site` repository (can be synced afterward via `npm run sync-docs`).

## 3. Acceptance Criteria (EARS)

- [x] **AC-1:** **GIVEN** the repository documentation set, **WHEN** a reader opens `docs/universal-agent-compiler.md`, **THEN** it documents the full compiler architecture (with a Mermaid diagram), opt-in `agents.compiler` config, canonical rule/skill frontmatter, all 9 IDE target adapters, committed vs. local-compile (`gitignore_targets: true`) modes, `spechatch agents import`, `spechatch agents check`, `spechatch agents push`/`pull`/`registry`, and the Layer 1 security gate.
- [x] **AC-2:** **GIVEN** `README.md` and `docs/ai-agents-and-mcp.md`, **WHEN** a visitor browses the Documentation Guides table or Section 6 of `docs/ai-agents-and-mcp.md`, **THEN** both link directly to `docs/universal-agent-compiler.md` (using PyPI-safe GitHub blob URL in `README.md`).
- [x] **AC-3:** **GIVEN** `tests/test_readme_docs.py`, **WHEN** `make test` runs, **THEN** automated checks verify `docs/universal-agent-compiler.md` exists, is linked from `README.md`, has valid non-empty image links, and documents every target in `ADAPTER_REGISTRY` and every field of `AgentCompilerConfig`.
- [x] **AC-4:** **GIVEN** the completed documentation and tests, **WHEN** `make check` and `spechatch verify` run, **THEN** all checks pass with 0 issues.

## 4. Edge Cases, Empty States & Error Handling

- **PyPI link safety:** Links in `README.md` MUST use `https://github.com/ctasca/spechatch/blob/main/docs/universal-agent-compiler.md` so PyPI rendering never breaks; links inside `docs/universal-agent-compiler.md` use relative `images/...` paths compatible with both GitHub and `spechatch-site` `sync-docs`.
- **Mermaid syntax:** Uses only standard `flowchart LR` / `flowchart TD` with quoted labels containing special characters so GitHub and Starlight render cleanly.

## 5. Clarifications / Open Questions

None — all compiler features documented here are already implemented and tested in `000060`–`000063`.
