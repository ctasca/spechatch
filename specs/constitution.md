# spechatch — Project Constitution

<!-- managed-by: spechatch -->

> **Phase 0 Guardrails:** Persistent engineering principles, technology constraints,
> security rules, and quality gates governing all human and AI agent work in `spechatch`.

## 1. Purpose & SDD Principles

- **Specification as Source of Truth:** Define intent (`specification.md`), architecture
  (`plan.md`), and atomic tasks (`tasks.md`) before writing implementation code.
- **Eliminate the Ambiguity Tax:** Resolve edge cases, empty states, and error handling
  during clarification (`spechatch clarify` / `spechatch inspect`) before implementing.
- **Testable Acceptance Criteria:** Express requirements for `epic`, `spec`, `bugfix`, and
  `hotfix` documents as numbered `GIVEN / WHEN / THEN` (BDD) Acceptance Criteria verified by
  automated tests before marking work `done`.
- **Human Orchestration:** AI agents draft and execute bounded tasks; humans review and
  approve phase checkpoints (`approved`, `done`).
- **Architectural Decisions (`DEC-*`) & Lessons (`LL-*`):** Review active decisions, rejected
  alternatives (`specs/decisions` / `spechatch decisions list`), and scoped retrospective lessons
  (`specs/lessons` / `spechatch lessons list`) before editing governed modules.
- **Living Specifications:** Post-merge behavioral changes start by revising the spec first.

## 2. Technology Stack & Tooling

- **Runtime:** Python `>=3.11` (tested on 3.11–3.13; OS-independent including Windows & PowerShell)
- **Core Dependencies:** `pydantic-settings`, `pyyaml` (zero-LLM, zero-extra core CLI)
- **Optional Extras:**
  - `[incubator]`: `fastapi`, `sqlmodel`, `alembic`, `uvicorn`, `psycopg`, `argon2-cffi`
  - `[mcp]`: `mcp` (native stdio MCP server)
  - `[mysql]`: `pymysql`, `cryptography`
- **Package & Build Tooling:** `uv`, `uv_build` (always invoke Python tools via `uv run`)
- **Quality Tooling:** `ruff` (line-length `100`), `mypy`, `pytest`

## 3. Architecture, Offline-First & Cross-Platform Standards

- Keep modules focused, strongly typed (`mypy` clean), and covered by automated tests.
- Prefer explicit Pydantic contracts and schemas over ad-hoc dictionaries or untyped payloads.
- **Offline-First Core CLI:** Local SDD commands (`search`, `understand`, `ask`, `hatch`,
  `verify`, `decisions`, `lessons`, `retro`, `estimate`, `git pr`, `ci pr-comment`, `sandbox`,
  `doctor`) must work offline with zero LLM API keys and zero optional extras installed.
- **Cross-Platform Hygiene:** Normalize repo-relative paths to POSIX (`as_posix()`) and handle
  Windows stdio/encodings cleanly.
- **MCP Surface & Token Budget Guard (`000077`, `000094`, `HF-0016`):** Keep the native MCP
  server compact at **11 tools (`full`) / 5 tools (`core`)** within schema character budgets
  (`<= 18,500` full, `<= 8,500` core) and `>= 20`-char parameter descriptions (Glama TDQS).
- Keep changes scoped to the active spec; avoid unrelated refactors in feature PRs.

## 4. Security & Configuration Guardrails

- Never hardcode secrets, tokens, or credentials in source code, tests, or spec files.
- **Typed Settings Only:** Read all `SPECHATCH_*` runtime environment variables through
  `SpechatchSettings` (`get_settings()` / `load_settings()` in `src/spechatch/settings.py`) —
  never via raw `os.environ` or `os.getenv` — and keep `.env.example` and
  `docs/project-config-reference.md` in sync.
- Validate all external inputs at system boundaries (strict Pydantic frontmatter & CLI validation).
- Mask/redact secrets in security audit, scan, and diagnostic outputs; keep SQLite health pings
  strictly read-only without mutating WAL files or creating databases.

## 5. Canonical Commands & Quality Gates

### `make` (`Makefile`) (strict: always use this entrypoint)

- `make test` — Run test suite
- `make lint` — Run linters and format checks
- `make format` — Auto-fix lint issues and format code
- `make typecheck` — Run static type checking
- `make check` — Run full quality gate (lint, typecheck, test) *(requires user confirmation)*
- `make bump-version` — Bump SemVer across project manifests
- `make build-wheel` — Build Python distribution wheel

### Configured Test Runners

- **pytest:** `uv run --all-extras pytest {targets} --junitxml={report}`

## 6. Spec, Decision & Branching Governance

- **Enforcement Mode:** `strict`
- **Specs Directory:** `specs`
- **Decisions Directory:** `specs/decisions`
- **Lessons Directory:** `specs/lessons`
- **Roadmap File:** `specs/ROADMAP.md`
- **Constitution File:** `specs/constitution.md`
- **Test-Required Kinds:** `epic`, `spec`, `bugfix`, `hotfix`, `code-review`
- **Gitflow & SemVer:** Never work directly on `main` or `develop`; always branch from
  `develop`, bump SemVer via `spechatch_version(action="bump", changelog=True)` (or
  `make bump-version`) before committing, and end commit and `--no-ff` merge subjects with
  `(spec <id>, v<version>)` / `(v<version>)`.
