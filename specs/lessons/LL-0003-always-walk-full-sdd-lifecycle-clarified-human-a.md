---
id: LL-0003
title: Always walk full SDD lifecycle (clarified, human approved, in_progress) for
  hotfixes and bugfixes
status: active
severity: high
source_spec: HF-0030
scope:
- specs/hotfixes/**
- specs/bugfixes/**
tags:
- workflow
- lifecycle
version: 0.134.1
created: 2026-12-26 13:44
updated: 2026-12-26 13:44
---

# LL-0003 — Always walk full SDD lifecycle (clarified, human approved, in_progress) for hotfixes and bugfixes

## 1. What Happened

On small 5-line hotfixes (HF-0029 and HF-0030), implementation started immediately after draft allocation and jumped straight to in_review, skipping clarified, human approval, and in_progress transitions.

## 2. Root Cause

Treating small hotfixes as an informal shortcut bypassed strict-mode phase checkpoints and skipped intermediate column transitions on the Live Spec Board.

## 3. Prevention

For every hotfix and bugfix, always run clarify -> pause for explicit human approval -> transition to approved -> transition to in_progress before editing source code, then transition to in_review and pause for human done approval.

## 4. Verification

Confirm status transitions appear in order (draft -> clarified -> approved -> in_progress -> in_review -> done) via spechatch transition / spechatch_spec_lifecycle before committing.
