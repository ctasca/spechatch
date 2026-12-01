---
id: '000035'
kind: spec
title: First-Class Windows and PowerShell Support
status: done
version: 0.34.0
authors:
- ctasca
created: '2026-12-01 11:22'
updated: '2026-12-01 11:44'
promoted_from: BS-0002
files:
  - src/spechatch/runner.py
  - src/spechatch/junit.py
  - src/spechatch/cli.py
  - src/spechatch/mcp_server.py
  - src/spechatch/completion.py
  - src/spechatch/doctor.py
  - src/spechatch/justfile_gen.py
  - src/spechatch/scanner.py
  - src/spechatch/roadmap.py
  - src/spechatch/agents.py
  - src/spechatch/specs.py
  - README.md
tests:
  required: true
  files:
    - tests/test_windows_compat.py
    - tests/test_completion.py
    - tests/test_create_justfile.py
    - tests/test_doctor_and_cli_auto_sync.py
    - tests/test_scanner.py
---

# 000035 — First-Class Windows and PowerShell Support

## 1. Intent & Problem

`spechatch` is currently developed and tested on macOS/Linux. While core file I/O uses `pathlib.Path` and UTF-8, running `spechatch` natively on Windows (PowerShell 5.1 / PowerShell 7+ and Windows IDEs) hits concrete bugs and Unix-only friction:
- Test runners (`runner.py`, `junit.py`) use POSIX `shlex.quote()` and `shlex.split(..., posix=True)`, stripping Windows backslashes and breaking `cmd.exe` quoting on paths with spaces.
- PowerShell 5.1 defaults stdout to `cp1252`, risking `UnicodeEncodeError` on Unicode symbols and localized output.
- MCP JSON responses emit OS-native backslashes instead of normalized POSIX relative paths (`/`).
- Generated Markdown/YAML files do not explicitly write `\n` line endings, causing CRLF drift on mixed-OS teams.
- PowerShell has no native shell autocompletion (`completion.py` only supports `zsh`, `bash`, `fish`), `spechatch doctor` emits false warnings for missing Unix `man` pages / POSIX completions on Windows, and Windows lacks a cross-platform task-runner scaffold (`justfile`) alongside `Makefile`.
- `README.md` lacks Windows PowerShell install steps and Windows IDE MCP config paths.

This spec makes Windows + PowerShell + Windows IDEs first-class across `spechatch`.

## 2. Scope & Non-Goals

### In Scope
1. **Core Cross-Platform Correctness**
   - Windows-safe command quoting and splitting in `src/spechatch/runner.py` and `src/spechatch/junit.py` (no backslash stripping; spaces in paths handled properly under `os.name == "nt"`).
   - Safe UTF-8 stdout/stderr reconfiguration at CLI startup (`src/spechatch/cli.py`) on `nt` (`encoding="utf-8", errors="replace"`), capturing original encoding for `doctor`.
   - Normalize all relative paths emitted by `src/spechatch/mcp_server.py` (and remaining CLI/roadmap helpers) via `.as_posix()`.
   - Enforce deterministic `\n` line endings (`newline="\n"`) when writing generated files (`ROADMAP.md`, specs, synced agent rules/skills, `Makefile`, `justfile`).
2. **Native PowerShell Autocompletion**
   - Add `"powershell"` to `SUPPORTED_SHELLS` in `src/spechatch/completion.py` generating a zero-dependency `Register-ArgumentCompleter -Native -CommandName spechatch` script completing subcommands, flags, and live spec/epic IDs from `specs/`.
   - `spechatch completion powershell --install` writes `~/Documents/PowerShell/Completions/spechatch.ps1` (or `--dir PATH`) and prints the `$PROFILE` dot-source snippet **only** (never silently mutating `$PROFILE`).
3. **Cross-Platform `justfile` Support**
   - Add `src/spechatch/justfile_gen.py` and `spechatch create justfile` (`--force`, `--dry-run`, `--output`) mirroring `spechatch create makefile` (`sh-*` recipes, `set windows-shell := ["powershell.exe", "-NoLogo", "-Command"]`, idempotent managed block append/update).
   - Extend `src/spechatch/scanner.py` to detect `justfile` / `Justfile` recipes as canonical command entrypoints during `spechatch init --scan`.
4. **Windows-Aware `spechatch doctor`**
   - On `os.name == "nt"`, check PowerShell completion (`spechatch.ps1`) instead of `zsh`/`bash`/`fish`, and report Unix `man` pages as `ok (not applicable on Windows; use 'spechatch <cmd> --help')`.
   - Check actual console stdout encoding on Windows and emit `warn` **only** when non-UTF-8 (e.g., `cp1252`), suggesting Windows Terminal / PowerShell 7+ (`pwsh`) or `PYTHONUTF8=1`.
5. **Windows IDEs & Documentation**
   - Update `README.md` with Windows PowerShell installation (`uv`), `justfile` usage, and Windows global + cross-platform project-local MCP configuration paths (Antigravity, VS Code Copilot, Cursor, Claude Code, Codex CLI, Windsurf).

### Out of Scope
- Generating standalone `.ps1` task-runner wrapper scripts (decided in `BS-0002`: redundant with direct `spechatch` CLI + PowerShell completion and prone to Windows Execution Policy blocks).
- GitHub Actions `.github/workflows/ci.yml` OS matrix (tracked separately in Phase 6c; this spec ensures all tests are Windows-ready so Phase 6c can enable `windows-latest` immediately).
- Modifying Windows NTFS ACLs via `icacls` for `.env` files.

## 3. Acceptance Criteria

- [x] **AC-1:** **GIVEN** a Windows-style command and temp path containing backslashes and spaces (e.g. `C:\Users\John Doe\AppData\Local\Temp\pytest.xml`), **WHEN** `runner.py` or `junit.py` builds and splits the test runner command under `nt` mode, **THEN** backslashes are preserved and paths with spaces are quoted using Windows-safe double-quoting (never POSIX single quotes).
- [x] **AC-2:** **GIVEN** a Windows console with a non-UTF-8 encoding (e.g. `cp1252`), **WHEN** `spechatch` CLI starts on `os.name == "nt"`, **THEN** stdout/stderr are safely reconfigured to `utf-8` with `errors="replace"` without crashing on Unicode output.
- [x] **AC-3:** **GIVEN** a repository with specs, **WHEN** MCP tools (`spechatch_list_specs`, `spechatch_new_spec`, `spechatch_roadmap_sync`) return relative file paths, **THEN** all paths use forward slashes (`.as_posix()`), never OS-specific backslashes.
- [x] **AC-4:** **GIVEN** generated artifacts (`ROADMAP.md`, newly created specs, synced agent rules/skills, `justfile`), **WHEN** written to disk, **THEN** they use deterministic `\n` line endings regardless of host OS default newline.
- [x] **AC-5:** **GIVEN** `spechatch completion powershell [--install]`, **WHEN** invoked, **THEN** it outputs a valid PowerShell `Register-ArgumentCompleter -Native -CommandName spechatch` script covering subcommands, flags, and live spec/epic IDs; with `--install`, it writes `spechatch.ps1` and prints the `$PROFILE` dot-source snippet without modifying `$PROFILE`.
- [x] **AC-6:** **GIVEN** a repository with or without an existing `justfile`, **WHEN** a user runs `spechatch create justfile [--dry-run] [--force]`, **THEN** it creates or idempotently updates a managed `sh-*` recipe block with `set windows-shell := ["powershell.exe", "-NoLogo", "-Command"]`, and `spechatch init --scan` detects `justfile` recipes as canonical entrypoints.
- [x] **AC-7:** **GIVEN** `spechatch doctor` running on `os.name == "nt"`, **WHEN** evaluated, **THEN** it checks PowerShell completion (not `zsh`/`bash`/`fish`), treats Unix `man` pages as `ok (not applicable on Windows)`, and warns on console encoding only when the original stdout encoding is non-UTF-8.
- [x] **AC-8:** **GIVEN** `README.md`, **WHEN** reviewed and tested by `tests/test_readme_docs.py` and the full test suite, **THEN** Windows PowerShell installation, `spechatch create justfile`, `spechatch completion powershell`, and Windows IDE MCP config paths are documented and all tests/lint/typecheck/verify pass with 0 issues.

## 4. Edge Cases, Empty States & Error Handling

- **Non-reconfigurable streams**: In test harnesses (`capsys` / `StringIO`), `sys.stdout` may not implement `.reconfigure()`; guard with `hasattr(stream, "reconfigure")` and catch `(AttributeError, ValueError, OSError)`.
- **Existing `justfile` casing**: Detect both `justfile` and `Justfile` (case-insensitive filesystem on Windows/macOS, case-sensitive on Linux).
- **PowerShell completion with empty `specs/`**: Completion script must return empty candidates cleanly when `specs/` does not exist yet in the current directory.
- **Idempotent `justfile` updates**: Running `spechatch create justfile` twice without `--force` reports unchanged/managed status cleanly and never duplicates the `sh-*` block.

## 5. Clarifications / Open Questions

- All open questions from `BS-0002` were resolved prior to promotion:
  1. Task runners: support `Makefile` + `justfile`; skip `.ps1` wrappers.
  2. PowerShell completion `--install`: write `spechatch.ps1` and print `$PROFILE` snippet only.
  3. `doctor` on Windows: warn on console encoding only when non-UTF-8 (no unconditional `PYTHONUTF8` warning).

## Origin

> Promoted from `BS-0002` ([specs/brainstorms/BS-0002-first-class-windows-and-powershell-support.md](specs/brainstorms/BS-0002-first-class-windows-and-powershell-support.md)) on 2026-12-01 11:22.
