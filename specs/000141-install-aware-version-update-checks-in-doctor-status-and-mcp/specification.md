---
id: '000141'
kind: spec
title: Install-Aware Version Update Checks in Doctor, Status, and MCP Context
status: done
version: 0.129.0
created: 2026-12-25 10:14
updated: '2026-12-25 10:32'
tests:
  required: true
  paths:
    - tests/test_version_check.py
---

# 000141 — Install-Aware Version Update Checks in Doctor, Status, and MCP Context

## 1. Intent & Problem

Users running an older release of `spechatch` (or a running Incubator server whose version lags behind their local CLI) currently have no built-in way to discover that a newer version is available or that their CLI and Incubator are out of sync.

At the same time, any version check must strictly preserve `spechatch`'s offline-first core CLI guarantees, never pollute `--json` or piped `stdout`, add zero latency on cached runs, and handle **editable local installs** (e.g. `uv tool install --editable "/path/to/spechatch[incubator,mcp,mysql]"`) gracefully without suggesting destructive `uv tool upgrade` commands.

## 2. Scope & Non-Goals

### In Scope
- **Typed setting (`src/spechatch/settings.py`):** Add `no_update_check: bool = False` (`SPECHATCH_NO_UPDATE_CHECK`) to `SpechatchSettings` and `_OptionalSettingsFields`, and document it in `.env.example` and `docs/project-config-reference.md`.
- **Install-aware version check helper (`src/spechatch/version_check.py`):**
  - Detect install method via PEP 610 `direct_url.json` (`importlib.metadata`) and `sys.prefix`: `editable` (`dir_info.editable == true`), `uv-tool`, `pipx`, or `pip`, generating an appropriate upgrade hint (`git pull` for editable, `uv tool upgrade spechatch`, `pipx upgrade spechatch`, or `pip install -U spechatch`).
  - Cache the latest stable PyPI version in `~/.cache/spechatch/version-check.json` with a 24-hour TTL (`86400s`), failing silently on network/DNS/timeout/parse errors (`timeout <= 2.0s`).
  - Detect CLI ↔ Incubator version skew when the Incubator `/health` version differs from the installed CLI version, with a restart/upgrade hint (`Restart 'spechatch serve'` for editable installs).
  - Provide `format_cli_update_nudge()` which suppresses passive stderr nudges on editable installs.
- **`spechatch doctor` (`src/spechatch/doctor.py`):**
  - Add a `version` `DoctorCheck` reporting installed version, install method, PyPI update availability (skipped under `--skip-remote` or `SPECHATCH_NO_UPDATE_CHECK=true`), and CLI ↔ Incubator version skew.
- **`spechatch status` (`src/spechatch/cli.py`):**
  - Emit a single dim update nudge to `stderr` only when interactive (`stdout.isatty()`), not `--json`, not `--local`, not `CI`, not `SPECHATCH_NO_UPDATE_CHECK`, and not an editable install.
- **`spechatch_context` MCP tool (`src/spechatch/mcp_server.py`):**
  - Perform a cache-only (`allow_network=False`, 0ms) update check and include `update_available` in the response payload only when an update or Incubator skew is present (zero MCP tool count or schema budget change).
- **Tests (`tests/test_version_check.py`):** Full unit and integration coverage for all install methods, 24h cache, offline fallback, editable suppression, `doctor`, `status`, and `spechatch_context`.

### Out of Scope
- Auto-upgrading `spechatch` automatically.
- Adding new MCP tools or parameters (preserves 11 `full` / 5 `core` surface budget).
- Live Spec Board UI banner or `min_spechatch_version` config enforcement (deferred to a future spec if needed).

## 3. Acceptance Criteria

- [x] **AC-1:** **GIVEN** a `spechatch` installation (editable via PEP 610 `direct_url.json`, `uv-tool`, `pipx`, or `pip`), **WHEN** calling `detect_install_info()` and `check_for_update()`, **THEN** editable installs are detected with `editable=True` and a `git pull` hint (never `uv tool upgrade spechatch`), `uv-tool` suggests `uv tool upgrade spechatch`, `pipx` suggests `pipx upgrade spechatch`, and `pip` suggests `pip install -U spechatch`.
- [x] **AC-2:** **GIVEN** a fresh 24h local cache or an offline environment or `SPECHATCH_NO_UPDATE_CHECK=true`, **WHEN** calling `check_for_update()`, **THEN** cached runs make zero network requests, offline/timeout errors fail silently with `update_available=False`, and `SPECHATCH_NO_UPDATE_CHECK=true` skips PyPI queries entirely.
- [x] **AC-3:** **GIVEN** `spechatch doctor` running against a workspace, **WHEN** a newer PyPI release exists or the reachable Incubator `/health` version differs from the CLI version, **THEN** the `version` check emits `status="warn"` with an install-method-aware upgrade or restart hint; when `--skip-remote` is passed, no PyPI request is made and `version` reports `status="ok"`.
- [x] **AC-4:** **GIVEN** `spechatch status` running in an interactive TTY vs. `--json` / `--local` / `CI=true` / editable install, **WHEN** a newer cached version exists, **THEN** a single update nudge is printed to `stderr` (never `stdout`) only for non-editable interactive runs, and is suppressed for `--json`, `--local`, `CI=true`, non-TTY, `SPECHATCH_NO_UPDATE_CHECK=true`, and editable installs.
- [x] **AC-5:** **GIVEN** `spechatch_context` invoked via MCP, **WHEN** the local 24h cache indicates a newer release is available, **THEN** `spechatch_context` includes `update_available` in its JSON payload using cache-only reads (`allow_network=False`, zero outbound HTTP calls) and without modifying the MCP tool schema surface.

## 4. Edge Cases, Empty States & Error Handling

- **Editable install ahead of PyPI:** When local editable `__version__` is greater than PyPI `latest` (e.g. `0.129.0 > 0.125.0`), `update_available` is `False` and `doctor` reports `status="ok"`.
- **Prerelease PyPI versions:** Prerelease strings (e.g. `0.130.0a1`, `0.130.0rc1`) are ignored when checking for stable updates so users are not nudged onto alpha/rc builds.
- **Unwritable cache directory:** If `~/.cache/spechatch/` cannot be created or written (e.g. read-only container/sandbox), cache read/write errors are ignored cleanly without failing any command.
- **Corrupted cache JSON:** Invalid JSON in `version-check.json` is treated as a cache miss and overwritten on the next successful check.

## 5. Clarifications / Open Questions

- None. All requirements are grounded in stdlib `importlib.metadata` (PEP 610), `urllib.request`, and `SpechatchSettings`.
