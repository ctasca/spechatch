# 000035 — Technical Plan

## 1. Architecture & Modules

### 1.1 Cross-Platform Quoting, Paths, Encoding & Line Endings
- **`src/spechatch/runner.py` & `src/spechatch/junit.py`**:
  - Introduce a small helper (`_quote_shell_arg(val, is_windows)` / `_split_command(cmd, is_windows)`) using `shlex.quote` / `shlex.split(..., posix=True)` on POSIX and `subprocess.list2cmdline([val])` / `shlex.split(..., posix=False)` (stripping surrounding matching quotes from tokens) on Windows (`os.name == "nt"`).
- **`src/spechatch/cli.py`**:
  - Add `_configure_windows_stdio()` called at CLI entry (`main()`), recording original `sys.stdout.encoding` (for `doctor`) and calling `reconfigure(encoding="utf-8", errors="replace")` when `os.name == "nt"` and supported.
- **`src/spechatch/mcp_server.py`**:
  - Replace `str(path.relative_to(self.cwd))` with `path.relative_to(self.cwd).as_posix()` on lines 211, 321, 426 (and any other relative path outputs).
- **Deterministic `\n` line endings**:
  - Pass `newline="\n"` on `write_text(..., encoding="utf-8", newline="\n")` in `roadmap.py`, `specs.py`, `agents.py`, `makefile_gen.py`, and `justfile_gen.py`.

### 1.2 PowerShell Completion (`src/spechatch/completion.py`)
- Add `"powershell"` to `SUPPORTED_SHELLS`.
- Implement `_render_powershell_completion()` emitting a zero-dependency `Register-ArgumentCompleter -Native -CommandName spechatch` script that completes top-level commands, subcommands, flags, and live spec/epic IDs scanned from `specs/`.
- Update `default_completion_path("powershell")` → `Path.home() / "Documents" / "PowerShell" / "Completions" / "spechatch.ps1"`.
- Update `install_completion("powershell", ...)` to write `spechatch.ps1` and return activation instructions containing the `. "<path>"` snippet for `$PROFILE` (without touching `$PROFILE`).
- Update `cli.py` completion parser choices and `manpage.py` docs for `completion`.

### 1.3 `justfile` Generator & Scanner (`src/spechatch/justfile_gen.py`, `src/spechatch/scanner.py`)
- New module `src/spechatch/justfile_gen.py` mirroring `makefile_gen.py`:
  - Renders managed `# >>> spechatch-managed >>>` ... `# <<< spechatch-managed <<<` block with `set windows-shell := ["powershell.exe", "-NoLogo", "-Command"]` and `sh-*` recipes (`sh-help`, `sh-context`, `sh-new`, `sh-list`, `sh-verify`, `sh-sync`, `sh-doctor`, `sh-agents-sync`, `sh-serve`, `sh-mcp`, `sh-bootstrap`, `sh-health`).
  - Wire `spechatch create justfile [--output PATH] [--dry-run] [--force]` in `cli.py` and `manpage.py`.
- Update `src/spechatch/scanner.py`:
  - Add `_scan_justfile(root, result)` detecting `justfile` / `Justfile` recipes (matching `_KNOWN_MAKE_TARGETS`) and emitting a `CommandEntrypointConfig(name="just", file=..., invoke="just {target}", ...)`.

### 1.4 Windows-Aware `spechatch doctor` (`src/spechatch/doctor.py`)
- Accept optional `is_windows: bool | None = None` / `stdout_encoding: str | None = None` parameters (defaulting to `os.name == "nt"` and `sys.stdout.encoding`) for clean deterministic unit testing on any OS.
- On Windows:
  - `_check_shell_docs()` checks `default_completion_path("powershell")` and reports `man=n/a (Windows)` as `ok` (only warning if PowerShell completion is missing, with hint `spechatch completion powershell --install`).
  - Add console encoding check on Windows: `ok` when encoding contains `utf-8`/`utf8`, `warn` when non-UTF-8 (e.g., `cp1252`) with hint to use Windows Terminal / PowerShell 7+ (`pwsh`) or `PYTHONUTF8=1`.

### 1.5 Docs (`README.md`)
- Add Windows PowerShell `uv` install snippet, `spechatch create justfile`, `spechatch completion powershell --install`, and Windows global + portable project-local MCP config paths.

## 2. Data Contracts & Dependencies

- **Zero new runtime dependencies** (stdlib `os`, `shlex`, `subprocess`, `pathlib`, `sys` only).
- **New CLI subcommand**: `spechatch create justfile [--output PATH] [--dry-run] [--force]`.
- **Extended CLI choice**: `spechatch completion powershell [--install] [--dir PATH]`.
- **Backward compatibility**: 100% backward compatible on macOS and Linux.

## 3. Test Strategy

- `tests/test_windows_compat.py` (new):
  - Windows quoting/splitting in `runner.py` & `junit.py` with backslashes + spaces (tested deterministically via `is_windows=True` / monkeypatch).
  - MCP `.as_posix()` path normalization.
  - Deterministic `\n` line endings on generated files.
  - CLI Windows stdio reconfiguration guard (`reconfigure` present vs missing).
- `tests/test_completion.py`:
  - Add PowerShell completion generation, `--install` path + `$PROFILE` snippet (confirming `$PROFILE` is untouched), and structural assertions on `Register-ArgumentCompleter`.
- `tests/test_create_justfile.py` (new):
  - Create new `justfile`, idempotent append/update to existing `justfile`, `--dry-run`, `--force`, and CLI integration.
- `tests/test_scanner.py`:
  - Verify `justfile` recipe detection during `scan_repository()`.
- `tests/test_doctor_and_cli_auto_sync.py`:
  - Verify `run_doctor(..., is_windows=True)` behavior for PowerShell completion, `man=n/a`, and `cp1252` vs `utf-8` console encoding.
