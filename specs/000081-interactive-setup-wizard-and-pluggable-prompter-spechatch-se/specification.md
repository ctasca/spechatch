---
id: '000081'
kind: spec
title: Interactive Setup Wizard and Pluggable Prompter (spechatch setup wizard)
status: done
version: 0.74.0
epic_id: E-0005
authors:
  - ctasca
created: '2026-12-14 08:52'
updated: '2026-12-14 09:12'
files:
  - src/spechatch/wizard.py
  - src/spechatch/cli.py
  - src/spechatch/manpage.py
  - docs/cli-reference.md
  - README.md
tests:
  required: true
  files:
    - tests/test_setup_wizard.py
    - tests/test_readme_docs.py
---

# 000081 — Interactive Setup Wizard and Pluggable Prompter (spechatch setup wizard)

## 1. Intent & Problem

New users adopting `spechatch` currently have to discover and run 6–8 separate commands (`init --scan`, `constitute --scan`, `config`, `agents import`/`sync`, `install-hooks`, `secret put`, `doctor`) to go from a fresh install to a fully configured repository. `spechatch setup wizard` (and bare `spechatch setup`) provides a single, friendly, idempotent 0-to-hero guided setup command with zero new core dependencies, behind a pluggable `WizardPrompter` interface so a richer third-party TUI backend can be added later without changing wizard logic.

## 2. Scope & Non-Goals

### In Scope
- Add top-level `setup` command group to `LOCAL_COMMANDS` in `src/spechatch/cli.py` (alphabetically sorted, documented in `src/spechatch/manpage.py`, `docs/cli-reference.md`, and `README.md`):
  - `spechatch setup` (bare command defaults to `wizard`, accepting `--yes`, `--dry-run`, `--lang`).
  - `spechatch setup wizard [--yes] [--dry-run] [--lang LOCALE]`.
- Create `src/spechatch/wizard.py` containing:
  - `WizardPrompter` `Protocol` (`text`, `secret`, `confirm`, `select`, `multi_select`),
  - `StdlibAnsiPrompter` (pure stdlib + ANSI styling, `NO_COLOR`-aware, `getpass` for secrets, numbered multi-select, injectable I/O streams),
  - `DefaultsPrompter` (non-interactive prompter returning smart defaults for `--yes`),
  - `WizardAction` / `WizardResult` Pydantic models and `run_setup_wizard(...)` orchestrator.
- Implement the idempotent 7-step guided flow delegating to existing internal modules:
  1. **Repo Scan & Project Config:** Scan repository (`scan_repo`), detect existing `spechatch.project.yml`, confirm project name, locale, and mode (`strict`/`advisory`), and write/update `spechatch.project.yml`.
  2. **Project Constitution:** Generate `specs/constitution.md` (skip or refresh if already present).
  3. **AI IDEs, Compiler & Brownfield Import:** Multi-select AI targets, optionally enable Universal Agent Compiler (`agents.compiler.enabled` + `gitignore_targets`), and offer brownfield import if legacy IDE rule files exist.
  4. **Optional Skills & Rule Packs + Sync:** Multi-select curated optional packs and run `sync_skills` / `sync_rules` (or `compile_all_targets` when compiler is enabled).
  5. **Guardrails & MCP Config:** Offer `install_git_hook` when `.git` exists, print optional shell completion tip, and print a copy-paste MCP server JSON snippet (`spechatch mcp`, `--profile core` vs. `full`).
  6. **Optional Incubator Connection & Secrets (`[y/N]`, default `No`):** If enabled, prompt for `URL` (default `http://127.0.0.1:8787`), optional masked `DATABASE_URL` (blank for default local SQLite), optional masked `API_KEY`, and `INCUBATOR_AUTO_SYNC`, persisting via `src/spechatch/secrets.py` (`0600` + `.gitignore`, never written to `spechatch.project.yml`, never echoed in plaintext). When `spechatch[incubator]` is installed and no `API_KEY` was provided (in interactive non-dry-run mode), offer to initialize the database and create an Incubator superuser idempotently (running migrations, skipping cleanly if a superuser already exists, and auto-saving the generated `shk_*` key via `secrets.py`); when `spechatch[incubator]` is not installed, print a one-line install tip instead of failing.
  7. **Summary & Local Health Check:** Run `run_doctor(cwd, skip_remote=True)` (skipped in `--dry-run`) and print a summary of created/updated artifacts plus daily next-step commands (`spechatch status`, `spechatch new spec`, `spechatch verify --staged`).
- Non-TTY safety: fail fast with exit code `1` and an actionable hint when `stdin` is not a TTY and `--yes` is not passed.
- Graceful `KeyboardInterrupt` (`Ctrl+C`) handling exiting with code `130` without a Python traceback.

### Out of Scope
- `spechatch setup summarize` (Phase B, Spec 2 of `E-0005`).
- `spechatch setup self-update` (Phase C, Spec 3 of `E-0005`).
- Adding third-party TUI libraries (`questionary`, `rich`, `textual`) to `pyproject.toml`.
- Provisioning cloud infrastructure (`gcloud run deploy`, `fly deploy`, Neon project creation).

## 3. Acceptance Criteria

- [x] **AC-1:** **GIVEN** an uninitialized repository, **WHEN** `spechatch setup --yes` or `spechatch setup wizard --yes` is executed, **THEN** the command exits with code `0`, creates `spechatch.project.yml`, `specs/constitution.md`, and synced core agent skills/rules idempotently, prints a copy-paste MCP JSON snippet and local health summary, and `spechatch doctor --skip-remote` reports `0` errors.
- [x] **AC-2:** **GIVEN** an uninitialized or initialized repository, **WHEN** `spechatch setup wizard --dry-run --yes` is executed, **THEN** the command exits with code `0`, prints every planned step and target path, and leaves the filesystem completely untouched (0 files created or modified).
- [x] **AC-3:** **GIVEN** an interactive wizard run using a mock `WizardPrompter` where the user opts into Incubator setup and provides `URL`, `DATABASE_URL`, `API_KEY`, and `INCUBATOR_AUTO_SYNC=true`, **WHEN** `run_setup_wizard(...)` executes, **THEN** those values are stored via `secrets.py` (never written into `spechatch.project.yml`) and secret values are masked/omitted from printed summary output.
- [x] **AC-4:** **GIVEN** a non-TTY `stdin` stream without `--yes`, **WHEN** `spechatch setup wizard` is invoked via the CLI, **THEN** the command exits immediately without blocking on `stdin` with exit code `1` and prints an error instructing the user to run in an interactive terminal or pass `--yes`.
- [x] **AC-5:** **GIVEN** a repository that is already initialized with `spechatch.project.yml` and `specs/constitution.md`, **WHEN** `spechatch setup wizard --yes` is re-run, **THEN** existing configuration is preserved idempotently without crashing or corrupting existing specs/decisions.

## 4. Edge Cases, Empty States & Error Handling

- **Non-Git directory:** If `.git` does not exist in `cwd`, Step 5 cleanly skips `install-hooks` with an informational note instead of failing.
- **Ctrl+C (`KeyboardInterrupt`) mid-wizard:** Caught cleanly in CLI handler, printing `Setup cancelled.` to `stderr` and returning exit code `130`.
- **Invalid multi-select / select input:** `StdlibAnsiPrompter` re-prompts on invalid numbers or out-of-range selections rather than crashing; empty input always selects the shown default.
- **Secret redaction in `--dry-run` and summary:** `DATABASE_URL` and `API_KEY` values are never printed in plaintext in dry-run plans or final summaries (`(set, hidden)`).
- **Docs & CLI reference sync:** Regenerate `docs/cli-reference.md` via `uv run --all-extras spechatch man --markdown -o docs/cli-reference.md` and mention `setup` in `README.md` so `tests/test_readme_docs.py` passes cleanly.

## 5. Clarifications / Open Questions

- None — all design decisions (pure stdlib behind `WizardPrompter`, `spechatch setup` command group, opt-in Incubator URL/DB secrets step) were aligned with the maintainer before drafting.
