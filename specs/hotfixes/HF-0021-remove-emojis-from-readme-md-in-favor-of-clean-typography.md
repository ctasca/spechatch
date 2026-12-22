---
id: HF-0021
kind: hotfix
title: Remove Emojis from README.md in Favor of Clean Typography
status: done
version: '0.107.2'
created: 2026-12-22 08:55
updated: '2026-12-22 08:55'
tests:
  required: true
  paths:
  - tests/test_readme_docs.py
---

# HF-0021 — Remove Emojis from README.md in Favor of Clean Typography

## 1. Incident Summary & Impact

`README.md` (displayed on both GitHub and PyPI) currently contains decorative Unicode emojis (`📁`, `⚙️`, `📜`, `🗺️`, `🧠`, `📝`, `📐`, `☑️`, `🚀`, `💡`, `🔍`, `🛡️`, `📦`, `🤖`) across the directory tree, "Built with SpecHatch" callout/table, and "Everyday Commands" table. These emojis give the repository landing page an AI-generated aesthetic, render inconsistently across platforms/fonts, and misalign the monospace directory tree.

## 2. Root Cause & Immediate Fix

Replace all decorative Unicode emojis in `README.md` with clean, timeless, GitHub- and PyPI-safe typography (following the style of `uv`, `Ruff`, and `FastAPI`):
- **Directory tree ("What Gets Created in Git"):** Pure ASCII/box-drawing tree (`your-repo/`, `spechatch.project.yml`, `specs/`, etc.) with clean vertical comment alignment and zero emojis.
- **"Built with SpecHatch" callout & table:** Plain bold callout (`> **SpecHatch is built end-to-end...**`) and crisp monospace path links (`[**specs/**](...)`, `[**specs/ROADMAP.md**](...)`) without leading emojis.
- **"90-Second Demo" & "Everyday Commands" callout/table:** Plain bold callout (`> **Hands-free with MCP:**`) and clean bold stage labels (`**Setup**`, `**Author**`, `**Explore**`, `**Verify**`, `**Ship**`, `**MCP**`) without emojis.
- **Regression guard:** Add an automated test in `tests/test_readme_docs.py` asserting that `README.md` contains zero decorative Unicode emojis and stays within the 320-line budget.

## 3. Verification & Regression Test

- [x] **AC-1:** **GIVEN** `README.md`, **WHEN** inspecting the directory tree, callouts, "Built with SpecHatch" table, and "Everyday Commands" table, **THEN** all decorative Unicode emojis are removed and replaced with clean, PyPI-safe Markdown typography while preserving all links, commands, badges, and the `<= 320` line limit.
- [x] **AC-2:** **GIVEN** `tests/test_readme_docs.py`, **WHEN** running `make test`, **THEN** a dedicated regression test asserts that `README.md` contains zero decorative Unicode emojis (covering Unicode pictographs, dingbats, transport/map symbols, and variation selector `U+FE0F`) and passes with 0 errors.
