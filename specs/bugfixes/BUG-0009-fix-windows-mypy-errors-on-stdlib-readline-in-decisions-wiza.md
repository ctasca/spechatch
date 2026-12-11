---
id: BUG-0009
kind: bugfix
title: Fix Windows mypy errors on stdlib readline in decisions_wizard.py
status: done
version: 0.71.2
authors:
  - ctasca
created: '2026-12-11 12:41'
updated: '2026-12-11 12:43'
files:
  - src/spechatch/decisions_wizard.py
tests:
  required: true
  files:
    - tests/test_decisions_wizard.py
---

# BUG-0009 — Fix Windows `mypy` Errors on Stdlib `readline` in `decisions_wizard.py`

## 1. Bug Summary & Reproduction Steps

On `windows-latest` CI, `uv run --all-extras mypy src/spechatch` fails with 7 `attr-defined` errors on `readline` inside `src/spechatch/decisions_wizard.py` (`get_completer`, `get_completer_delims`, `set_completer_delims`, `set_completer`, `parse_and_bind`).

Reproducible on any OS via:
```bash
uv run --all-extras mypy --platform win32 src/spechatch
```

## 2. Root Cause

`_posix_path_readline_completer()` guarded the POSIX-only `readline` import using `os.name == "nt"`. Typeshed guards `readline` attributes behind `if sys.platform != "win32":`, which `mypy` narrows only on `sys.platform == "win32"` (not `os.name == "nt"`).

## 3. Proposed Fix

Replace `os.name == "nt"` with `sys.platform == "win32"` in `_posix_path_readline_completer()` in `src/spechatch/decisions_wizard.py` so `mypy` cleanly narrows the Windows branch with zero `# type: ignore` suppressions.

## 4. Regression Test & Acceptance Criteria

- [x] **AC-1:** **GIVEN** `src/spechatch/decisions_wizard.py` updated to guard `readline` with `sys.platform == "win32"`, **WHEN** `uv run --all-extras mypy --platform win32 src/spechatch` and `make check` run, **THEN** both pass with 0 errors across all source files and tests.
