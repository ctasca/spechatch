---
id: BS-0002
kind: brainstorm
title: First-Class Windows and PowerShell Support
status: done
authors:
- ctasca
created: 2026-12-01 10:29
updated: 2026-12-01 11:22
tests:
  required: false
promoted_to: '000035'
---
# BS-0002 — First-Class Windows and PowerShell Support

## 1. Problem

Today, `spechatch` is developed and tested primarily on macOS/Linux. While core file I/O already uses `pathlib.Path` and explicit `encoding="utf-8"`, a static audit of `src/spechatch/` reveals several concrete issues and UX gaps for Windows users working in PowerShell and Windows IDEs:

### Confirmed Windows Bugs
1. **Test runners (`runner.py` & `junit.py`) break on Windows paths**:
   - `src/spechatch/runner.py` (`L102-L107`) uses POSIX `shlex.quote()` (single quotes) and `shlex.split(cmd_str)` (`posix=True`), which strips Windows backslashes (`C:\Users\...\pytest.xml` → `C:Users...pytest.xml`).
   - `src/spechatch/junit.py` (`L226-L231`) passes `shlex.quote(str(report_path))` to `subprocess.run(..., shell=True)`, which invokes `cmd.exe` on Windows; `cmd.exe` does not treat single quotes as path delimiters, failing on any temp path containing spaces.
2. **PowerShell 5.1 console encoding (`cp1252`)**:
   - Classic Windows PowerShell 5.1 defaults stdout to `cp1252` unless `PYTHONUTF8=1` is set. CLI output containing Unicode punctuation (`—`, `→`, `✓`, `✗`) or localized characters (`es-ES`, `fr-FR`, `de-DE`, `it-IT`) can raise `UnicodeEncodeError`.
3. **Unnormalized backslashes in MCP JSON payloads**:
   - `src/spechatch/mcp_server.py` (`L211`, `L321`, `L426`) uses `str(path.relative_to(self.cwd))` instead of `.as_posix()`, emitting `specs\000001-...` on Windows instead of cross-platform `specs/000001-...`.
4. **CRLF vs. LF drift**:
   - Generated files (`ROADMAP.md`, synced rules/skills, specs) do not explicitly pass `newline="\n"`, which can cause spurious CRLF diffs or false `spechatch verify` drift on mixed Windows/macOS/Linux teams.

### Unix-Only Friction
- **No PowerShell autocompletion**: `src/spechatch/completion.py` supports `zsh`, `bash`, and `fish`, but not PowerShell (`Register-ArgumentCompleter`).
- **False `spechatch doctor` warnings on Windows**: `src/spechatch/doctor.py` (`L214-L235`) warns when Unix `man` pages or `zsh`/`bash`/`fish` completions are missing, even when `os.name == "nt"`.
- **GNU `Makefile` dependency**: `spechatch create makefile` assumes `make` is installed, which is not pre-installed on Windows.
- **IDE MCP documentation**: `README.md` currently shows macOS/Linux paths (`/Users/.../.local/bin/uv`, `~/.gemini/...`) without Windows equivalents (`%USERPROFILE%\.local\bin\uv.exe`, `%APPDATA%\Code\User\mcp.json`, forward-slash vs escaped-backslash JSON paths).

---

## 2. Options Considered

1. **Option A — Minimal Compatibility Fixes Only ("Best-Effort Windows")**
   - Fix `runner.py` / `junit.py` quoting, `mcp_server.py` `.as_posix()`, and `cli.py` UTF-8 stdout reconfiguration; leave completions, `doctor`, and CI Linux/macOS-only.
   - *Pros*: Smallest diff (~30 lines).
   - *Cons*: No automated regression protection (`windows-latest` CI missing); Windows users still hit `doctor` warnings and lack PowerShell completion and IDE docs.

2. **Option B — Full First-Class Windows & Windows-IDE Support (Recommended)**
   - **Pillar 1 — Core Cross-Platform Correctness**:
     - Windows-safe quoting/splitting in `runner.py` (`shlex.split(..., posix=(os.name != "nt"))`, `subprocess.list2cmdline`) and `junit.py`.
     - UTF-8 stdout/stderr `reconfigure(encoding="utf-8", errors="replace")` at CLI startup on `nt`.
     - `.as_posix()` on all relative paths emitted in `mcp_server.py` and CLI/roadmap outputs.
     - Explicit `newline="\n"` when writing generated Markdown/YAML files.
   - **Pillar 2 — Native PowerShell & Windows CLI UX**:
     - Add `spechatch completion powershell [--install]` using native `Register-ArgumentCompleter -Native -CommandName spechatch` (zero-dependency, completing subcommands, flags, and live spec/epic IDs from `specs/`). `--install` writes `spechatch.ps1` and prints the `$PROFILE` dot-source snippet without modifying `$PROFILE` automatically (matching `zsh`/`bash`).
     - Make `spechatch doctor` Windows-aware: check PowerShell completion on `nt`, mark Unix `man` pages as `ok (not applicable on Windows; use 'spechatch <cmd> --help')`, verify Git for Windows `sh` if hooks are installed, and warn on console encoding only if `sys.stdout.encoding` is non-UTF-8 (e.g., `cp1252`), suggesting Windows Terminal / PowerShell 7+ (`pwsh`) or `PYTHONUTF8=1`.
     - Add `spechatch create justfile` alongside `spechatch create makefile` (with `set windows-shell := ["powershell.exe", "-NoLogo", "-Command"]` and matching `sh-*` recipes) plus `justfile` entrypoint detection in `scanner.py`. Skip generating a `.ps1` wrapper script (redundant with direct `spechatch` CLI + PowerShell completion and prone to Windows Execution Policy blocks).
     - Keep `~/.config/spechatch/.env` consistent across platforms (documenting NTFS user-profile permissions).
   - **Pillar 3 — Windows IDEs & AI Agents**:
     - Document Windows global + portable project-local MCP configs in `README.md` for Antigravity (`%USERPROFILE%\.gemini\antigravity\mcp_config.json` + `.agents/plugins/`), VS Code Copilot (`%APPDATA%\Code\User\mcp.json` + `.vscode/mcp.json` with `${workspaceFolder}`), Cursor (`%USERPROFILE%\.cursor\mcp.json`), Claude Code (`%USERPROFILE%\.claude.json`), Codex CLI (`%USERPROFILE%\.codex\config.toml`), and Windsurf.
     - Emphasize portable `"command": "uv"` + workspace-relative paths so project-local MCP configs work identically across Windows, macOS, and Linux.
     - Add an automated test verifying `spechatch mcp` stdio JSON-RPC framing on Windows.
   - **Pillar 4 — CI Matrix & Packaging**:
     - Add `windows-latest` alongside `ubuntu-latest` and `macos-latest` in GitHub Actions CI (`.github/workflows/ci.yml`), including a `pwsh` syntax check for the generated PowerShell completion script.
     - Add Windows PowerShell install instructions (`irm https://astral.sh/uv/install.ps1 | iex` + `uv tool install spechatch[mcp]`) to `README.md`.

3. **Option C — WSL-Only Recommendation**
   - Document Windows support as "use WSL2".
   - *Pros*: Zero code changes.
   - *Cons*: Poor developer experience for teams running native VS Code, Cursor, Antigravity, or PowerShell on Windows.

---

## 3. Recommendation

Pursue **Option B (Full First-Class Windows & Windows-IDE Support)**, sequenced cleanly with Phase 6c:
- Support both **`Makefile`** (`spechatch create makefile`) and **`justfile`** (`spechatch create justfile` + `scanner.py` detection), skipping standalone `.ps1` task wrappers.
- Promote `BS-0002` into a full spec (`spechatch promote BS-0002 --to spec`) once ready to implement.
- Pair the implementation with the Phase 6c GitHub Actions CI workflow so `windows-latest` immediately validates every fix and prevents regressions going forward.

---

## 4. Open Questions

- ~~Should we also add a Windows-native task runner generator?~~ **Decided:** Support both `Makefile` and `justfile` (`spechatch create justfile` + `scanner.py` detection); skip `.ps1` wrappers.
- ~~Should `spechatch completion powershell --install` append a dot-source line to `$PROFILE` automatically or only print the snippet (matching `zsh`/`bash` behavior)?~~ **Decided:** Write `spechatch.ps1` and print the `$PROFILE` snippet only (never silently mutate user dotfiles).
- ~~Should `spechatch doctor` on Windows check PowerShell version (`5.1` vs `7+`) and warn if `PYTHONUTF8` is unset?~~ **Decided:** Do not warn unconditionally on `PYTHONUTF8`; check actual `sys.stdout.encoding` on Windows and warn only when non-UTF-8 (e.g., `cp1252`), suggesting Windows Terminal / PowerShell 7+ (`pwsh`) or `PYTHONUTF8=1`.

> Promoted to `000035` ([specs/000035-first-class-windows-and-powershell-support/specification.md](specs/000035-first-class-windows-and-powershell-support/specification.md)) on 2026-12-01 11:22.
