---
id: BUG-0014
kind: bugfix
title: Fix Windows path separator assertion in test_setup_self_update.py
status: done
version: 0.77.1
authors:
  - ctasca
created: '2026-12-14 10:29'
updated: '2026-12-14 10:32'
files:
  - tests/test_setup_self_update.py
tests:
  required: true
  files:
    - tests/test_setup_self_update.py
---

# BUG-0014 — Fix Windows path separator assertion in test_setup_self_update.py

## 1. Symptoms & Reproduction

On GitHub Actions `windows-latest`, `tests/test_setup_self_update.py::test_detect_install_method_variants` fails because `Path("/opt/venv/bin/python")` stringifies via `str(exe)` to `\\opt\\venv\\bin\\python` on Windows, whereas the test asserted the POSIX-hardcoded string `"/opt/venv/bin/python"`.

## 2. Root Cause

`detect_install_method()` correctly constructs `[str(exe), "-m", "pip", "install", "--upgrade", "spechatch"]` using the platform's native path representation, while `test_detect_install_method_variants` compared `cmd[0]` against a hardcoded forward-slash literal instead of `str(pip_exe)`.

## 3. Fix Plan

- Update `test_detect_install_method_variants` in `tests/test_setup_self_update.py` to compare `cmd` against `[str(pip_exe), "-m", "pip", "install", "--upgrade", "spechatch"]` so the assertion passes identically on Windows, macOS, and Linux.

## 4. Acceptance Criteria

- [x] **AC-1:** **GIVEN** `tests/test_setup_self_update.py::test_detect_install_method_variants` running on Windows, macOS, or Linux, **WHEN** `detect_install_method(executable=pip_exe, _use_metadata=False)` is called, **THEN** the assertion compares against `str(pip_exe)` and passes with 0 failures on all platforms.
