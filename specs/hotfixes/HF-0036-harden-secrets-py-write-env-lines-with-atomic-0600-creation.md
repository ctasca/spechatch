---
id: HF-0036
kind: hotfix
title: Harden secrets.py _write_env_lines with Atomic 0600 Creation
status: done
version: 0.139.4
authors:
  - ctasca
created: 2026-12-31 12:30
updated: '2026-12-31 12:42'
files:
  - src/spechatch/secrets.py
tests:
  required: true
  files:
    - tests/test_secrets.py
---

# HF-0036 — Harden secrets.py _write_env_lines with Atomic 0600 Creation

## 1. Incident Summary & Impact

GitHub CodeQL code-scanning alert **#35** (`py/clear-text-storage-sensitive-data`, High, CWE-312/315/359) flagged `src/spechatch/secrets.py:147` (`path.write_text(content, encoding="utf-8")`) inside `_write_env_lines()`.

While `.spechatch/.env` and `~/.config/spechatch/.env` are intentionally plaintext `.env` files loaded by `pydantic-settings` (and alert #35 will be dismissed on GitHub as an intentional `0o600` gitignored `.env` store), auditing line 147 uncovered a genuine local security hardening gap: `path.write_text()` creates the `.env` file with the process's default `umask` (typically `0o644`, world-readable) and only restricts permissions via `os.chmod(path, 0o600)` *after* the secret bytes have already been written. In addition, an in-place `write_text()` is non-atomic and can leave a truncated `.env` file on interrupted writes.

## 2. Root Cause & Immediate Fix

### Root Cause
`_write_env_lines()` in `src/spechatch/secrets.py` wrote directly to `path` via `path.write_text(content, encoding="utf-8")` and applied `os.chmod(path, 0o600)` afterward, leaving a brief TOCTOU permission window on newly created secret files and risking partial writes.

### Immediate Fix
Update `_write_env_lines()` in `src/spechatch/secrets.py` to:
1. Create a sibling temporary file in `path.parent` using `tempfile.mkstemp(prefix=f".{path.name}.", suffix=".tmp", dir=path.parent)` so the OS creates the descriptor atomically with restrictive `0o600` permissions on POSIX before any bytes are written.
2. Write the UTF-8 content via `os.fdopen(fd, "w", encoding="utf-8")`, apply `os.chmod(tmp_path, 0o600)` (guarded by `try/except OSError` for cross-platform safety), and atomically replace the target via `os.replace(tmp_path, path)`.
3. On any write or replace failure, unlink the temporary file (`tmp_path.unlink(missing_ok=True)`) before re-raising so no stray temporary secret file remains on disk.
4. Keep existing parent directory creation (`0o700`) and `_ensure_dir_gitignore(path.parent)` behavior intact.

## 3. Verification & Regression Test

- [x] **AC-1:** **GIVEN** a target secrets `.env` path that does not yet exist, **WHEN** `put_secret()` writes a secret via `_write_env_lines()`, **THEN** the file is created atomically via a `0o600` sibling temporary file (`tempfile.mkstemp` + `os.replace`) with no leftover `.tmp` files in `path.parent`, and on POSIX the resulting file has mode `0o600` even under a permissive umask.
- [x] **AC-2:** **GIVEN** an existing secrets `.env` file, **WHEN** `edit_secret()` or `delete_secret()` updates it, **THEN** the file is atomically replaced preserving `0o600` permissions and exact `.env` content with no leftover temporary files.
- [x] **AC-3:** **GIVEN** an error raised during `os.replace()` while writing secrets, **WHEN** `_write_env_lines()` fails, **THEN** the original `.env` file remains intact and the temporary file is cleaned up with no `.tmp` artifact left behind.
