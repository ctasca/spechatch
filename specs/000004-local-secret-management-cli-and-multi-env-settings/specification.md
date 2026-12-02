---
id: "000004"
kind: spec
title: Local Secret Management CLI and Multi-Env Settings
status: done
epic_id: E-0001
version: "0.5.0"
authors:
  - carlo.tasca
created: "2026-11-27 15:18"
updated: "2026-11-27 15:22"
tests:
  required: true
  pytest:
    - tests/test_secrets.py
    - tests/test_cli_secret.py
    - tests/test_settings.py
---

# 000004 — Local Secret Management CLI and Multi-Env Settings

## 1. Intent & Problem

When a company runs a shared multi-project `spechatch` incubator, every developer has their own personal API key (`SPECHATCH_API_KEY`) and incubator URL (`SPECHATCH_URL`). Developers should never have to hand-edit `.env` files, duplicate keys across 5 repositories, or risk committing secrets into Git.

`spechatch` should provide a clean, secure CLI (`spechatch secret put|edit|get|list|delete`) backed by `chmod 0600` `.env` files (user-global `~/.config/spechatch/.env` by default, or repo-local `.spechatch/.env` via `--local` with an automatic `.gitignore` guard) and load them natively through `SpechatchSettings` (`pydantic-settings`).

## 2. Scope & Non-Goals

### In Scope
- `src/spechatch/secrets.py` managing user-global (`~/.config/spechatch/.env`) and repo-local (`.spechatch/.env`) key-value `.env` files with:
  - Key normalization (`API_KEY` → `SPECHATCH_API_KEY`, preserving already-prefixed `SPECHATCH_*` keys) and strict key validation (`^[A-Z][A-Z0-9_]*$`).
  - POSIX file permissions `0o600` on secret files (`0o700` on newly created secret directories).
  - Automatic `.gitignore` guard when writing `--local` (`.spechatch/.env`) so local secrets are never accidentally committed.
  - Masked secret display (`mask_secret`) by default with opt-in `--reveal`.
- CLI subcommands under `spechatch secret`:
  - `spechatch secret put <KEY> [VALUE] [--local]` (upsert; prompts securely via `getpass` when `VALUE` is omitted)
  - `spechatch secret edit <KEY> [VALUE] [--local]` (update existing key; fails if missing)
  - `spechatch secret get <KEY> [--local | --global] [--reveal]` (shows value + source `[env|local|global]`)
  - `spechatch secret list [--local | --global] [--reveal]` (lists stored keys with masked values + source)
  - `spechatch secret delete <KEY> [--local]` (removes key from target store)
- Updated `SpechatchSettings` in `src/spechatch/settings.py`:
  - Adds `api_key: str | None = None`, `table_prefix: str = "spechatch_"`, `auth_enabled: bool = False`, and `effective_api_key` property (`api_key or api_token`).
  - Loads layered `.env` files via `pydantic-settings` with precedence: process env vars > `.spechatch/.env` > `.env` > `~/.config/spechatch/.env`.

### Out of Scope
- OS keychain / macOS Keychain / 1Password integrations (future enhancement).
- Server-side API key issuance and verification (Spec `000005`).

## 3. Acceptance Criteria (EARS)

- [x] **AC-1 (`secret put` & Permissions):** WHEN a user runs `spechatch secret put API_KEY shk_secret123`, THE SYSTEM SHALL normalize the key to `SPECHATCH_API_KEY`, write it to `~/.config/spechatch/.env` (or `.spechatch/.env` with `--local`), and set file mode `0600` on POSIX systems.
- [x] **AC-2 (Interactive Prompt):** WHEN a user runs `spechatch secret put API_KEY` without a `VALUE` argument, THE SYSTEM SHALL prompt securely via `getpass` without echoing the value to the terminal.
- [x] **AC-3 (`secret edit` Guard):** WHEN a user runs `spechatch secret edit <KEY> <VALUE>` and `<KEY>` does not exist in the target store, THE SYSTEM SHALL exit with status `1` and instruct the user to use `spechatch secret put` instead.
- [x] **AC-4 (`.gitignore` Guard):** WHEN a user runs `spechatch secret put <KEY> <VALUE> --local` in a repository whose `.gitignore` does not cover `.spechatch/.env`, THE SYSTEM SHALL append `.spechatch/.env` to `.gitignore` automatically.
- [x] **AC-5 (Masking & `--reveal`):** WHEN a user runs `spechatch secret get <KEY>` or `spechatch secret list` without `--reveal`, THE SYSTEM SHALL mask secret values in stdout; AND WHEN `--reveal` is passed, THE SYSTEM SHALL print the plaintext value.
- [x] **AC-6 (`secret delete`):** WHEN a user runs `spechatch secret delete <KEY> [--local]`, THE SYSTEM SHALL remove `<KEY>` from the target store (preserving other keys and comments), or exit with status `1` if the key does not exist.
- [x] **AC-7 (Multi-Env Precedence in `SpechatchSettings`):** WHEN `get_settings()` loads configuration, THE SYSTEM SHALL resolve values in strict priority order: process environment variables > `.spechatch/.env` > `.env` > `~/.config/spechatch/.env`.

## 4. Edge Cases, Empty States & Error Handling

- **Invalid key names (e.g. `bad-key!`, `123`):** Rejected with `SecretError` and exit code `1`.
- **Empty value entered at prompt:** Rejected with `SecretError` and exit code `1` (use `delete` to remove a secret).
- **Values with spaces or `#` characters:** Quoted safely in `.env` output and unquoted cleanly on read.
- **No secrets stored yet:** `spechatch secret list` prints a clean empty-state message and exits `0`.
- **Deleting the last secret in a file:** Leaves a clean empty `0600` file without crashing.

## 5. Clarifications / Open Questions

- None — global default (`~/.config/spechatch/.env`) + `--local` (`.spechatch/.env`) with `.gitignore` guard is agreed.
