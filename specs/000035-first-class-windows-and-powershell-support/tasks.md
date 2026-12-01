# 000035 — Atomic Tasks

- [x] **T1 — Cross-platform runner quoting, MCP POSIX paths, UTF-8 stdio & `\n` endings:** Fix Windows quoting/splitting in `runner.py` and `junit.py`, add `_configure_windows_stdio()` in `cli.py`, normalize `mcp_server.py` relative paths with `.as_posix()`, and pass `newline="\n"` on generated file writes.
- [x] **T2 — PowerShell completion:** Add `"powershell"` (`Register-ArgumentCompleter`) to `src/spechatch/completion.py`, CLI parser, and manpage docs; `--install` writes `spechatch.ps1` and prints `$PROFILE` snippet only.
- [x] **T3 — `justfile` generator & scanner:** Add `src/spechatch/justfile_gen.py`, wire `spechatch create justfile` in `cli.py` and `manpage.py`, and add `justfile` entrypoint detection in `src/spechatch/scanner.py`.
- [x] **T4 — Windows-aware `spechatch doctor`:** Update `src/spechatch/doctor.py` to check PowerShell completion, skip Unix `man` warning on Windows, and warn on console encoding only when non-UTF-8.
- [x] **T5 — Windows & IDE documentation:** Update `README.md` with Windows PowerShell install, `justfile`, `completion powershell`, and Windows IDE MCP config paths.
- [x] **T6 — Tests & verification:** Add/update `tests/test_windows_compat.py`, `tests/test_completion.py`, `tests/test_create_justfile.py`, `tests/test_scanner.py`, and `tests/test_doctor_and_cli_auto_sync.py`; verify with `make format`, `make test`, `make typecheck`, and `spechatch verify`.
