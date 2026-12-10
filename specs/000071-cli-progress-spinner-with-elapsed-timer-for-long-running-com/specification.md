---
id: '000071'
kind: spec
title: CLI progress spinner with elapsed timer for long-running commands
status: done
version: 0.66.0
authors:
  - ctasca
created: '2026-12-10 10:37'
updated: '2026-12-10 10:45'
files:
  - src/spechatch/spinner.py
  - src/spechatch/settings.py
  - src/spechatch/cli.py
  - .env.example
  - README.md
tests:
  required: true
  files:
    - tests/test_spinner.py
---

# 000071 — CLI Progress Spinner with Elapsed Timer for Long-Running Commands

## 1. Problem Statement

Several `spechatch` CLI commands perform slow network or subprocess work — most notably `spechatch agents market search|list|install|update` (which downloads and scans large GitHub repository tarballs such as `sickn33/agentic-awesome-skills` and can take 1–3 minutes), `spechatch test`, `spechatch security scan`, `spechatch verify --run-linked`, and remote Incubator sync/health commands.

Currently these commands produce zero terminal feedback until completion, making the CLI appear hung and tempting users to abort valid operations.

Adding a lightweight, zero-dependency terminal progress spinner with a live elapsed timer (`⠋ Searching sickn33/agentic-awesome-skills... (14s)`) gives immediate interactive feedback while remaining completely invisible in non-TTY pipes, `--json` workflows, CI logs, and automated tests.

## 2. Scope & Design

### 2.1. Zero-Dependency `Spinner` Module (`src/spechatch/spinner.py`)

Implement a reusable context manager `Spinner` (and convenience helper `cli_spinner(...)`) backed solely by the Python standard library (`threading`, `time`, `sys`):

```python
with cli_spinner("Searching sickn33/agentic-awesome-skills...", enabled=not no_spinner) as sp:
    ...
    sp.update("Scanning skills...")
```

- **Stream isolation:** Writes **exclusively to `sys.stderr`** — never `sys.stdout` — so `--json`, redirected stdout, and shell completions remain 100% uncorrupted.
- **TTY & CI auto-detection:** Activates **only** when:
  1. `enabled=True` (default),
  2. `stream.isatty()` is `True`,
  3. `SPECHATCH_NO_SPINNER` (`SpechatchSettings.no_spinner`) is `False`, and
  4. `CI` env var is not set to a truthy value (`1`, `true`, `yes`) and `TERM != "dumb"`.
- **Rendering & Windows compatibility:**
  - Uses Braille frames (`⠋ ⠙ ⠹ ⠸ ⠼ ⠴ ⠦ ⠧ ⠇ ⠏`) when `stream.encoding` supports UTF-8; automatically falls back to ASCII frames (`| / - \`) on non-UTF-8 encodings (e.g. legacy Windows `cp1252`).
  - Displays `<frame> <message> (<N>s)` updated on a daemon thread (~100 ms interval).
  - Supports `sp.update("New phase message...")` to reflect multi-step progress thread-safely.
- **Clean teardown:** In `__exit__` (on normal completion, exception, or `KeyboardInterrupt`), stops the background thread cleanly (`join(timeout=1.0)`) and erases the spinner line (`\r` + spaces + `\r`) so subsequent output or tracebacks start on a clean line with no leftover characters.

### 2.2. Configuration (`SPECHATCH_NO_SPINNER`)

- Add `no_spinner: bool = False` to `SpechatchSettings` (and `no_spinner: bool | None = None` to `_OptionalSettingsFields`) in `src/spechatch/settings.py`.
- Document `SPECHATCH_NO_SPINNER` in `.env.example` and `README.md`.

### 2.3. Instrumented Long-Running CLI Commands (`src/spechatch/cli.py`)

Wrap the following long-running operations in `cli_spinner(...)` (reading `no_spinner` from `load_settings(cwd=cwd, global_env=global_env).no_spinner`):

1. **`spechatch agents market`** (`list`, `search`, `install`, `update`) — GitHub tarball download, extraction, security scan, and indexing.
2. **`spechatch test`** — executing configured test runners and optional Incubator JUnit ingestion.
3. **`spechatch security scan`** — running external security scanner subprocesses.
4. **`spechatch verify --run-linked`** — running linked test suites during verification.
5. **Remote Incubator operations** — `spechatch roadmap sync --remote`, `spechatch sync`, `spechatch doctor` (when remote check runs), and `spechatch healthcheck`.

## 3. Acceptance Criteria

- [x] **AC-1:** **GIVEN** a TTY `stderr` stream with `enabled=True`, **WHEN** `Spinner("Working...", stream=tty_stream, interval=0.02)` runs and exits (normally or via exception), **THEN** it renders animated frames with elapsed seconds to `stderr` only, writes nothing to `stdout`, updates its message via `.update(...)`, and clears the line cleanly on exit with no dangling daemon thread.
- [x] **AC-2:** **GIVEN** a non-TTY stream (`isatty() == False`), `TERM=dumb`, `CI=true`, or `SPECHATCH_NO_SPINNER=true`, **WHEN** `cli_spinner(...)` runs, **THEN** it acts as a silent no-op and writes zero bytes to `stderr` or `stdout`.
- [x] **AC-3:** **GIVEN** a non-UTF-8 TTY stream (e.g. `encoding="cp1252"`), **WHEN** `Spinner` renders, **THEN** it falls back to ASCII frames (`|`, `/`, `-`, `\`) without raising `UnicodeEncodeError`.
- [x] **AC-4:** **GIVEN** `SPECHATCH_NO_SPINNER=true` in process env or `.env`, **WHEN** `load_settings()` is called, **THEN** `settings.no_spinner` is `True` (default `False`), and `.env.example` + `README.md` document `SPECHATCH_NO_SPINNER`.
- [x] **AC-5:** **GIVEN** `spechatch agents market search|list|install|update`, `spechatch test`, `spechatch security scan`, `spechatch verify --run-linked`, `spechatch roadmap sync --remote`, `spechatch sync`, `spechatch doctor`, and `spechatch healthcheck`, **WHEN** invoked via `run_cli`, **THEN** each command wraps its long-running work in `cli_spinner(...)` without breaking `--json` output or existing test suites.
- [x] **AC-6:** **GIVEN** the complete implementation and test suite in `tests/test_spinner.py`, **WHEN** `make check` and `spechatch verify` run, **THEN** all checks and tests pass with 0 issues.

## 4. Out of Scope

- Adding third-party TUI libraries (`rich`, `tqdm`, `yaspin`) as dependencies.
- Determinate percentage progress bars requiring `Content-Length` headers (GitHub archive tarballs often omit `Content-Length`).
