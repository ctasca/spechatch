---
id: '000022'
kind: spec
title: Trim Secret Values on Write
status: done
version: 0.21.1
authors:
- ctasca
created: '2026-11-30 12:09'
updated: '2026-11-30 12:28'
files:
  - src/spechatch/secrets.py
tests:
  required: true
  files:
    - tests/test_secrets.py
---

# 000022 — Trim Secret Values on Write

## 1. Intent & Problem

When developers paste API keys (`shk_...`) or database URLs (`SPECHATCH_DATABASE_URL`) into `spechatch secret put` or `spechatch secret edit` (either via CLI argument or interactive `getpass` prompt), accidental leading or trailing whitespace/newlines (e.g., `"  shk_abc123 \n"`) are currently written verbatim into `~/.config/spechatch/.env` or `.spechatch/.env`. This causes hard-to-diagnose `401 Unauthorized` responses or broken database connections.

This specification delivers Phase 5d from `spechatch-incubator-blueprint.md`: automatically trimming leading and trailing whitespace (spaces, tabs, CR/LF) from secret values before validation and writing, while preserving internal whitespace and rejecting whitespace-only values.

## 2. Scope & Non-Goals

### In Scope
- Trim `value.strip()` inside `put_secret()` in `src/spechatch/secrets.py` (which also backs `edit_secret()`).
- Reject empty or whitespace-only values (`"   "`, `"\t\n"`) with `SecretError("Secret value must not be empty. Use 'spechatch secret delete' to remove.")`.
- Preserve internal spaces inside non-empty secret values (e.g., `"  my secret value  "` → `"my secret value"`).
- Add regression tests in `tests/test_secrets.py` covering leading/trailing spaces, tabs, newlines, internal spaces, `edit_secret`, and whitespace-only rejection.

### Out of Scope
- Modifying existing `.env` files retroactively on read (`get_secret` / `list_secrets`).
- Adding a `--no-trim` escape hatch (whitespace-padded API keys/URLs are never valid in `.env` secret stores).

## 3. Acceptance Criteria (EARS)

- [x] **AC-1:** WHEN `put_secret` or `edit_secret` is called with leading or trailing whitespace/newlines (e.g. `"  shk_token_123 \r\n"`), THE SYSTEM SHALL trim leading and trailing whitespace before writing the entry to the `.env` file.
- [x] **AC-2:** WHEN `put_secret` or `edit_secret` is called with a whitespace-only value (e.g. `"   "` or `"\n"`), THE SYSTEM SHALL raise `SecretError` without modifying the `.env` file.
- [x] **AC-3:** WHEN `put_secret` or `edit_secret` is called with a value containing internal spaces surrounded by outer whitespace (e.g. `"  hello world  "`), THE SYSTEM SHALL preserve the internal space (`"hello world"`) and quote it properly in the `.env` file.

## 4. Edge Cases, Empty States & Error Handling

- **Whitespace-only value on `edit_secret`:** Must raise `SecretError` and leave the existing stored value untouched.
- **Interactive `getpass` prompt:** Because `_cmd_secret` passes the prompted string straight into `put_secret`/`edit_secret`, trimming in `put_secret` automatically covers both positional CLI args and interactive prompts.

## 5. Clarifications / Open Questions

- None.
