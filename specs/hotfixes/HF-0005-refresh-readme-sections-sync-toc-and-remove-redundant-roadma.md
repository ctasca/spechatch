---
id: HF-0005
kind: hotfix
title: Refresh README sections, sync TOC, and remove redundant Roadmap section
status: done
version: 0.30.1
authors:
- ctasca
created: '2026-12-01 09:14'
updated: '2026-12-01 09:24'
files:
  - README.md
tests:
  required: true
  files:
    - tests/test_readme_docs.py
---

# HF-0005 — Refresh README sections, sync TOC, and remove redundant Roadmap section

## 1. Incident Summary & Impact

`README.md` carried a hand-maintained `## Roadmap` section that drifted behind `specs/ROADMAP.md`, and its overview/Core Features/Quickstart/TOC needed to reflect the latest shipped specs (`000027` shell autocompletion, `000028` `promote`, `000029` Tier 1/2 catalog, `000030` `doctor` & CLI auto-sync, `000031` Tier 3 custom/team packs).

## 2. Root Cause & Immediate Fix

- Removed the redundant `## Roadmap` section from `README.md` and linked directly to `specs/ROADMAP.md` as the single living source of truth.
- Added a dedicated `## Agent Skills & Rule Packs (3-Tier Catalog)` section and synchronized the Table of Contents, intro, Core Features (14 MCP tools, 3-tier packs, `doctor`, `promote`, autocompletion), Quickstart, and `Makefile` reference.

## 3. Verification & Regression Test

- [x] **AC-1:** `README.md` has no `## Roadmap` section, links to `specs/ROADMAP.md`, documents all shipped features through `000031`, and passes `tests/test_readme_docs.py`.
