---
id: LL-0001
title: Keep spechatch.project.yml in sync when adding ProjectConfig schema fields
status: active
severity: medium
source_spec: '000136'
scope:
- src/spechatch/config.py
- spechatch.project.yml
tags:
- config
- dogfooding
version: 0.124.0
created: 2026-12-24 10:23
updated: 2026-12-24 10:23
---

# LL-0001 — Keep spechatch.project.yml in sync when adding ProjectConfig schema fields

## 1. What Happened

New optional schema fields (paths.lessons_dir, counters.lesson, verify.invalidation_depth, verify.block_stale_done, verify.max_attempts, verify.stall_threshold) were added to ProjectConfig with backward-compatible defaults, leaving the repo's own spechatch.project.yml without those explicit keys.

## 2. Root Cause

Backward-compatible defaults in Pydantic models let all tests pass without reminding the implementer to update the repository's own spechatch.project.yml.

## 3. Prevention

Whenever adding or renaming any field in src/spechatch/config.py (PathsConfig, VerifyConfig, CounterConfig, etc.), explicitly add the new key to the repo root spechatch.project.yml alongside docs/project-config-reference.md.

## 4. Verification

Run spechatch config show and spechatch verify to confirm spechatch.project.yml validates cleanly with all new keys.
