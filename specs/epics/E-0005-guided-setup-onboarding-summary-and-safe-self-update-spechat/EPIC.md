---
id: E-0005
kind: epic
title: Guided Setup, Onboarding Summary, and Safe Self-Update (spechatch setup)
status: done
version: 0.76.0
authors:
  - ctasca
created: '2026-12-14 08:36'
updated: '2026-12-14 09:55'
tests:
  required: true
  files:
    - tests/test_setup_wizard.py
    - tests/test_setup_summarize.py
    - tests/test_setup_self_update.py
---

# E-0005 — Guided Setup, Onboarding Summary, and Safe Self-Update (spechatch setup)

> *Take new and returning developers from `uv tool install "spechatch[mcp]"` to a fully configured, verified, and up-to-date Spec-Driven Development repository through one cohesive `spechatch setup` command group — with zero new core dependencies.*

## 1. Goal

Onboarding a repository to `spechatch` currently requires chaining 6–8 separate commands (`init --scan`, `constitute --scan`, `config set/add`, `agents import`/`sync`, `install-hooks`, `completion`, MCP JSON configuration, and `doctor`). Likewise, auditing an existing setup for teammates or upgrading the globally installed `spechatch` CLI requires remembering multiple separate commands and post-upgrade sync steps.

`E-0005` introduces a dedicated **`spechatch setup`** local command group (`LOCAL_COMMANDS`) composed of three focused, idempotent subcommands:
1. **`spechatch setup wizard`** (and bare `spechatch setup` defaulting to `wizard`) — guided 0-to-hero repository onboarding.
2. **`spechatch setup summarize`** — secret-free onboarding and setup audit snapshot (`text`, `markdown`, `json`).
3. **`spechatch setup self-update`** — safe PyPI version check, install-method auto-detection, `--dry-run` preview, and guided upgrade with post-upgrade sync reminders.

## 2. Scope & Non-Goals

### In Scope (3-Spec Breakdown)

- **Phase A (Spec 1) — `spechatch setup wizard` (and bare `spechatch setup`):**
  - Register `setup` as a top-level command group in `LOCAL_COMMANDS` (alphabetically ordered, documented in `man` / `docs/cli-reference.md` / `README.md`, and wired into shell autocompletion).
  - Introduce a pluggable `WizardPrompter` protocol (`text`, `confirm`, `select`, `multi_select`) in `src/spechatch/wizard.py` with a pure-stdlib ANSI implementation (zero new core dependencies; designed so an optional third-party TUI backend such as `questionary` can be plugged in later without altering wizard flow).
  - Implement an idempotent, Enter-skippable 7-step guided flow orchestrating existing internal functions (no duplicated business logic):
    1. Repo scan & `spechatch.project.yml` (`init --scan` — project name, stack, test runners, canonical entrypoints, locale, strict/advisory mode).
    2. Project constitution (`constitute --scan`).
    3. AI IDE target selection (`Antigravity`, `Cursor`, `Claude Code`, `Copilot`, `Codex`, `Windsurf`, `Cline`, `Roo Code`, `Continue`), optional Universal Agent Compiler (`agents.compiler.enabled` + `gitignore_targets`), and automatic brownfield import offer when legacy IDE rule files are detected.
    4. Optional methodology/tooling skill & rule packs selection + `agents sync`.
    5. Local guardrails & ergonomics: managed Git pre-commit hook (`install-hooks`), optional shell autocompletion hint/install, and copy-paste MCP server JSON snippet (`spechatch mcp`, `--profile core` vs. `full`).
    6. Optional Incubator connection & secrets (`[y/N]`): prompt for `URL` (default `http://127.0.0.1:8787`), optional masked `DATABASE_URL` (default local SQLite or Postgres/Neon/MySQL), optional masked `API_KEY`, and `INCUBATOR_AUTO_SYNC`, persisted safely via `secrets.py` (`0600` + `.gitignore`, never written to `spechatch.project.yml` or echoed in `--dry-run`). When `spechatch[incubator]` is installed and no existing `API_KEY` was entered, optionally offer to run migrations and create the Incubator superuser idempotently (auto-saving the generated `shk_*` key via `secrets.py`).
    7. Optional first spec or architectural decision kickoff, followed by a local health summary (`doctor --skip-remote`) and next-step daily commands (`spechatch status`, `spechatch new spec`, `spechatch verify --staged`).
  - Support `--yes` / `--defaults` (non-interactive 0-to-hero with detected defaults) and `--dry-run` (preview all planned actions without modifying disk), and fail fast with a clear message on non-TTY streams when `--yes` is not passed.
- **Phase B (Spec 2, depends on Phase A) — `spechatch setup summarize`:**
  - Read-only onboarding & setup audit command supporting `--format text|markdown|json` (plus optional `--output <path>`).
  - Summarizes project metadata, detected stack, configured test runners, canonical command entrypoints, AI IDE targets & compiler state, installed skills/rules sync health, Git hook state, active decisions/specs counts, local vs. Incubator configuration, and copy-paste MCP config snippet.
  - Strictly secret-free: never prints API keys, passwords, webhook secrets, or raw database URLs.
- **Phase C (Spec 3, depends on Phase A) — `spechatch setup self-update`:**
  - Queries PyPI (`https://pypi.org/pypi/spechatch/json`, respecting `SPECHATCH_TIMEOUT` from `get_settings()`) to compare the installed version against the latest published release.
  - Auto-detects installation method (`uv tool`, `pipx`, `pip` in virtualenv, or editable local source checkout) and refuses to overwrite editable development checkouts unless explicitly forced or instructed.
  - Supports `--dry-run` (prints the exact upgrade command and version delta without executing), `--yes` (skip interactive confirmation), and `--check` (exit `0` if up to date or `2` / JSON status if an update is available, for scripts/CI).
  - After a successful upgrade (or in `--dry-run` output), reminds the user to run `spechatch agents sync` (to refresh managed skills/rules) and restart any running `spechatch mcp` server process.

### Out of Scope

- Adding third-party TUI dependencies (`questionary`, `rich`, `textual`, `prompt_toolkit`) to core `pyproject.toml` dependencies.
- Adding new MCP tools (the MCP surface remains strictly at 19 tools; `spechatch setup` is a local developer CLI workflow).
- Provisioning cloud infrastructure (`gcloud run deploy`, `fly deploy`, Neon project creation) inside `spechatch setup wizard` (covered by `spechatch incubator init` and `docs/cloud-deployment-guide.md`).
- Breaking existing standalone commands (`spechatch init`, `spechatch constitute`, `spechatch config`, `spechatch agents sync`, `spechatch doctor`).

## 3. Shared Architecture & Contracts

- **Command Group Hierarchy:**
  - `spechatch setup` (defaults to `wizard` when invoked with no subcommand)
  - `spechatch setup wizard [--yes] [--dry-run] [--lang LOCALE]`
  - `spechatch setup summarize [--format text|markdown|json] [--output PATH]`
  - `spechatch setup self-update [--dry-run] [--yes] [--check] [--json]`
- **Pluggable Prompter Contract (`src/spechatch/wizard.py`):**
  - `WizardPrompter` `Protocol` defining `text()`, `confirm()`, `select()`, and `multi_select()`, implemented by `StdlibAnsiPrompter` (pure stdlib + ANSI, TTY-checked, injectable I/O streams for deterministic unit testing).
- **Orchestration Invariant:**
  - Every mutation performed by `spechatch setup wizard` delegates to existing modules (`scanner`, `config`, `agents`, `agent_compiler`, `hooks`, `doctor`) rather than duplicating YAML/Markdown rendering logic.
- **Configuration & Settings Invariant:**
  - All environment/timeout lookups (including PyPI HTTP timeout in `self-update`) go exclusively through `get_settings()` in `src/spechatch/settings.py`.

## 4. Integration Acceptance Criteria

- [x] **AC-1:** **GIVEN** an uninitialized Git repository, **WHEN** a user runs `spechatch setup wizard` (or `spechatch setup --yes`), **THEN** `spechatch.project.yml`, `specs/constitution.md`, configured AI IDE rules/skills, and optional Git hooks are scaffolded idempotently with zero new core dependencies, and `spechatch doctor --skip-remote` passes with 0 errors.
- [x] **AC-2:** **GIVEN** a `spechatch`-initialized repository, **WHEN** a user runs `spechatch setup wizard --dry-run`, **THEN** the planned steps and target files are displayed and zero files on disk are created or modified.
- [x] **AC-3:** **GIVEN** a `spechatch`-initialized repository (including one with secrets configured), **WHEN** a user runs `spechatch setup summarize --format text|markdown|json`, **THEN** a complete onboarding summary including stack, IDE targets, hooks, and MCP snippet is produced with zero secret values leaked.
- [x] **AC-4:** **GIVEN** a `spechatch` installation (mocked PyPI response in tests), **WHEN** a user runs `spechatch setup self-update --dry-run`, **THEN** the command detects the installation method, reports installed vs. latest version and the exact upgrade command without executing it, refuses to clobber editable dev checkouts, and prints post-upgrade `spechatch agents sync` / MCP restart guidance.
