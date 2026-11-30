# 000022 — Technical Plan

## 1. Architecture & Modules

- **`src/spechatch/secrets.py`**:
  - In `put_secret()`: compute `cleaned_value = value.strip()`, validate `if not cleaned_value: raise SecretError(...)`, and format `cleaned_value` via `_format_env_value(cleaned_value)`.
  - `edit_secret()` delegates to `put_secret()`, so both paths inherit trimming and whitespace-only validation automatically.

## 2. Data Contracts & Dependencies

- Zero new dependencies; no schema or CLI flag changes.

## 3. Test Strategy

- `tests/test_secrets.py`:
  - `put_secret` trims leading/trailing spaces, tabs, and `\r\n` newlines.
  - `edit_secret` trims leading/trailing whitespace and preserves existing value if given whitespace-only input.
  - `put_secret` preserves internal spaces while stripping outer whitespace.
  - Whitespace-only input raises `SecretError`.
