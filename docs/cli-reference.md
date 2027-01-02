# Complete CLI Reference

Complete reference of every `spechatch` command, nested subcommand, flag, option, example, file, and exit code — generated directly from the live CLI parser (`spechatch man --markdown`).

---

## Global Options

```bash
spechatch [--version] [--config PATH] [--lang LOCALE] <command> [options]
```

| Argument / Option | Description |
| :--- | :--- |
| `--version` | show program's version number and exit |
| `--config` `CONFIG` | Path to spechatch.project.yml (overrides SPECHATCH_CONFIG). |
| `--lang` `LANG` | Locale for generated templates and roadmap (en-US, es-ES, it-IT, fr-FR, de-DE; overrides SPECHATCH_LOCALE and spechatch.project.yml). |
| `--timeout` `SECONDS` | HTTP timeout in seconds for Incubator requests (overrides SPECHATCH_TIMEOUT; default: 30). |

---

## Commands Index

- **Local SDD Commands:** [`agents`](#spechatch-agents) · [`ask`](#spechatch-ask) · [`attest`](#spechatch-attest) · [`board`](#spechatch-board) · [`changelog`](#spechatch-changelog) · [`ci`](#spechatch-ci) · [`clarify`](#spechatch-clarify) · [`completion`](#spechatch-completion) · [`config`](#spechatch-config) · [`constitute`](#spechatch-constitute) · [`create`](#spechatch-create) · [`decisions`](#spechatch-decisions) · [`doctor`](#spechatch-doctor) · [`estimate`](#spechatch-estimate) · [`git`](#spechatch-git) · [`hatch`](#spechatch-hatch) · [`init`](#spechatch-init) · [`inspect`](#spechatch-inspect) · [`install-hooks`](#spechatch-install-hooks) · [`lessons`](#spechatch-lessons) · [`link`](#spechatch-link) · [`man`](#spechatch-man) · [`mcp`](#spechatch-mcp) · [`new`](#spechatch-new) · [`promote`](#spechatch-promote) · [`resolve`](#spechatch-resolve) · [`retro`](#spechatch-retro) · [`revalidate`](#spechatch-revalidate) · [`roadmap`](#spechatch-roadmap) · [`rules`](#spechatch-rules) · [`sandbox`](#spechatch-sandbox) · [`search`](#spechatch-search) · [`secret`](#spechatch-secret) · [`security`](#spechatch-security) · [`setup`](#spechatch-setup) · [`skills`](#spechatch-skills) · [`status`](#spechatch-status) · [`step`](#spechatch-step) · [`test`](#spechatch-test) · [`transition`](#spechatch-transition) · [`understand`](#spechatch-understand) · [`verify`](#spechatch-verify) · [`version`](#spechatch-version)
- **Incubator & Team Commands (optional):** [`admin`](#spechatch-admin) · [`approve`](#spechatch-approve) · [`bootstrap`](#spechatch-bootstrap) · [`claim`](#spechatch-claim) · [`context`](#spechatch-context) · [`epic`](#spechatch-epic) · [`healthcheck`](#spechatch-healthcheck) · [`incubator`](#spechatch-incubator) · [`ping`](#spechatch-ping) · [`revise`](#spechatch-revise) · [`serve`](#spechatch-serve) · [`sync`](#spechatch-sync) · [`webhook`](#spechatch-webhook)

---

## `spechatch admin`

Database-direct operator bootstrap and break-glass recovery commands against SPECHATCH_DATABASE_URL (requires the optional [incubator] extra). All privileged actions are recorded in the auth_audit_events table.

```bash
spechatch admin <init|reset-password|transfer-superuser>
```

### `spechatch admin init`

One-time interactive creation of the initial superuser and human API key.

```bash
spechatch admin init [--username USERNAME] [--full-name FULL_NAME] [--key-name KEY_NAME]
```

| Argument / Option | Description |
| :--- | :--- |
| `--username` `USERNAME` | Superuser username (default prompt). |
| `--full-name` `FULL_NAME` | Superuser full name. |
| `--key-name` `KEY_NAME` | Label for the initial human API key. |

### `spechatch admin reset-password`

Reset a user's password directly in the DB and optionally rotate their API keys.

```bash
spechatch admin reset-password <username> [--rotate-key] [--key-name KEY_NAME]
```

| Argument / Option | Description |
| :--- | :--- |
| `username` | Username to reset. |
| `--rotate-key` | Revoke all existing API keys for this user and mint a fresh one-time key. |
| `--key-name` `KEY_NAME` | Label for the newly rotated API key. |

### `spechatch admin transfer-superuser`

Deactivate a departing superuser (revoking all keys) and promote/create a replacement.

```bash
spechatch admin transfer-superuser [--from FROM_USER] [--to TO_USER] [--full-name FULL_NAME] [--key-name KEY_NAME]
```

| Argument / Option | Description |
| :--- | :--- |
| `--from` `FROM_USER` | *(required)* Departing superuser username. |
| `--to` `TO_USER` | *(required)* Replacement superuser username. |
| `--full-name` `FULL_NAME` | Full name if creating a brand-new replacement user. |
| `--key-name` `KEY_NAME` | Label for the replacement superuser's new API key. |

**Examples:**

```bash
# Interactively create the initial superuser and print a one-time shk_* human API key.
spechatch admin init

# Reset alice's Argon2id password, revoke prior API keys, and mint a fresh shk_* key.
spechatch admin reset-password alice --rotate-key

# Demote and deactivate alice (revoking keys) and promote bob to superuser.
spechatch admin transfer-superuser --from alice --to bob
```

**Relevant Files:**

- `~/.config/spechatch/.env` — Global secret store containing SPECHATCH_DATABASE_URL.

**Exit Codes:** `0` Administrative operation succeeded. · `1` Missing [incubator] extra, superuser lock conflict, or database error.

**See also:** [`spechatch serve`](#spechatch-serve), [`spechatch healthcheck`](#spechatch-healthcheck), [`spechatch secret`](#spechatch-secret)

---

## `spechatch agents`

List, synchronize, or install bundled and marketplace SDD agent skills and rule packs across all targets configured in spechatch.project.yml (antigravity, cursor, claude, codex, copilot). Use `agents market` to discover, pre-install security-scan, install, and update skills from public GitHub repositories or open JSON marketplace indexes.

```bash
spechatch agents <add|catalog|check|import|list|market|pull|push|registry|remove|sync>
```

### `spechatch agents add`

Enable one or more bundled skills and rules in spechatch.project.yml.

```bash
spechatch agents add <NAME...> [--sync] [--global] [--ide CSV] [--target-dir PATH] [--force] [--dry-run]
```

| Argument / Option | Description |
| :--- | :--- |
| `NAME` | Skill or rule pack name(s) to enable. |
| `--sync` | Immediately render and sync the newly enabled files. |
| `--global` | Install bundled skill(s) into user-level global IDE skill directories (no spechatch.project.yml required). |
| `--ide` `CSV` | Global IDE target(s) for --global: auto, all, or comma-separated antigravity,claude,cursor,codex (default: auto). |
| `--target-dir` `PATH` | Explicit destination directory override for --global skill installation. |
| `--force` | Overwrite existing unmanaged files when using --global. |
| `--dry-run` | Preview planned global skill installations without writing files. |

### `spechatch agents catalog`

Browse available bundled skills and rules by tier.

```bash
spechatch agents catalog [--tier {core|methodology|tooling|custom}]
```

| Argument / Option | Description |
| :--- | :--- |
| `--tier` `core`/`methodology`/`tooling`/`custom` | Optional tier filter (core, methodology, tooling, or custom). |

### `spechatch agents check`

Verify compiled agent target files match canonical sources (exit 1 on drift).

```bash
spechatch agents check [--targets TARGETS]
```

| Argument / Option | Description |
| :--- | :--- |
| `--targets` `TARGETS` | Optional comma-separated IDE target override (e.g. cursor,claude,windsurf). |

### `spechatch agents import`

Import brownfield IDE rules and skills into agents.compiler.source_dir.

```bash
spechatch agents import [--from {auto|antigravity|cursor|claude|copilot|windsurf|cline|roo|continue}] [--dry-run] [--force]
```

| Argument / Option | Description |
| :--- | :--- |
| `--from` `auto`/`antigravity`/`cursor`/`claude`/`copilot`/`windsurf`/`cline`/`roo`/`continue` | IDE source to import from (default: auto-detect all known IDEs). |
| `--dry-run` | Preview planned canonical imports without writing any files. |
| `--force` | Overwrite existing canonical files in agents.compiler.source_dir. |

### `spechatch agents list`

Show sync status for configured skills and rules.

```bash
spechatch agents list
```

### `spechatch agents market`

Discover, security-scan, install, and update skills from public GitHub repos or JSON indexes.

```bash
spechatch agents market <install|list|search|update>
```

#### `spechatch agents market install`

Security-scan and install a skill into .spechatch/packs/skills/<name>/.

```bash
spechatch agents market install <source> [skill_name] [--ref REF] [--force] [--sync] [--json]
```

| Argument / Option | Description |
| :--- | :--- |
| `source` | GitHub repo ('owner/repo' or 'owner/repo@ref') or JSON index URL. |
| `skill_name` | Skill name to install (optional when repo contains a single skill). |
| `--ref` `REF` | Branch, tag, or commit SHA override. |
| `--force` | Override pre-install security scan blocks. |
| `--sync` | Immediately sync installed skill across configured IDE targets. |
| `--json` | Emit JSON output. |

#### `spechatch agents market list`

List skills available in a public GitHub repo ('owner/repo') or JSON index URL.

```bash
spechatch agents market list <source> [--ref REF] [--json]
```

| Argument / Option | Description |
| :--- | :--- |
| `source` | GitHub repo ('owner/repo' or 'owner/repo@ref') or JSON index URL. |
| `--ref` `REF` | Branch, tag, or commit SHA override. |
| `--json` | Emit JSON output. |

#### `spechatch agents market search`

Search configured agents.marketplaces (or --source repos) by keyword.

```bash
spechatch agents market search <query> [--source SOURCE] [--json]
```

| Argument / Option | Description |
| :--- | :--- |
| `query` | Keyword to search in skill names and descriptions. |
| `--source` `SOURCE` | Override or specify marketplace source(s) to search (repeatable). |
| `--json` | Emit JSON output. |

#### `spechatch agents market update`

Re-fetch and re-scan installed marketplace skills from their recorded sources.

```bash
spechatch agents market update [skill_name] [--force] [--sync] [--json]
```

| Argument / Option | Description |
| :--- | :--- |
| `skill_name` | Optional single installed skill name to update (updates all when omitted). |
| `--force` | Override pre-install security scan blocks. |
| `--sync` | Immediately re-sync updated skills across configured IDE targets. |
| `--json` | Emit JSON output. |

### `spechatch agents pull`

Pull a versioned org agent pack from the Incubator registry.

```bash
spechatch agents pull <name> [--version VERSION] [--dest DEST] [--sync]
```

| Argument / Option | Description |
| :--- | :--- |
| `name` | Org pack name to pull. |
| `--version` `VERSION` | Specific version to pull (default: latest published version). |
| `--dest` `DEST` | Optional destination directory (default: .spechatch/packs/<name>). |
| `--sync` | Immediately compile/sync agent targets after pulling. |

### `spechatch agents push`

Publish a versioned org agent pack to the Incubator registry (maintainer+).

```bash
spechatch agents push <name> [--version VERSION] [--dir PACK_DIR] [--description DESCRIPTION]
```

| Argument / Option | Description |
| :--- | :--- |
| `name` | Pack name (matches ^[a-z0-9][a-z0-9_-]*$). |
| `--version` `VERSION` | *(required)* SemVer version for the published pack (e.g. 1.0.0). |
| `--dir` `PACK_DIR` | Source directory to package (default: .spechatch/packs/<name>). |
| `--description` `DESCRIPTION` | Optional short description of the org pack. |

### `spechatch agents registry`

List org agent packs published on the Incubator registry.

```bash
spechatch agents registry [--all-versions]
```

| Argument / Option | Description |
| :--- | :--- |
| `--all-versions` | Show all published versions instead of only the latest version per pack. |

### `spechatch agents remove`

Disable one or more bundled skills and rules in spechatch.project.yml.

```bash
spechatch agents remove <NAME...>
```

| Argument / Option | Description |
| :--- | :--- |
| `NAME` | Skill or rule pack name(s) to disable. |

### `spechatch agents sync`

Render and sync configured skills and rules.

```bash
spechatch agents sync [--dry-run] [--diff] [--force] [--targets TARGETS]
```

| Argument / Option | Description |
| :--- | :--- |
| `--dry-run` | Show planned actions without modifying any files. |
| `--diff` | Show unified diffs without modifying any files. |
| `--force` | Overwrite existing unmanaged files. |
| `--targets` `TARGETS` | Optional comma-separated IDE target override when agents.compiler.enabled is true (e.g. cursor,claude). |

**Examples:**

```bash
# Inspect sync status (synced, drifted, missing, unmanaged) for all configured skills and rules.
spechatch agents list

# Preview unified diffs for .agents/, .cursor/, .claude/, CLAUDE.md, and AGENTS.md without writing.
spechatch agents sync --diff

# List all Agent Skills (SKILL.md) published in a public GitHub repository.
spechatch agents market list anthropics/skills

# Security-scan and install a skill into .spechatch/packs/skills/ and sync all IDEs.
spechatch agents market install anthropics/skills pdf --sync
```

**Relevant Files:**

- `spechatch.project.yml` — Defines agents.targets, agents.skills, agents.rule_packs, and agents.marketplaces.
- `.spechatch/packs/skills/` — Installed third-party marketplace skills and provenance manifests.
- `.agents/skills/` — Antigravity SDD skill directories.
- `.cursor/rules/` — Cursor .mdc rule mirrors.
- `CLAUDE.md / AGENTS.md` — Consolidated managed instructions for Claude Code and Codex.

**Exit Codes:** `0` Command succeeded. · `1` Configuration error, validation failure, or runtime error.

**See also:** [`spechatch skills`](#spechatch-skills), [`spechatch rules`](#spechatch-rules), [`spechatch security`](#spechatch-security), [`spechatch mcp`](#spechatch-mcp)

---

## `spechatch approve`

Record an immutable human checkpoint approval for a specification phase (specify, clarify, plan, tasks, or implement) on the Incubator server. Approvals are cryptographically bound to the spec's current content_hash and constitution_hash, and require a human API key when SPECHATCH_AUTH_ENABLED=true.

```bash
spechatch approve <SPEC_ID...> [--phase {specify|clarify|plan|tasks|implement}] [--comment COMMENT]
```

| Argument / Option | Description |
| :--- | :--- |
| `SPEC_ID` | One or more spec IDs to approve (space- or comma-separated). |
| `--phase` `specify`/`clarify`/`plan`/`tasks`/`implement` | *(required)* SDD lifecycle phase being approved. |
| `--comment` `COMMENT` | Optional reviewer note. |

**Examples:**

```bash
# Approve the technical plan for spec 000012 on the Incubator.
spechatch approve 000012 --phase plan

# Record final implementation sign-off with an audit comment.
spechatch approve 000012 --phase implement --comment "Verified tests and migrations"
```

**Exit Codes:** `0` Approval checkpoint recorded. · `1` Spec not found, Incubator unreachable, or 403 Forbidden (non-human API key).

**See also:** [`spechatch revise`](#spechatch-revise), [`spechatch context`](#spechatch-context), [`spechatch verify`](#spechatch-verify)

---

## `spechatch ask`

Deterministic, zero-LLM documentation Q&A against the official locale-aware guides index at https://spechatch.dev[/<lang>]/guides/index.json (supports en-US, it-IT, es-ES, fr-FR with automatic fallback to en-US). Caches the index locally with ETag validation and falls back cleanly to the built-in CLI reference when offline or when --offline is passed.

```bash
spechatch ask <question...> [--locale LOCALE] [--limit LIMIT] [--json] [--offline] [--no-cache]
```

| Argument / Option | Description |
| :--- | :--- |
| `question` | Question or keywords to search across spechatch.dev/guides. |
| `--locale` `LOCALE` | Target locale for the answer (default: en-US; supports en-US, it-IT, es-ES, fr-FR). |
| `--limit` `LIMIT` | Maximum number of ranked sections to return (1-20, default: 5). |
| `--json` | Emit machine-readable JSON output. |
| `--offline` | Skip network requests and search local cache or built-in manpage reference. |
| `--no-cache` | Bypass the local guides index cache and fetch fresh from spechatch.dev. |

**Examples:**

```bash
# Search English guides (default en-US) and print ranked excerpts with links.
spechatch ask "how do I configure sandbox"

# Search the Italian guides index at https://spechatch.dev/it/guides/index.json.
spechatch ask "come configurare sandbox" --locale it-IT

# Emit structured JSON matches for AI agent consumption via the spechatch-ask skill.
spechatch ask "architectural decisions" --json --limit 3

# Search local cache or built-in CLI reference without network access.
spechatch ask "secret put" --offline
```

**Relevant Files:**

- `~/.cache/spechatch/guides-index-<lang>.json` — Local TTL/ETag cache of the fetched spechatch.dev guides index.

**Exit Codes:** `0` Query completed (with zero or more ranked matches). · `1` Invalid query or out-of-range --limit.

**See also:** [`spechatch man`](#spechatch-man), [`spechatch understand`](#spechatch-understand), [`spechatch doctor`](#spechatch-doctor), [`spechatch agents`](#spechatch-agents)

---

## `spechatch attest`

Generate or verify a deterministic, SHA-256-hashed Release Truth Bundle JSON manifest capturing the repository's Single Source of Truth (Git commit/branch, constitution SHA-256, roadmap drift, DEC-* decision hashes, spec content hashes and AC completion counts, verification findings, and optional JUnit/SARIF summaries).

```bash
spechatch attest [--output PATH] [--junit XML] [--sarif SARIF] [--lint-tests] [--version VER] [--verify BUNDLE_JSON] [--json]
```

| Argument / Option | Description |
| :--- | :--- |
| `-o`, `--output` `PATH` | Write the Truth Bundle JSON to PATH (default: print to stdout). |
| `--junit` `XML` | Include JUnit XML test summary in the Truth Bundle (repeatable). |
| `--sarif` `SARIF` | Include SARIF 2.1.0 security scan summary in the Truth Bundle (repeatable). |
| `--lint-tests` | Include polyglot anti-fake-green test linting in the bundle verification section. |
| `--version` `VER` | Override the recorded project version in the Truth Bundle. |
| `--verify` `BUNDLE_JSON` | Verify an existing Truth Bundle JSON for SHA-256 tampering and repo drift. |
| `--json` | Emit machine-readable JSON output when running --verify. |

**Examples:**

```bash
# Emit a deterministic Truth Bundle JSON manifest for the current commit.
spechatch attest -o truth-bundle.json

# Include JUnit test results, SARIF security results, and anti-fake-green lint status.
spechatch attest -o release-truth.json --junit report.xml --sarif scan.sarif --lint-tests

# Verify bundle SHA-256 integrity and assert zero constitution or spec drift.
spechatch attest --verify truth-bundle.json
```

**Exit Codes:** `0` Truth Bundle generated cleanly or --verify passed with zero mismatches. · `1` Invalid JUnit/SARIF input, tampered bundle SHA-256, or repository drift.

**See also:** [`spechatch verify`](#spechatch-verify), [`spechatch test`](#spechatch-test), [`spechatch security`](#spechatch-security), [`spechatch changelog`](#spechatch-changelog)

---

## `spechatch board`

Open the live interactive Spec Board & Dependency Graph ([ Board | Graph | Decisions ]) in your browser. In Incubator mode, exchanges your project-scoped API key for a single-use 30-second launch ticket that sets a project-scoped HttpOnly session cookie (never placing API keys in URLs) and streams real-time SSE updates. Pass --local to preview the exact same zero-XSS static board locally on 127.0.0.1 with zero server.

```bash
spechatch board [--view {board|graph}] [--no-open] [--ttl TTL] [--local] [--port PORT] [--project PROJECT] [--json]
```

| Argument / Option | Description |
| :--- | :--- |
| `--view` `board`/`graph` | Initial view to open (default: board). |
| `--no-open` | Print the launch URL without automatically opening a browser. |
| `--ttl` `TTL` | Browser session duration in seconds (300..86400, default: 7200). |
| `--local` | Serve the Spec Board locally on 127.0.0.1 with zero Incubator server required. |
| `--port` `PORT` | TCP port for --local mode (default: 0 for an automatic free port). |
| `--project` `PROJECT` | Override target Incubator project slug. |
| `--json` | Emit machine-readable JSON output. |

**Examples:**

```bash
# Mint a single-use launch ticket on the Incubator and open the live Spec Board.
spechatch board

# Print a one-time launch URL opening directly in the Dependency Graph view.
spechatch board --view graph --no-open --json

# Serve the interactive Spec Board & Dependency Graph locally on 127.0.0.1.
spechatch board --local
```

**Exit Codes:** `0` Launch URL generated/opened or local preview server exited cleanly. · `1` Missing project config, unreachable Incubator, or unauthorized API key.

**See also:** [`spechatch status`](#spechatch-status), [`spechatch serve`](#spechatch-serve), [`spechatch context`](#spechatch-context), [`spechatch link`](#spechatch-link)

---

## `spechatch bootstrap`

Idempotently seed the Incubator server's monotonic ID counters (highest local ID + 1) and upsert all existing local specs into the project's live roadmap ledger. Run this once when connecting an existing local repository to an Incubator server or after offline local ID creation.

```bash
spechatch bootstrap
```

**Examples:**

```bash
# Seed counters and import all local specs into the Incubator project matching spechatch.project.yml.
spechatch bootstrap

# Bootstrap using an explicit project configuration file.
spechatch --config custom.project.yml bootstrap
```

**Relevant Files:**

- `spechatch.project.yml` — Project slug and counter definitions.

**Exit Codes:** `0` Command succeeded. · `1` Configuration error, validation failure, or runtime error.

**See also:** [`spechatch serve`](#spechatch-serve), [`spechatch roadmap`](#spechatch-roadmap), [`spechatch sync`](#spechatch-sync)

---

## `spechatch changelog`

Generate a deterministic Keep a Changelog Markdown document (or structured JSON) directly from completed, versioned specifications on disk. Releases are ordered by descending SemVer and grouped into Features (spec, epic), Bug Fixes (bugfix, hotfix), and Other.

```bash
spechatch changelog [--version VER] [--output PATH] [--include-unreleased] [--json]
```

| Argument / Option | Description |
| :--- | :--- |
| `--version` `VER` | Render release notes for a single SemVer version (e.g. 0.39.0). |
| `-o`, `--output` `PATH` | Write rendered Markdown to PATH instead of stdout (e.g. CHANGELOG.md). |
| `--include-unreleased` | Include active non-done specs under an [Unreleased] section. |
| `--json` | Emit structured JSON instead of Markdown. |

**Examples:**

```bash
# Render the full changelog across all completed versions to stdout.
spechatch changelog

# Write the deterministic changelog to CHANGELOG.md using UTF-8 LF line endings.
spechatch changelog -o CHANGELOG.md

# Render release notes for a single SemVer version (useful for GitHub Releases).
spechatch changelog --version 0.39.0

# Emit structured JSON including active non-done specs under unreleased.
spechatch changelog --include-unreleased --json
```

**Relevant Files:**

- `spechatch.project.yml` — Project paths and status definitions.
- `CHANGELOG.md` — Common target when passing -o / --output.

**Exit Codes:** `0` Changelog generated successfully. · `1` Configuration error or requested --version has no completed specs.

**See also:** [`spechatch roadmap`](#spechatch-roadmap), [`spechatch verify`](#spechatch-verify), [`spechatch new`](#spechatch-new)

---

## `spechatch ci`

Scaffold a ready-to-run GitHub Actions verification workflow (.github/workflows/spechatch-verify.yml) and generate idempotent Markdown or JSON PR summary reports showing touched specs, Acceptance Criteria (AC) progress, and verification/drift findings.

```bash
spechatch ci <init|pr-comment|summary>
```

### `spechatch ci init`

Scaffold .github/workflows/spechatch-verify.yml for PR verification and commenting.

```bash
spechatch ci init [--provider {github}] [--path PATH] [--branches CSV] [--python-version VER] [--no-remote] [--no-pr-comment] [--force] [--dry-run]
```

| Argument / Option | Description |
| :--- | :--- |
| `--provider` `github` | CI provider template (default: github). |
| `--path` `PATH` | Output workflow path (default: .github/workflows/spechatch-verify.yml). |
| `--branches` `CSV` | Comma-separated trigger branches (default: main,develop). |
| `--python-version` `VER` | Python version for setup-uv (default: 3.11). |
| `--no-remote` | Omit optional Incubator --remote test-health upload wiring. |
| `--no-pr-comment` | Omit the idempotent PR summary comment step and pull-requests: write permission. |
| `--force` | Overwrite an existing workflow file. |
| `--dry-run` | Print the rendered workflow to stdout without writing to disk. |

### `spechatch ci pr-comment`

Render a deterministic, sticky Markdown or JSON PR review comment (000156).

```bash
spechatch ci pr-comment [--base REF] [--lint-tests] [--coverage] [--allow-orphan] [--include-security] [--no-roadmap] [--no-footer] [--markdown] [--json] [--output PATH]
```

| Argument / Option | Description |
| :--- | :--- |
| `--diff`, `--base` `REF` | Git base ref for merge-base diff (e.g. origin/main). |
| `--lint-tests` | Run test-file linting checks during verification. |
| `--coverage` | Include orphan/unspecced source file coverage detection in the PR comment (000159). |
| `--allow-orphan` | Suppress unspecced_code_change findings while still reporting spec coverage. |
| `--include-security` | Include offline security audit summary and findings. |
| `--no-roadmap` | Skip specs/ROADMAP.md drift verification. |
| `--no-footer` | Suppress the SpecHatch attribution footer in Markdown output. |
| `--markdown` | Emit sticky GitHub-Flavored Markdown PR comment (default). |
| `--json` | Emit structured PRCommentReport JSON instead of Markdown. |
| `-o`, `--output` `PATH` | Write rendered PR comment to PATH instead of stdout. |

### `spechatch ci summary`

Verify specs and emit a Markdown or JSON PR summary (touched specs, AC progress, findings).

```bash
spechatch ci summary [--base REF] [--no-roadmap] [--markdown] [--json] [--output PATH]
```

| Argument / Option | Description |
| :--- | :--- |
| `--base` `REF` | Git base ref to diff changed files against (e.g. origin/main). |
| `--no-roadmap` | Skip specs/ROADMAP.md drift verification. |
| `--markdown` | Emit GitHub-Flavored Markdown with idempotent PR comment marker (default). |
| `--json` | Emit structured JSON instead of Markdown. |
| `-o`, `--output` `PATH` | Write rendered summary to PATH in addition to/instead of stdout. |

**Examples:**

```bash
# Scaffold .github/workflows/spechatch-verify.yml with PR commenting and optional Incubator sync.
spechatch ci init

# Preview a standalone GitHub Actions workflow without writing to disk.
spechatch ci init --branches main --no-remote --dry-run

# Verify specs against origin/main and write an idempotent PR summary comment.
spechatch ci summary --base origin/main --markdown -o spechatch-pr-summary.md

# Emit structured JSON with touched specs, AC counts, and verification findings.
spechatch ci summary --json
```

**Relevant Files:**

- `.github/workflows/spechatch-verify.yml` — Default generated GitHub Actions workflow.
- `spechatch.project.yml` — Project paths, test runners, and verification mode.

**Exit Codes:** `0` Workflow scaffolded or CI verification summary passed. · `1` Workflow already exists (without --force) or strict verification failed.

**See also:** [`spechatch verify`](#spechatch-verify), [`spechatch test`](#spechatch-test), [`spechatch install-hooks`](#spechatch-install-hooks), [`spechatch doctor`](#spechatch-doctor)

---

## `spechatch claim`

Acquire, renew, or release a soft advisory TTL lease on a specification in the Incubator so parallel developers or AI agents do not pick up the same spec simultaneously. Expired leases release automatically.

```bash
spechatch claim <SPEC_ID...> [--ttl TTL] [--force] [--release]
```

| Argument / Option | Description |
| :--- | :--- |
| `SPEC_ID` | One or more spec IDs to claim or release (space- or comma-separated). |
| `--ttl` `TTL` | Lease TTL in seconds (default 1800). |
| `--force` | Override an existing active lease. |
| `--release` | Release the active lease on this spec. |

**Examples:**

```bash
# Acquire or renew a 60-minute advisory lease on spec 000015.
spechatch claim 000015 --ttl 3600

# Explicitly release your active lease on spec 000015.
spechatch claim 000015 --release
```

**Exit Codes:** `0` Lease acquired, renewed, or released. · `1` Spec already leased by another actor (use --force to steal) or Incubator unreachable.

**See also:** [`spechatch context`](#spechatch-context), [`spechatch epic`](#spechatch-epic), [`spechatch step`](#spechatch-step)

---

## `spechatch clarify`

Audit a specification for ambiguities (SDD Clarify phase — eliminate the Ambiguity Tax): finds numbered [NEEDS CLARIFICATION] markers, TBD/TODO placeholders, missing or vague GIVEN/WHEN/THEN Acceptance Criteria, and missing Out of Scope sections. Supports interactive (--interactive) or scripted (--answer N=TEXT) resolution with a dated ## Clarifications Q&A log and gated transition to status: clarified (--mark-clarified).

```bash
spechatch clarify <SPEC_ID...> [--interactive] [--answer N=TEXT] [--mark-clarified] [--remote] [--local] [--json]
```

| Argument / Option | Description |
| :--- | :--- |
| `SPEC_ID` | One or more target specification IDs (space- or comma-separated, e.g. 000052 BUG-0001). |
| `--interactive` | Prompt interactively to resolve each [NEEDS CLARIFICATION] marker. |
| `--answer` `N=TEXT` | Resolve marker #N non-interactively (repeatable, e.g. --answer 1='30m TTL'). |
| `--mark-clarified` | Transition frontmatter status to 'clarified' and sync ROADMAP.md once 0 blocking ambiguities remain. |
| `--remote` | Upsert the clarified spec to the Incubator ledger. |
| `--local` | Keep status transition local even when SPECHATCH_INCUBATOR_AUTO_SYNC=true. |
| `--json` | Emit machine-readable JSON clarify report. |

**Examples:**

```bash
# Audit spec 000052 for unresolved ambiguities, vague ACs, and missing sections.
spechatch clarify 000052

# Interactively resolve every [NEEDS CLARIFICATION] marker and promote to clarified.
spechatch clarify 000052 --interactive --mark-clarified

# Resolve marker #1 non-interactively, log Q&A, transition to clarified, and sync roadmap.
spechatch clarify 000052 --answer 1='Use 30m TTL' --mark-clarified

# Emit structured JSON clarify audit output for CI or AI agents.
spechatch clarify 000052 --json
```

**Relevant Files:**

- `specs/<id>-<slug>/specification.md` — Primary specification scanned and updated.
- `specs/ROADMAP.md` — Synchronized when --mark-clarified transitions status.

**Exit Codes:** `0` Specification has 0 blocking ambiguities and is ready for clarified. · `1` Blocking ambiguities remain, invalid spec/marker ID, or configuration error.

**See also:** [`spechatch new`](#spechatch-new), [`spechatch test`](#spechatch-test), [`spechatch verify`](#spechatch-verify), [`spechatch approve`](#spechatch-approve)

---

## `spechatch completion`

Generate or install zero-dependency native shell autocompletion scripts for zsh, bash, or fish derived directly from the live CLI parser. Scripts complete all top-level commands, nested subcommands, option flags, value choices (--lang, --phase, --transport, man <command>, new <kind>), file/directory paths, and live spec/epic IDs from specs/ with instant Tab response.

```bash
spechatch completion <shell> [--install] [--dir PATH]
```

| Argument / Option | Description |
| :--- | :--- |
| `shell` (`zsh`, `bash`, `fish`, `powershell`) | Target shell (zsh, bash, or fish). |
| `--install` | Install the completion script into the shell's user completion directory. |
| `--dir` `PATH` | Custom target directory for --install. |

**Examples:**

```bash
# Activate zsh completions dynamically in the current shell (add to ~/.zshrc).
eval "$(spechatch completion zsh)"

# Install _spechatch into ~/.zsh/completions/ for fpath autoloading.
spechatch completion zsh --install

# Install bash completions into ~/.local/share/bash-completion/completions/spechatch.
spechatch completion bash --install

# Install fish completions into ~/.config/fish/completions/spechatch.fish.
spechatch completion fish --install
```

**Relevant Files:**

- `~/.zsh/completions/_spechatch` — Default zsh completion install target.
- `~/.local/share/bash-completion/completions/spechatch` — Default bash completion install target.
- `~/.config/fish/completions/spechatch.fish` — Default fish completion install target.

**Exit Codes:** `0` Completion script printed or installed successfully. · `1` Unsupported shell or filesystem write error during --install.

**See also:** [`spechatch man`](#spechatch-man), [`spechatch create`](#spechatch-create)

---

## `spechatch config`

Inspect, validate, and edit spechatch.project.yml safely from the CLI without hand-editing YAML. Supports dot-path queries (show, get, path), schema-validated mutations (set, add, remove, unset) with --dry-run and --json, and strict unknown-key detection (validate).

```bash
spechatch config <add|get|path|remove|set|show|unset|validate>
```

### `spechatch config add`

Idempotently append unique values to a list-typed key in spechatch.project.yml.

```bash
spechatch config add <key> <values...> [--dry-run] [--json]
```

| Argument / Option | Description |
| :--- | :--- |
| `key` | List-typed dot-path key (e.g. agents.targets). |
| `values` | One or more values to append. |
| `--dry-run` | Validate without writing to disk. |
| `--json` | Emit JSON output. |

### `spechatch config get`

Read a single dot-path value from spechatch.project.yml.

```bash
spechatch config get <key> [--json]
```

| Argument / Option | Description |
| :--- | :--- |
| `key` | Dot-path key (e.g. locale, agents.compiler.enabled). |
| `--json` | Emit JSON output. |

### `spechatch config path`

Print the resolved path to spechatch.project.yml.

```bash
spechatch config path
```

### `spechatch config remove`

Remove values from a list-typed key in spechatch.project.yml.

```bash
spechatch config remove <key> <values...> [--dry-run] [--json]
```

| Argument / Option | Description |
| :--- | :--- |
| `key` | List-typed dot-path key (e.g. agents.targets). |
| `values` | One or more values to remove. |
| `--dry-run` | Validate without writing to disk. |
| `--json` | Emit JSON output. |

### `spechatch config set`

Validate and set a dot-path key in spechatch.project.yml.

```bash
spechatch config set <key> <value> [--dry-run] [--json]
```

| Argument / Option | Description |
| :--- | :--- |
| `key` | Dot-path key (e.g. agents.compiler.enabled, mode). |
| `value` | New value (YAML/JSON coercion applied by schema type). |
| `--dry-run` | Validate without writing to disk. |
| `--json` | Emit JSON output. |

### `spechatch config show`

Display the validated spechatch.project.yml configuration (or a subtree).

```bash
spechatch config show [--section PATH] [--json]
```

| Argument / Option | Description |
| :--- | :--- |
| `--section` `PATH` | Optional dot-path subtree to display (e.g. agents.compiler, tests). |
| `--json` | Emit JSON output. |

### `spechatch config unset`

Remove a dynamic map entry or reset an optional field to its schema default.

```bash
spechatch config unset <key> [--dry-run] [--json]
```

| Argument / Option | Description |
| :--- | :--- |
| `key` | Dot-path key (e.g. tests.runners.pytest, secret_prefix). |
| `--dry-run` | Validate without writing to disk. |
| `--json` | Emit JSON output. |

### `spechatch config validate`

Validate spechatch.project.yml against the ProjectConfig schema and flag unknown keys.

```bash
spechatch config validate [--json]
```

| Argument / Option | Description |
| :--- | :--- |
| `--json` | Emit JSON output. |

**Examples:**

```bash
# Display only the agents.compiler configuration subtree as YAML.
spechatch config show --section agents.compiler

# Enable the Universal Agent Compiler and validate spechatch.project.yml before writing.
spechatch config set agents.compiler.enabled true

# Idempotently append new IDE targets to agents.targets.
spechatch config add agents.targets windsurf cline

# Validate spechatch.project.yml against ProjectConfig and flag any unknown/typo keys.
spechatch config validate
```

**Relevant Files:**

- `spechatch.project.yml` — Project configuration manifest (override via --config or SPECHATCH_CONFIG).

**Exit Codes:** `0` Command succeeded. · `1` Configuration error, validation failure, or runtime error.

**See also:** [`spechatch init`](#spechatch-init), [`spechatch doctor`](#spechatch-doctor), [`spechatch secret`](#spechatch-secret)

---

## `spechatch constitute`

Generate a starter Phase 0 constitution.md at paths.constitution_file (default specs/constitution.md) grounded in spechatch.project.yml, an optional repository scan, and the active BCP 47 locale. Resolves templates in order: --template > .spechatch/templates/constitution.md > built-in localized renderer.

```bash
spechatch constitute [--scan] [--template TEMPLATE] [--force]
```

| Argument / Option | Description |
| :--- | :--- |
| `--scan` | Scan the repository to pre-populate tech stack details in constitution.md. |
| `--template` `TEMPLATE` | Optional path to a custom constitution Markdown template file. |
| `--force` | Overwrite an existing constitution file. |

**Examples:**

```bash
# Scan repo languages, frameworks, and package managers and write specs/constitution.md.
spechatch constitute --scan

# Regenerate specs/constitution.md using the Italian (it-IT) starter template.
spechatch --lang it-IT constitute --force

# Render constitution.md from a custom Markdown template with {{project}} tokens.
spechatch constitute --template templates/custom-constitution.md --force
```

**Relevant Files:**

- `specs/constitution.md` — Default Phase 0 engineering constitution output.
- `.spechatch/templates/constitution.md` — Optional project-local constitution override.

**Exit Codes:** `0` Command succeeded. · `1` Configuration error, validation failure, or runtime error.

**See also:** [`spechatch init`](#spechatch-init), [`spechatch new`](#spechatch-new), [`spechatch create`](#spechatch-create)

---

## `spechatch context`

Fetch structured project orientation context from the Incubator server, including active specs, active TTL leases, regressed specs, parent epic progress, upstream depends_on specs, active siblings, and local constitution.md SHA-256 hash.

```bash
spechatch context [--spec SPEC_ID] [--json]
```

| Argument / Option | Description |
| :--- | :--- |
| `--spec` `SPEC_ID` | Optional focus spec ID. |
| `--json` | Emit JSON output. |

**Examples:**

```bash
# Show project-wide active specs, active leases, and any regressed specs.
spechatch context

# Output machine-readable orientation context focused on spec 000018.
spechatch context --spec 000018 --json
```

**Exit Codes:** `0` Command succeeded. · `1` Configuration error, validation failure, or runtime error.

**See also:** [`spechatch epic`](#spechatch-epic), [`spechatch claim`](#spechatch-claim), [`spechatch mcp`](#spechatch-mcp)

---

## `spechatch create`

Scaffold high-level project documents and developer tooling outside individual specs, including architecture blueprints ('create blueprint') and collision-free sh-* Makefile shortcut blocks ('create makefile'). Works even before 'spechatch init'.

```bash
spechatch create <blueprint|justfile|makefile>
```

### `spechatch create blueprint`

Create a blueprint Markdown file from a built-in or custom template.

```bash
spechatch create blueprint [--name NAME] [--template TEMPLATE] [--output OUTPUT] [--force]
```

| Argument / Option | Description |
| :--- | :--- |
| `--name` `NAME` | *(required)* Blueprint title/name. |
| `--template` `TEMPLATE` | Optional path to a custom Markdown template file. |
| `--output` `OUTPUT` | Optional output file path (defaults to <slug>-blueprint.md). |
| `--force` | Overwrite an existing blueprint file. |

### `spechatch create justfile`

Generate or append a cross-platform justfile with sh-* spechatch recipes.

```bash
spechatch create justfile [--dir PATH] [--output PATH] [--runner CMD] [--local-only] [--append] [--force] [--dry-run]
```

| Argument / Option | Description |
| :--- | :--- |
| `--dir` `PATH` | Target directory where the justfile will be created (defaults to project root). |
| `--output` `PATH` | Output filename or path (defaults to justfile inside --dir). |
| `--runner` `CMD` | Override spechatch command prefix (auto-detects 'uv run spechatch' or 'spechatch'). |
| `--local-only` | Include only standalone Local SDD recipes (omit Incubator recipes). |
| `--append` | Non-destructively append or update the managed spechatch block in an existing justfile. |
| `--force` | Overwrite an existing justfile completely. |
| `--dry-run` | Preview the rendered justfile without writing to disk. |

### `spechatch create makefile`

Generate or append a Makefile with low-typing sh-* spechatch shortcuts.

```bash
spechatch create makefile [--dir PATH] [--output PATH] [--runner CMD] [--local-only] [--append] [--force]
```

| Argument / Option | Description |
| :--- | :--- |
| `--dir` `PATH` | Target directory where the Makefile will be created (defaults to project root). |
| `--output` `PATH` | Output filename or path (defaults to Makefile inside --dir). |
| `--runner` `CMD` | Override spechatch command prefix (auto-detects 'uv run spechatch' or 'spechatch'). |
| `--local-only` | Include only standalone Local SDD shortcuts (omit Incubator targets). |
| `--append` | Non-destructively append or update the managed spechatch block in an existing Makefile. |
| `--force` | Overwrite an existing Makefile completely. |

**Examples:**

```bash
# Scaffold payments-platform-blueprint.md in the active locale.
spechatch create blueprint --name "Payments Platform"

# Append or idempotently update managed sh-* spechatch shortcuts in your existing Makefile.
spechatch create makefile --append

# Create makefiles/Makefile with standalone Local SDD shortcuts only.
spechatch create makefile --dir makefiles --local-only
```

**Relevant Files:**

- `.spechatch/templates/blueprint.md` — Optional project-local blueprint template override.
- `Makefile` — Default target for 'spechatch create makefile'.

**Exit Codes:** `0` Command succeeded. · `1` Configuration error, validation failure, or runtime error.

**See also:** [`spechatch init`](#spechatch-init), [`spechatch constitute`](#spechatch-constitute), [`spechatch new`](#spechatch-new)

---

## `spechatch decisions`

Manage first-class architectural decision memory across standalone Markdown files (paths.decisions_dir, default specs/decisions/DEC-0001-<slug>.md) and legacy inline spec YAML frontmatter ('decisions:'). Record why an approach was chosen, which alternatives were rejected, which specs it affects, and which file globs it governs. Only 'active' decisions are surfaced automatically by 'spechatch_context' (MCP) so fresh AI agent sessions never revert deliberate engineering choices without polluting prompts with superseded or deprecated history.

```bash
spechatch decisions <add|deprecate|list|show|supersede>
```

### `spechatch decisions add`

Record a new active architectural decision (standalone file by default, or --inline).

```bash
spechatch decisions add [SPEC_ID] [--interactive] [--choice CHOICE] [--reason REASON] [--rejected ALT] [--scope GLOB] [--specs SPEC_IDS] [--id DEC_ID] [--inline] [--version VERSION] [--author HANDLE] [--json] [--remote] [--local]
```

| Argument / Option | Description |
| :--- | :--- |
| `SPEC_ID` | Optional target spec ID (links to standalone decision, or writes inline with --inline). |
| `-i`, `--interactive` | Launch interactive decision wizard with ?keyword scope file picker and live match preview. |
| `--choice` `CHOICE` | The architectural choice made. |
| `--reason` `REASON` | Why this choice was made over alternatives. |
| `--rejected` `ALT` | Rejected alternative (repeatable). |
| `--scope` `GLOB` | Repo-relative path or glob governed by this decision (repeatable). |
| `--specs` `SPEC_IDS` | Affected spec ID(s), comma-separated or repeatable (e.g. --specs 000070,000072). |
| `--id` `DEC_ID` | Explicit decision ID matching counters.decision (auto-allocates DEC-0001 when omitted). |
| `--inline` | Write into the positional SPEC_ID's YAML frontmatter instead of a standalone file. |
| `--version` `VERSION` | Override recorded project version (auto-detected when omitted). |
| `--author` `HANDLE` | Override decision author handle. |
| `--json` | Output created decision as JSON. |
| `--remote` | Allocate decision ID atomically and sync to the Incubator server. |
| `--local` | Force strictly local mode even when SPECHATCH_INCUBATOR_AUTO_SYNC=true. |

### `spechatch decisions deprecate`

Mark an existing decision as deprecated without a replacement decision.

```bash
spechatch decisions deprecate <DEC_ID> [--reason REASON] [--json] [--remote] [--local]
```

| Argument / Option | Description |
| :--- | :--- |
| `DEC_ID` | Decision ID to deprecate. |
| `--reason` `REASON` | Optional reason explaining why the decision is being deprecated. |
| `--json` | Output updated decision as JSON. |
| `--remote` | Sync updated decision status to the Incubator server. |
| `--local` | Force strictly local mode even when SPECHATCH_INCUBATOR_AUTO_SYNC=true. |

### `spechatch decisions list`

List architectural decisions across specs (defaults to active only).

```bash
spechatch decisions list [--status {active|superseded|deprecated|all}] [--file PATH] [--spec SPEC_ID] [--json]
```

| Argument / Option | Description |
| :--- | :--- |
| `--status` `active`/`superseded`/`deprecated`/`all` | Filter by decision status (default: active). |
| `--file` `PATH` | Show decisions whose scope matches PATH (including project-wide decisions). |
| `--spec` `SPEC_ID` | Filter decisions belonging to a specific spec ID. |
| `--json` | Output matching decisions as JSON. |

### `spechatch decisions show`

Display full details, rationale, and live matched repo files for a decision.

```bash
spechatch decisions show <DEC_ID> [--json]
```

| Argument / Option | Description |
| :--- | :--- |
| `DEC_ID` | Decision ID (e.g. DEC-0001). |
| `--json` | Output decision details and matched files as JSON. |

### `spechatch decisions supersede`

Mark an existing decision as superseded by a newer decision ID.

```bash
spechatch decisions supersede <DEC_ID> [--by NEW_DEC_ID] [--json] [--remote] [--local]
```

| Argument / Option | Description |
| :--- | :--- |
| `DEC_ID` | Decision ID to supersede. |
| `--by` `NEW_DEC_ID` | *(required)* Replacement decision ID. |
| `--json` | Output updated decision as JSON. |
| `--remote` | Sync updated decision status to the Incubator server. |
| `--local` | Force strictly local mode even when SPECHATCH_INCUBATOR_AUTO_SYNC=true. |

**Examples:**

```bash
# List all active architectural decisions across standalone files and specs.
spechatch decisions list

# Inspect full rationale, affected specs, and live matched repo files for DEC-0001.
spechatch decisions show DEC-0001

# Launch the interactive decision wizard with ?keyword scope file picker and live glob match preview.
spechatch decisions add -i

# Create a standalone decision file with an auto-allocated DEC-0001 ID.
spechatch decisions add --choice "Use pydantic-settings" --rejected "Direct os.getenv()" --reason "Typed validation and test isolation" --scope "src/spechatch/**" --specs 000070,000073

# Record a decision inline inside a spec's YAML frontmatter.
spechatch decisions add 000070 --inline --choice "Use pydantic-settings" --reason "Inline legacy mode"

# Mark DEC-0001 as superseded by DEC-0002 so fresh agent sessions stop obeying the obsolete choice.
spechatch decisions supersede DEC-0001 --by DEC-0002

# Mark DEC-0001 as deprecated without a replacement decision.
spechatch decisions deprecate DEC-0001 --reason "Legacy adapter removed"
```

**Relevant Files:**

- `specs/decisions/DEC-*.md` — Standalone architectural decision documents (default).
- `.spechatch/templates/decision.md` — Optional project-specific decision Markdown template.
- `specs/**/specification.md` — Legacy inline YAML frontmatter 'decisions:' list.

**Exit Codes:** `0` Decision command succeeded. · `1` Unknown spec/decision ID, malformed counter ID, duplicate ID, or validation error.

**See also:** [`spechatch context`](#spechatch-context), [`spechatch status`](#spechatch-status), [`spechatch verify`](#spechatch-verify), [`spechatch doctor`](#spechatch-doctor), [`spechatch roadmap`](#spechatch-roadmap)

---

## `spechatch doctor`

Run a read-only, single-command diagnostic audit of this spechatch workspace. Checks spechatch.project.yml validity, constitution.md presence, spec & roadmap verification, managed git pre-commit hook status, agent skills/rules sync drift, secret file permissions (0600) and environment summary (without ever printing secret values), installed shell completions and man pages, and live Incubator HTTP/DB health.

```bash
spechatch doctor [--skip-remote] [--timeout TIMEOUT] [--strict] [--tokens] [--token-budget N] [--json]
```

| Argument / Option | Description |
| :--- | :--- |
| `--skip-remote` | Skip the Incubator HTTP/DB health probe (for offline workspaces). |
| `--timeout` `TIMEOUT` | HTTP timeout in seconds for the Incubator probe (default: 5.0). |
| `--strict` | Treat warnings as failures (exit code 1). |
| `--tokens` | Measure static per-session AI context token footprint (rules, skill frontmatter, global decisions, MCP schemas). |
| `--token-budget` `N` | Warn when always-on workspace context exceeds N estimated tokens (implies --tokens; default: 4000). |
| `--json` | Print diagnostic report as machine-readable JSON. |

**Examples:**

```bash
# Run all 8 workspace diagnostic checks and print actionable hints for any warnings.
spechatch doctor

# Run offline local diagnostics and emit a machine-readable JSON report.
spechatch doctor --skip-remote --json

# Fail with exit code 1 on any warning as well as any error (ideal for CI checks).
spechatch doctor --strict

# Measure static per-session AI context token footprint (rules, skills, decisions, MCP schemas).
spechatch doctor --tokens --skip-remote
```

**Exit Codes:** `0` No errors detected (and no warnings when --strict is set). · `1` One or more errors detected (or warnings when --strict is set).

**See also:** [`spechatch verify`](#spechatch-verify), [`spechatch healthcheck`](#spechatch-healthcheck), [`spechatch agents`](#spechatch-agents), [`spechatch install-hooks`](#spechatch-install-hooks)

---

## `spechatch epic`

Inspect multi-spec Epic initiatives tracked in the Incubator. Displays dynamically computed roll-up progress (done/total, active, ready, blocked, derived_status) and lists unblocked, unleased child specs ready for parallel dispatch.

```bash
spechatch epic <next|status>
```

### `spechatch epic next`

List unblocked child specs ready next.

```bash
spechatch epic next <epic_id> [--remote] [--local]
```

| Argument / Option | Description |
| :--- | :--- |
| `epic_id` | Epic ID (e.g. E-0001). |
| `--remote` | Query unblocked, unleased child specs from the Incubator server. |
| `--local` | Compute ready child specs locally even when SPECHATCH_INCUBATOR_AUTO_SYNC=true. |

### `spechatch epic status`

Show dynamic progress roll-up for an epic.

```bash
spechatch epic status <epic_id> [--remote] [--local]
```

| Argument / Option | Description |
| :--- | :--- |
| `epic_id` | Epic ID (e.g. E-0001). |
| `--remote` | Query live epic progress from the Incubator server. |
| `--local` | Compute epic progress locally even when SPECHATCH_INCUBATOR_AUTO_SYNC=true. |

**Examples:**

```bash
# Display roll-up progress and derived status for epic E-0001.
spechatch epic status E-0001

# List child specs whose upstream depends_on are complete and have no active lease.
spechatch epic next E-0001
```

**Exit Codes:** `0` Command succeeded. · `1` Configuration error, validation failure, or runtime error.

**See also:** [`spechatch context`](#spechatch-context), [`spechatch claim`](#spechatch-claim), [`spechatch new`](#spechatch-new)

---

## `spechatch estimate`

Offline-first Fibonacci complexity estimation helper for specs, epics, bugfixes, and hotfixes. Supports setting strict Fibonacci cards (1, 2, 3, 5, 8, 13, 21) with split warnings at >= 13, rolling up `[N]` task tags from `tasks.md` via `--from-tasks`, clearing estimates, and listing shipped calibration anchors for Human-AI Planning Poker (`spechatch-planning-poker`).

```bash
spechatch estimate <target> [points] [--from-tasks] [--clear] [--no-sync] [--json] [--config CONFIG]
```

| Argument / Option | Description |
| :--- | :--- |
| `target` | Spec/epic ID (e.g. '000145'), 'calibrate', or 'clear'. |
| `points` | Fibonacci complexity card (1, 2, 3, 5, 8, 13, 21), or spec ID when target is 'clear'. |
| `--from-tasks` | Sum optional [N] Fibonacci task tags from tasks.md and round up to the nearest Fibonacci card. |
| `--clear` | Remove the estimate field from the target spec's frontmatter. |
| `--no-sync` | Skip automatic specs/ROADMAP.md regeneration after updating the estimate. |
| `--json` | Emit structured JSON output. |
| `--config` `CONFIG` | Path to spechatch.project.yml (default: spechatch.project.yml). |

**Examples:**

```bash
# Assign a 5-point Fibonacci complexity estimate to spec 000145 and sync ROADMAP.md.
spechatch estimate 000145 5

# Sum `[N]` task point tags in tasks.md and persist the nearest Fibonacci card.
spechatch estimate 000145 --from-tasks

# List completed estimated specs grouped by Fibonacci card as Planning Poker anchors.
spechatch estimate calibrate --json

# Remove the `estimate:` field from spec 000145 frontmatter.
spechatch estimate clear 000145
```

**Relevant Files:**

- `specs/ROADMAP.md` — Conditionally displays a localized Points column when estimates exist.

**Exit Codes:** `0` Estimate updated, cleared, or calibration anchors printed successfully. · `1` Invalid Fibonacci card, missing spec, no task point tags, or config error.

**See also:** [`spechatch roadmap`](#spechatch-roadmap), [`spechatch retro`](#spechatch-retro), [`spechatch skills`](#spechatch-skills)

---

## `spechatch git`

Offline-first Git workflow helpers grounded in local SpecHatch metadata. Currently provides `spechatch git pr` to generate deterministic, template-backed Pull Request titles and ready-to-paste Markdown descriptions from a Git branch range (`--from-branch` -> `--to-branch`) using either `{{placeholder}}` templates or plain Markdown templates such as `.github/PULL_REQUEST_TEMPLATE.md`.

```bash
spechatch git <pr>
```

### `spechatch git pr`

Generate a deterministic PR title and template-driven PR description from a Git branch range.

```bash
spechatch git pr [--title] [--description] [--from-branch FROM_BRANCH] [--to-branch TO_BRANCH] [--template TEMPLATE] [--no-auto-check] [--output OUTPUT] [--json] [--lang LANG] [--config CONFIG]
```

| Argument / Option | Description |
| :--- | :--- |
| `--title` | Output only the suggested PR title (when omitted along with --description, outputs both). |
| `--description` | Output only the rendered PR description Markdown (when omitted along with --title, outputs both). |
| `--from-branch` `FROM_BRANCH` | Source branch or Git ref (default: git.default_from_branch or current HEAD branch). |
| `--to-branch` `TO_BRANCH` | Target base branch or Git ref (default: git.default_merge_branch for feature branches, git.default_base_branch from merge branch, or auto-detected). |
| `--template` `TEMPLATE` | Path to a PR description template file (overrides git.pr_template). |
| `--no-auto-check` | Keep template checklist items unchecked (- [ ]) instead of auto-checking (- [x]). |
| `-o`, `--output` `OUTPUT` | Write the generated PR output to a UTF-8 file instead of stdout. |
| `--json` | Emit structured JSON output instead of Markdown/text. |
| `--lang` `LANG` | Locale override for the built-in fallback PR template (e.g. en-US, it-IT, es-ES, fr-FR, de-DE). |
| `--config` `CONFIG` | Path to spechatch.project.yml (default: spechatch.project.yml). |

**Examples:**

```bash
# Output both the suggested PR title and ready-to-paste description for the current branch into the configured base branch.
spechatch git pr

# Generate only the Markdown PR description for a release PR from develop into main.
spechatch git pr --description --from-branch develop --to-branch main

# Output only the single-line PR title (pipe-friendly across macOS, Linux, and Windows).
spechatch git pr --title

# Render using a custom template and write UTF-8 Markdown to pr.md.
spechatch git pr --description --template .spechatch/templates/release-pr.md -o pr.md
```

**Relevant Files:**

- `spechatch.project.yml` — Optional `git:` defaults (default_base_branch, default_merge_branch, pr_template, auto_check_checklist).
- `.github/PULL_REQUEST_TEMPLATE.md` — Auto-discovered default Markdown PR template when configured or present.

**Exit Codes:** `0` PR title and/or description generated successfully. · `1` Not a Git repository, invalid branch/ref, missing template, or config error.

**See also:** [`spechatch verify`](#spechatch-verify), [`spechatch roadmap`](#spechatch-roadmap), [`spechatch changelog`](#spechatch-changelog), [`spechatch link`](#spechatch-link)

---

## `spechatch hatch`

Deterministic, zero-LLM brownfield surface discovery and starter draft spec scaffolding for existing codebases. Inspects Python (stdlib AST), TypeScript/JavaScript, Go, Rust, and PHP modules for HTTP routes, CLI commands, data models, public symbols, and correlated test files. Runs read-only by default; pass --write, --all, or -i to scaffold draft specs with pre-linked tests.paths and targeted [NEEDS CLARIFICATION] markers.

```bash
spechatch hatch [paths] [--write] [--all] [--interactive] [--dry-run] [--force] [--epic EPIC_ID] [--lang LANG] [--json] [--limit LIMIT] [--lang-filter LANG_FILTER]
```

| Argument / Option | Description |
| :--- | :--- |
| `paths` | Optional file or directory paths within the repository to inspect. |
| `--write` | Scaffold draft specs on disk for discovered candidates. |
| `--all` | Scaffold draft specs for all discovered candidates (respects --limit and --dry-run). |
| `-i`, `--interactive` | Interactively choose which discovered candidates to hatch into draft specs. |
| `--dry-run` | Preview discovered candidates or planned spec creations without writing files. |
| `--force` | Re-hatch candidates even if an existing spec already records them in hatched_from. |
| `--epic` `EPIC_ID` | Optional parent epic ID (e.g. E-0001) to attach hatched specs under. |
| `--lang` `LANG` | Optional BCP 47 locale override for hatched specs. |
| `--json` | Emit machine-readable JSON discovery or hatch summary report. |
| `--limit` `LIMIT` | Maximum number of ranked candidates to return or hatch. |
| `--lang-filter` `LANG_FILTER` | Filter discovery to a single language (python, typescript, go, rust, php). |

**Examples:**

```bash
# Preview ranked starter-spec candidates across the current repository.
spechatch hatch --dry-run

# Scaffold draft specs for discovered modules under src/payments and sync ROADMAP.md.
spechatch hatch src/payments --write

# Interactively select from the top 10 discovered candidates to hatch into draft specs.
spechatch hatch -i --limit 10

# Preview all PHP (Laravel/Symfony) draft specs that would be created without writing.
spechatch hatch --lang-filter php --all --dry-run
```

**Exit Codes:** `0` Discovery or scaffolding completed cleanly. · `1` Invalid target path, uninitialized repo in write mode, or invalid flag value.

**See also:** [`spechatch setup`](#spechatch-setup), [`spechatch new`](#spechatch-new), [`spechatch clarify`](#spechatch-clarify), [`spechatch inspect`](#spechatch-inspect)

---

## `spechatch healthcheck`

Probe Incubator server availability, version, auth mode, and live database latency (executing SELECT 1 via GET /api/spechatch/v1/health). Works against local 'spechatch serve', Docker containers, and remote deployments. Pass --db to ping SPECHATCH_DATABASE_URL directly without a running server (ideal for waking scale-to-zero Neon databases).

```bash
spechatch healthcheck [--db] [--timeout TIMEOUT] [--json]
```

| Argument / Option | Description |
| :--- | :--- |
| `--db` | Ping SPECHATCH_DATABASE_URL directly (SELECT 1) without requiring a running server. |
| `--timeout` `TIMEOUT` | HTTP request timeout in seconds (default: 15.0 for scale-to-zero DB wakeups). |
| `--json` | Print healthcheck results as machine-readable JSON. |

**Examples:**

```bash
# Probe the running Incubator server and its backing database at SPECHATCH_URL.
spechatch healthcheck

# Ping SPECHATCH_DATABASE_URL directly (SELECT 1) and emit JSON latency metrics.
spechatch healthcheck --db --json

# Allow up to 30 seconds for a sleeping serverless database to wake up.
spechatch healthcheck --timeout 30
```

**Exit Codes:** `0` Server and database (or direct database ping) responded healthy. · `1` Server unreachable, database degraded (HTTP 503), or missing [incubator] extra for --db.

**See also:** [`spechatch ping`](#spechatch-ping), [`spechatch serve`](#spechatch-serve), [`spechatch admin`](#spechatch-admin)

---

## `spechatch incubator`

Scaffold PyPI-based Docker deployment files (init) and manage Incubator users, API keys, projects, per-project RBAC memberships, and audit logs over HTTP (user, key, project, member, audit).

```bash
spechatch incubator <audit|init|key|member|project|user>
```

### `spechatch incubator audit`

View recent Incubator auth & admin audit events (superuser).

```bash
spechatch incubator audit [--limit LIMIT] [--json]
```

| Argument / Option | Description |
| :--- | :--- |
| `--limit` `LIMIT` | Maximum audit events to fetch (default: 50). |
| `--json` | Emit JSON output. |

### `spechatch incubator init`

Generate a PyPI-based Dockerfile and .dockerignore for self-hosting the Incubator.

```bash
spechatch incubator init [--path DIR] [--filename NAME] [--version VER] [--force]
```

| Argument / Option | Description |
| :--- | :--- |
| `--path` `DIR` | Target directory for generated Docker files (defaults to current working directory). |
| `--filename` `NAME` | Dockerfile name to create (default: Dockerfile; e.g. Dockerfile.spechatch). |
| `--version` `VER` | Pin spechatch PyPI version in the Dockerfile (default: installed version; or 'latest'). |
| `--force` | Overwrite existing Dockerfile and .dockerignore if present. |

### `spechatch incubator key`

Manage Incubator API keys (shk_*).

```bash
spechatch incubator key <create|list|revoke>
```

#### `spechatch incubator key create`

Mint a new API key (shown once).

```bash
spechatch incubator key create <user> [--name NAME] [--actor-type {human|agent|ci}] [--scopes SCOPES] [--expires-days EXPIRES_DAYS] [--json]
```

| Argument / Option | Description |
| :--- | :--- |
| `user` | User ID (usr_*) or username. |
| `--name` `NAME` | *(required)* Descriptive label for the API key. |
| `--actor-type` `human`/`agent`/`ci` | Actor type (default: human; approvals require human). |
| `--scopes` `SCOPES` | Optional comma-separated scope subset (e.g. projects:create). |
| `--expires-days` `EXPIRES_DAYS` | Optional key expiration in days (1-365). |
| `--json` | Emit JSON output. |

#### `spechatch incubator key list`

List API keys for a user.

```bash
spechatch incubator key list <user> [--json]
```

| Argument / Option | Description |
| :--- | :--- |
| `user` | User ID (usr_*) or username. |
| `--json` | Emit JSON output. |

#### `spechatch incubator key revoke`

Revoke an API key immediately.

```bash
spechatch incubator key revoke <key_id>
```

| Argument / Option | Description |
| :--- | :--- |
| `key_id` | API key ID (key_*). |

### `spechatch incubator member`

Manage per-project RBAC memberships (maintainer+/owner/superuser).

```bash
spechatch incubator member <add|list|remove>
```

#### `spechatch incubator member add`

Assign or update a user's role on a project.

```bash
spechatch incubator member add <project> <user> [--role {owner|maintainer|developer|viewer}] [--json]
```

| Argument / Option | Description |
| :--- | :--- |
| `project` | Project slug. |
| `user` | User ID (usr_*) or username. |
| `--role` `owner`/`maintainer`/`developer`/`viewer` | *(required)* Project-scoped role to grant. |
| `--json` | Emit JSON output. |

#### `spechatch incubator member list`

List members of a project.

```bash
spechatch incubator member list <project> [--json]
```

| Argument / Option | Description |
| :--- | :--- |
| `project` | Project slug. |
| `--json` | Emit JSON output. |

#### `spechatch incubator member remove`

Remove a user from a project.

```bash
spechatch incubator member remove <project> <user>
```

| Argument / Option | Description |
| :--- | :--- |
| `project` | Project slug. |
| `user` | User ID (usr_*) or username. |

### `spechatch incubator project`

Manage Incubator projects.

```bash
spechatch incubator project <activate|create|deactivate|list|show|update>
```

#### `spechatch incubator project activate`

Reactivate an archived project (owner/superuser).

```bash
spechatch incubator project activate <slug> [--json]
```

| Argument / Option | Description |
| :--- | :--- |
| `slug` | Project slug. |
| `--json` | Emit JSON output. |

#### `spechatch incubator project create`

Create a new project (superuser).

```bash
spechatch incubator project create <slug> [--name NAME] [--description DESCRIPTION] [--json]
```

| Argument / Option | Description |
| :--- | :--- |
| `slug` | Unique lowercase project slug (e.g. my-app). |
| `--name` `NAME` | Display name (defaults to slug). |
| `--description` `DESCRIPTION` | Optional project description. |
| `--json` | Emit JSON output. |

#### `spechatch incubator project deactivate`

Deactivate/archive a project (owner/superuser).

```bash
spechatch incubator project deactivate <slug> [--json]
```

| Argument / Option | Description |
| :--- | :--- |
| `slug` | Project slug. |
| `--json` | Emit JSON output. |

#### `spechatch incubator project list`

List accessible projects.

```bash
spechatch incubator project list [--json]
```

| Argument / Option | Description |
| :--- | :--- |
| `--json` | Emit JSON output. |

#### `spechatch incubator project show`

Show details for a project.

```bash
spechatch incubator project show <slug> [--json]
```

| Argument / Option | Description |
| :--- | :--- |
| `slug` | Project slug. |
| `--json` | Emit JSON output. |

#### `spechatch incubator project update`

Update a project's name, description, or status (owner/superuser).

```bash
spechatch incubator project update <slug> [--name NAME] [--description DESCRIPTION] [--active] [--inactive] [--json]
```

| Argument / Option | Description |
| :--- | :--- |
| `slug` | Project slug. |
| `--name` `NAME` | Updated display name. |
| `--description` `DESCRIPTION` | Updated description. |
| `--active` | Mark project active. |
| `--inactive` | Mark project inactive. |
| `--json` | Emit JSON output. |

### `spechatch incubator user`

Manage Incubator user accounts (superuser).

```bash
spechatch incubator user <activate|create|deactivate|list|update>
```

#### `spechatch incubator user activate`

Activate a deactivated user account.

```bash
spechatch incubator user activate <user> [--json]
```

| Argument / Option | Description |
| :--- | :--- |
| `user` | User ID (usr_*) or username. |
| `--json` | Emit JSON output. |

#### `spechatch incubator user create`

Create a new user account.

```bash
spechatch incubator user create <username> [--full-name FULL_NAME] [--role {member|superuser}] [--password PASSWORD] [--json]
```

| Argument / Option | Description |
| :--- | :--- |
| `username` | Unique username. |
| `--full-name` `FULL_NAME` | Optional display name. |
| `--role` `member`/`superuser` | Global user role (default: member). |
| `--password` `PASSWORD` | Initial password (prompted securely via getpass if omitted). |
| `--json` | Emit JSON output. |

#### `spechatch incubator user deactivate`

Deactivate a user account (blocks last active superuser).

```bash
spechatch incubator user deactivate <user> [--json]
```

| Argument / Option | Description |
| :--- | :--- |
| `user` | User ID (usr_*) or username. |
| `--json` | Emit JSON output. |

#### `spechatch incubator user list`

List all user accounts.

```bash
spechatch incubator user list [--json]
```

| Argument / Option | Description |
| :--- | :--- |
| `--json` | Emit JSON output. |

#### `spechatch incubator user update`

Update a user's profile, role, or status.

```bash
spechatch incubator user update <user> [--full-name FULL_NAME] [--role {member|superuser}] [--active] [--inactive] [--json]
```

| Argument / Option | Description |
| :--- | :--- |
| `user` | User ID (usr_*) or username. |
| `--full-name` `FULL_NAME` | Updated display name. |
| `--role` `member`/`superuser` | Updated global role. |
| `--active` | Mark user active. |
| `--inactive` | Mark user inactive. |
| `--json` | Emit JSON output. |

**Examples:**

```bash
# Generate Dockerfile.spechatch alongside an existing project Dockerfile.
spechatch incubator init --filename Dockerfile.spechatch

# Create a new Incubator user account (superuser only).
spechatch incubator user create alice --role member

# Mint a one-time shk_* API key for alice.
spechatch incubator key create alice --name laptop --actor-type human

# Create a new project on the Incubator (superuser only).
spechatch incubator project create billing --name 'Billing API'

# Grant alice the developer role on the billing project.
spechatch incubator member add billing alice --role developer

# Inspect the 25 most recent auth/admin audit events (superuser only).
spechatch incubator audit --limit 25
```

**Relevant Files:**

- `Dockerfile` — PyPI-based non-root container image generated by `incubator init`.
- `.dockerignore` — Excludes VCS, virtualenvs, and local .env secrets from builds.

**Exit Codes:** `0` Operation succeeded. · `1` Permission denied (403), conflict (409), invalid arguments, or server unreachable.

**See also:** [`spechatch serve`](#spechatch-serve), [`spechatch admin`](#spechatch-admin), [`spechatch healthcheck`](#spechatch-healthcheck)

---

## `spechatch init`

Generate spechatch.project.yml in the repository root with paths, spec kinds, monotonic counters, default BCP 47 locale, statuses, agent targets, and optional auto-detected test runners and Makefile entrypoints.

```bash
spechatch init [--scan] [--force] [--project PROJECT] [--lang INIT_LANG] [--auto-packs] [--packs NAMES]
```

| Argument / Option | Description |
| :--- | :--- |
| `--scan` | Scan the repository to pre-populate project metadata, runners, and entrypoints. |
| `--force` | Overwrite an existing spechatch.project.yml. |
| `--project` `PROJECT` | Explicit project slug (defaults to scanned name or directory name). |
| `--lang` `INIT_LANG` | Default project locale written to spechatch.project.yml (en-US, es-ES, it-IT, fr-FR, de-DE). |
| `--auto-packs` | Automatically enable stack-detected Tier 2 rule packs (use with --scan). |
| `--packs` `NAMES` | Comma-separated bundled skills or rule packs to enable in spechatch.project.yml. |

**Examples:**

```bash
# Scan the repository for languages, Makefile targets, and test runners to pre-populate config.
spechatch init --scan

# Create spechatch.project.yml with project slug 'acme-api' and Italian (it-IT) templates.
spechatch init --project acme-api --lang it-IT
```

**Relevant Files:**

- `spechatch.project.yml` — Primary repository configuration file.

**Exit Codes:** `0` Command succeeded. · `1` Configuration error, validation failure, or runtime error.

**See also:** [`spechatch constitute`](#spechatch-constitute), [`spechatch agents`](#spechatch-agents), [`spechatch create`](#spechatch-create)

---

## `spechatch inspect`

Inspect one or all specifications for structural conformance against their configured templates (honoring custom overrides in paths.templates_dir first, then built-in localized templates). Verifies required sibling artifacts, frontmatter keys, H2 section headings (normalizing optional numbering), and unfilled template boilerplate.

```bash
spechatch inspect [SPEC_ID] [--kind KIND] [--active-only] [--strict] [--lang LANG] [--json]
```

| Argument / Option | Description |
| :--- | :--- |
| `SPEC_ID` | Optional spec ID(s) to inspect (space- or comma-separated). Inspects all when omitted. |
| `--kind` `KIND` | Filter inspection to a specific spec kind (e.g. spec, bugfix, hotfix, epic). |
| `--active-only` | Skip terminal/closed specs (done, archived, rejected, deprecated). |
| `--strict` | Treat warnings (such as unfilled template placeholders) as failures. |
| `--lang` `LANG` | Override template locale for inspection (e.g. en-US, it-IT, es-ES, fr-FR, de-DE). |
| `--json` | Emit machine-readable JSON template conformance report. |

**Examples:**

```bash
# Inspect spec 000055 against its configured template.
spechatch inspect 000055

# Inspect all non-closed specs and fail on warnings like unfilled placeholders.
spechatch inspect --active-only --strict

# Inspect all bugfix specs and emit structured JSON conformance output.
spechatch inspect --kind bugfix --json
```

**Relevant Files:**

- `.spechatch/templates/` — Optional project template overrides inspected before built-ins.
- `specs/` — Specification files checked for template conformance.

**Exit Codes:** `0` All inspected specs conform to their configured templates. · `1` One or more specs have template conformance failures, or unknown spec ID.

**See also:** [`spechatch clarify`](#spechatch-clarify), [`spechatch verify`](#spechatch-verify), [`spechatch new`](#spechatch-new), [`spechatch doctor`](#spechatch-doctor)

---

## `spechatch install-hooks`

Install or uninstall a managed .git/hooks/pre-commit shim (supporting both standard repositories and git worktrees) that runs 'spechatch verify --staged' before every commit.

```bash
spechatch install-hooks [--force] [--uninstall]
```

| Argument / Option | Description |
| :--- | :--- |
| `--force` | Overwrite an existing unmanaged pre-commit hook. |
| `--uninstall` | Remove the managed pre-commit hook. |

**Examples:**

```bash
# Install the managed pre-commit verification hook.
spechatch install-hooks

# Remove the managed pre-commit hook cleanly.
spechatch install-hooks --uninstall
```

**Relevant Files:**

- `.git/hooks/pre-commit` — Managed pre-commit hook script.

**Exit Codes:** `0` Command succeeded. · `1` Configuration error, validation failure, or runtime error.

**See also:** [`spechatch verify`](#spechatch-verify), [`spechatch test`](#spechatch-test)

---

## `spechatch lessons`

Manage Git-first retrospective Lessons Learned memory (paths.lessons_dir, default specs/lessons/LL-0001-<slug>.md). Capture real codebase gotchas, root causes, and prevention guardrails scoped to file globs so spechatch_context, spechatch search, spechatch verify, specs/ROADMAP.md, and the Live Spec Board surface them automatically. Promote recurring lessons into .agents/rules/ or DEC-* decisions (requiring explicit confirmation or --yes).

```bash
spechatch lessons <add|list|promote|retire|show>
```

### `spechatch lessons add`

Record a new retrospective lesson learned (LL-*).

```bash
spechatch lessons add [--title TITLE] [--severity {low|medium|high|critical}] [--source-spec SPEC_ID] [--scope GLOB] [--tag TAG] [--error-signature ERROR_SIGNATURE] [--what-happened WHAT_HAPPENED] [--root-cause ROOT_CAUSE] [--prevention PREVENTION] [--verification VERIFICATION] [--author AUTHOR] [--json] [--remote] [--local]
```

| Argument / Option | Description |
| :--- | :--- |
| `--title` `TITLE` | *(required)* Concise lesson title. |
| `--severity` `low`/`medium`/`high`/`critical` | Lesson severity (default: medium). |
| `--source-spec` `SPEC_ID` | Originating spec, bugfix, or hotfix ID (e.g. HF-0027). |
| `--scope` `GLOB` | Repo-relative path or glob where this lesson applies (repeatable). |
| `--tag` `TAG` | Categorization tag (repeatable). |
| `--error-signature` `ERROR_SIGNATURE` | Optional substring or 're:<pattern>' error signature for JUnit matching. |
| `--what-happened` `WHAT_HAPPENED` | Summary of the incident/gotcha. |
| `--root-cause` `ROOT_CAUSE` | Technical root cause. |
| `--prevention` `PREVENTION` | Concrete guardrail or pattern. |
| `--verification` `VERIFICATION` | Test or check verifying the fix. |
| `--author` `AUTHOR` | Author handle. |
| `--json` | Output created lesson as JSON. |
| `--remote` | Sync lesson to the Incubator server. |
| `--local` | Keep lesson local only (skip Incubator auto-sync). |

### `spechatch lessons list`

List lessons learned (defaults to active only).

```bash
spechatch lessons list [--status {active|promoted|retired|all}] [--severity {low|medium|high|critical}] [--tag TAG] [--path PATH] [--json]
```

| Argument / Option | Description |
| :--- | :--- |
| `--status` `active`/`promoted`/`retired`/`all` | Filter by lesson status (default: active). |
| `--severity` `low`/`medium`/`high`/`critical` | Filter by lesson severity. |
| `--tag` `TAG` | Filter by tag. |
| `--path` `PATH` | Show lessons whose scope matches PATH. |
| `--json` | Output matching lessons as JSON. |

### `spechatch lessons promote`

Promote a recurring lesson to an .agents/rules/ rule or DEC-* decision.

```bash
spechatch lessons promote <LL_ID> [--to {rule|decision}] [--yes] [--json] [--remote] [--local]
```

| Argument / Option | Description |
| :--- | :--- |
| `LL_ID` | Lesson ID (e.g. LL-0001). |
| `--to` `rule`/`decision` | *(required)* Promotion target: 'rule' (.agents/rules/) or 'decision' (DEC-*). |
| `--yes` | Confirm writing the promoted rule or decision non-interactively. |
| `--json` | Output promoted lesson metadata as JSON. |
| `--remote` | Sync lesson to the Incubator server. |
| `--local` | Keep lesson local only (skip Incubator auto-sync). |

### `spechatch lessons retire`

Retire an obsolete lesson learned.

```bash
spechatch lessons retire <LL_ID> [--reason REASON] [--json] [--remote] [--local]
```

| Argument / Option | Description |
| :--- | :--- |
| `LL_ID` | Lesson ID (e.g. LL-0001). |
| `--reason` `REASON` | Optional retirement reason. |
| `--json` | Output retired lesson as JSON. |
| `--remote` | Sync lesson to the Incubator server. |
| `--local` | Keep lesson local only (skip Incubator auto-sync). |

### `spechatch lessons show`

Display full details and body for a lesson learned.

```bash
spechatch lessons show <LL_ID> [--json]
```

| Argument / Option | Description |
| :--- | :--- |
| `LL_ID` | Lesson ID (e.g. LL-0001). |
| `--json` | Output lesson details as JSON. |

**Examples:**

```bash
# List all active lessons learned across the repository.
spechatch lessons list

# List active lessons whose scope matches a specific file.
spechatch lessons list --path src/spechatch/incubator/database.py --json

# Record a new scoped retrospective lesson (LL-0001).
spechatch lessons add --title "Publish SSE strictly after DB commit" --severity high --source-spec HF-0027 --scope "src/spechatch/incubator/**"

# Display full metadata and body sections for a lesson.
spechatch lessons show LL-0001

# Promote a recurring lesson into an .agents/rules/ rule file.
spechatch lessons promote LL-0001 --to rule --yes

# Retire an obsolete lesson so it is no longer surfaced.
spechatch lessons retire LL-0001 --reason "Legacy code removed"
```

**Relevant Files:**

- `specs/lessons/LL-*.md` — Standalone retrospective lesson documents (default).
- `.spechatch/templates/lesson.md` — Optional project-specific lesson Markdown template.

**Exit Codes:** `0` Lesson command succeeded. · `1` Unknown lesson ID, invalid error_signature regex, missing confirmation, or validation error.

**See also:** [`spechatch decisions`](#spechatch-decisions), [`spechatch search`](#spechatch-search), [`spechatch verify`](#spechatch-verify), [`spechatch roadmap`](#spechatch-roadmap), [`spechatch board`](#spechatch-board)

---

## `spechatch link`

Link one or more SpecHatch specs to external issue trackers, pull/merge requests, GitHub Projects, design docs, or incident records directly in Git Markdown frontmatter (`links:`) with zero external API keys required. Auto-detects 13 built-in providers (jira, github, gitlab, linear, azure-devops, shortcut, bitbucket, youtrack, confluence, notion, figma, sentry, pagerduty) plus custom URLs and expands `trackers.<provider>.base_url` shorthands configured in spechatch.project.yml.

```bash
spechatch link <add|list|remove>
```

### `spechatch link add`

Link one or more specs to an external URL or configured tracker shorthand.

```bash
spechatch link add <SPEC_ID... URL_OR_REF...> [--provider {azure-devops|bitbucket|confluence|custom|figma|github|gitlab|jira|linear|notion|pagerduty|sentry|shortcut|youtrack}] [--kind {custom|design|doc|incident|issue|mr|pr|project}] [--relation {blocks|fixes|implements|references|tracks}] [--title TITLE] [--remote] [--local] [--json]
```

| Argument / Option | Description |
| :--- | :--- |
| `SPEC_ID... URL_OR_REF` | One or more spec IDs followed by the external URL or configured shorthand key. |
| `--provider` `azure-devops`/`bitbucket`/`confluence`/`custom`/`figma`/`github`/`gitlab`/`jira`/`linear`/`notion`/`pagerduty`/`sentry`/`shortcut`/`youtrack` | Override detected external provider (e.g. jira, github, linear, custom). |
| `--kind` `custom`/`design`/`doc`/`incident`/`issue`/`mr`/`pr`/`project` | Override detected link kind (issue, pr, mr, project, doc, design, incident, custom). |
| `--relation` `blocks`/`fixes`/`implements`/`references`/`tracks` | Semantic relation to the spec (default: tracks). |
| `--title` `TITLE` | Optional human-readable title for the external reference. |
| `--remote` | Sync added link(s) to the configured Incubator server. |
| `--local` | Force local-only update even when SPECHATCH_INCUBATOR_AUTO_SYNC=true. |
| `--json` | Emit machine-readable JSON output. |

### `spechatch link list`

List external links for a spec or reverse-lookup specs by external ref.

```bash
spechatch link list [spec_id] [--provider {azure-devops|bitbucket|confluence|custom|figma|github|gitlab|jira|linear|notion|pagerduty|sentry|shortcut|youtrack}] [--kind {custom|design|doc|incident|issue|mr|pr|project}] [--ref REF] [--remote] [--local] [--json]
```

| Argument / Option | Description |
| :--- | :--- |
| `spec_id` | Optional spec ID to filter by (omit to list/reverse-lookup across all specs). |
| `--provider` `azure-devops`/`bitbucket`/`confluence`/`custom`/`figma`/`github`/`gitlab`/`jira`/`linear`/`notion`/`pagerduty`/`sentry`/`shortcut`/`youtrack` | Filter links by provider. |
| `--kind` `custom`/`design`/`doc`/`incident`/`issue`/`mr`/`pr`/`project` | Filter links by kind. |
| `--ref` `REF` | Reverse-lookup specs linked to a specific external ref (e.g. PROJ-123, #42). |
| `--remote` | Query links across all branches via the configured Incubator server. |
| `--local` | Query local Git frontmatter only (default). |
| `--json` | Emit machine-readable JSON output. |

### `spechatch link remove`

Remove a linked external reference (by ref or URL) from one or more specs.

```bash
spechatch link remove <SPEC_ID... REF_OR_URL...> [--remote] [--local] [--json]
```

| Argument / Option | Description |
| :--- | :--- |
| `SPEC_ID... REF_OR_URL` | One or more spec IDs followed by the external ref or URL to remove. |
| `--remote` | Delete matching link(s) on the configured Incubator server. |
| `--local` | Force local-only removal even when SPECHATCH_INCUBATOR_AUTO_SYNC=true. |
| `--json` | Emit machine-readable JSON output. |

**Examples:**

```bash
# Link spec 000042 to a GitHub issue with auto-detected provider, kind, and ref.
spechatch link add 000042 https://github.com/acme/app/issues/17

# Link two specs at once using a configured Jira shorthand key.
spechatch link add 000042 000043 PROJ-123 --relation implements

# Reverse-lookup all local specs linked to Jira ticket PROJ-123.
spechatch link list --ref PROJ-123

# Remove PROJ-123 from spec 000042 frontmatter.
spechatch link remove 000042 PROJ-123
```

**Exit Codes:** `0` Link added, removed, or listed cleanly. · `1` Unknown spec ID, unsafe URL, or unmatched tracker shorthand.

**See also:** [`spechatch new`](#spechatch-new), [`spechatch config`](#spechatch-config), [`spechatch search`](#spechatch-search), [`spechatch roadmap`](#spechatch-roadmap), [`spechatch understand`](#spechatch-understand)

---

## `spechatch man`

Dynamically render, view, install, or export Unix roff/troff manual pages (spechatch(1) and spechatch-<command>(1)) or GitHub-Flavored Markdown (--markdown) derived directly from the live CLI parser and SpechatchSettings so documentation never drifts out of sync with the installed version.

```bash
spechatch man [COMMAND] [--raw] [--install] [--markdown] [--dir PATH] [--output PATH]
```

| Argument / Option | Description |
| :--- | :--- |
| `COMMAND` | Optional subcommand name (e.g. new, roadmap, secret). Omit for spechatch(1). |
| `--raw` | Print raw roff/troff man page source to stdout instead of opening the pager. |
| `--install` | Install spechatch.1 and all spechatch-<command>.1 man pages locally. |
| `--markdown` | Export GitHub-Flavored Markdown reference (full CLI or single COMMAND) to stdout or -o PATH. |
| `--dir` `PATH` | Target directory for --install (defaults to ~/.local/share/man/man1). |
| `-o`, `--output` `PATH` | Write --markdown output to PATH instead of stdout (e.g. docs/cli-reference.md). |

**Examples:**

```bash
# Open the top-level spechatch(1) manual page in your system man pager.
spechatch man

# Open the dedicated manual page for 'spechatch new'.
spechatch man new

# Install spechatch.1 and all spechatch-<cmd>.1 pages into ~/.local/share/man/man1.
spechatch man --install

# Export the complete CLI reference as deterministic GitHub-Flavored Markdown.
spechatch man --markdown -o docs/cli-reference.md

# Print the Markdown reference for a single command ('spechatch ci') to stdout.
spechatch man ci --markdown
```

**Relevant Files:**

- `~/.local/share/man/man1/` — Default local man page installation directory.
- `docs/cli-reference.md` — Common target when passing --markdown -o.

**Exit Codes:** `0` Command succeeded. · `1` Configuration error, validation failure, or runtime error.

**See also:** [`spechatch init`](#spechatch-init), [`spechatch mcp`](#spechatch-mcp), [`spechatch ci`](#spechatch-ci)

---

## `spechatch mcp`

Start the native Model Context Protocol (MCP) server for AI coding agents (Antigravity, Cursor, Claude Code). Exposes spechatch://constitution, spechatch://roadmap, and spechatch://config resources plus structured local-first and Incubator tools. Requires the optional [mcp] extra.

```bash
spechatch mcp [--transport {stdio|streamable-http}] [--host HOST] [--port PORT] [--profile {full|core}]
```

| Argument / Option | Description |
| :--- | :--- |
| `--transport` `stdio`/`streamable-http` | MCP transport mode (default: stdio). |
| `--host` `HOST` | Bind host when using --transport streamable-http (default: 127.0.0.1). |
| `--port` `PORT` | Bind port when using --transport streamable-http (default: 8788). |
| `--profile` `full`/`core` | MCP tool exposure profile: 'full' (default, all 11 tools) or 'core' (5 essential lifecycle tools: context, new_spec, clarify, verify, roadmap_sync). Overrides SPECHATCH_MCP_PROFILE. |

**Examples:**

```bash
# Start the MCP server over stdio (standard mode for editor mcp_config.json).
spechatch mcp

# Start the MCP server exposing only the 5 essential core SDD lifecycle tools.
spechatch mcp --profile core

# Start the MCP server over Streamable HTTP on localhost:8788.
spechatch mcp --transport streamable-http --host 127.0.0.1 --port 8788
```

**Relevant Files:**

- `~/.gemini/config/mcp_config.json` — Antigravity global MCP server configuration.

**Exit Codes:** `0` MCP server exited cleanly. · `1` Optional [mcp] extra is not installed or configuration failed.

**See also:** [`spechatch agents`](#spechatch-agents), [`spechatch context`](#spechatch-context), [`spechatch healthcheck`](#spechatch-healthcheck)

---

## `spechatch new`

Scaffold a new specification (spec, epic, bugfix, hotfix, brainstorm, nice-to-have, or code-review) using configured counters, active BCP 47 locale, optional .spechatch/templates/ overrides, and SPECHATCH_AUTHOR default handle. Allocates sequential IDs locally by default, atomically via the Incubator with --remote, or collision-free DRAFT-* IDs with --offline.

```bash
spechatch new <kind> <title> [--epic EPIC] [--depends-on DEPENDS_ON] [--version SPEC_VERSION] [--author AUTHOR] [--offline] [--remote] [--local] [--id ID] [--link URL_OR_REF] [--no-hooks]
```

| Argument / Option | Description |
| :--- | :--- |
| `kind` | Spec kind (e.g. spec, epic, bugfix, hotfix, brainstorm). |
| `title` | Human-readable spec title. |
| `--epic` `EPIC` | Owning epic ID (e.g. E-0001). |
| `--depends-on` `DEPENDS_ON` | Comma-separated upstream spec IDs. |
| `--version` `SPEC_VERSION` | Target or shipped SemVer version (e.g. 0.4.1). |
| `--author` `AUTHOR` | Author handle (defaults to SPECHATCH_AUTHOR if set). |
| `--offline` | Allocate a non-colliding DRAFT-YYYYMMDD-<slug> ID without advancing counters. |
| `--remote` | Allocate the spec ID atomically from the configured incubator server. |
| `--local` | Force local-only creation even when SPECHATCH_INCUBATOR_AUTO_SYNC=true. |
| `--id` `ID` | Explicit spec ID override. |
| `--link` `URL_OR_REF` | Attach an external tracker/PR/doc URL or configured shorthand (repeatable). |
| `--no-hooks` | Skip configured before-spec and after-spec hooks. |

**Examples:**

```bash
# Scaffold a multi-file spec (specification.md, plan.md, tasks.md) with the next local ID.
spechatch new spec "OAuth2 PKCE Login"

# Allocate an atomic sequential BUG-* ID from the Incubator and upsert immediately.
spechatch new bugfix "Fix null pointer in parser" --remote

# Create an offline Spanish DRAFT-* spec to reconcile later with 'spechatch sync'.
spechatch --lang es-ES new spec "Pagos con Tarjeta" --offline
```

**Relevant Files:**

- `specs/` — Default directory for scaffolded specs.
- `.spechatch/templates/` — Optional project-local Markdown template overrides.

**Exit Codes:** `0` Command succeeded. · `1` Configuration error, validation failure, or runtime error.

**See also:** [`spechatch sync`](#spechatch-sync), [`spechatch roadmap`](#spechatch-roadmap), [`spechatch verify`](#spechatch-verify), [`spechatch test`](#spechatch-test)

---

## `spechatch ping`

Concise alias for 'spechatch healthcheck'. Probes the running Incubator server and its backing database (SELECT 1) at SPECHATCH_URL, or pings SPECHATCH_DATABASE_URL directly when --db is passed.

```bash
spechatch ping [--db] [--timeout TIMEOUT] [--json]
```

| Argument / Option | Description |
| :--- | :--- |
| `--db` | Ping SPECHATCH_DATABASE_URL directly (SELECT 1) without requiring a running server. |
| `--timeout` `TIMEOUT` | HTTP request timeout in seconds (default: 15.0 for scale-to-zero DB wakeups). |
| `--json` | Print healthcheck results as machine-readable JSON. |

**Examples:**

```bash
# Check Incubator HTTP + database health and display round-trip latency.
spechatch ping

# Wake and verify a scale-to-zero database (e.g. Neon) directly without a server.
spechatch ping --db
```

**Exit Codes:** `0` Target responded healthy. · `1` Target unreachable, degraded, or missing [incubator] extra for --db.

**See also:** [`spechatch healthcheck`](#spechatch-healthcheck), [`spechatch serve`](#spechatch-serve)

---

## `spechatch promote`

Promote an ideation spec ('brainstorm' BS-* or 'nice-to-have' NTH-*) into a full executable 'spec' or 'epic' while preserving the source document and full audit trail. Adds promoted_from/promoted_to cross-links, appends an Origin reference to the new spec, marks the source spec complete, and syncs specs/ROADMAP.md (plus optional Incubator ID allocation and upsert with --remote).

```bash
spechatch promote <spec_id> [--to {spec|epic}] [--title TITLE] [--epic EPIC] [--depends-on DEPENDS_ON] [--version SPEC_VERSION] [--author AUTHOR] [--remote] [--local] [--id ID] [--force] [--no-hooks]
```

| Argument / Option | Description |
| :--- | :--- |
| `spec_id` | Source brainstorm or nice-to-have spec ID (e.g. BS-0001, NTH-0001). |
| `--to` `spec`/`epic` | Target spec kind: spec (default) or epic. |
| `--title` `TITLE` | Optional title override for the promoted spec (defaults to source title). |
| `--epic` `EPIC` | Owning epic ID (e.g. E-0001). |
| `--depends-on` `DEPENDS_ON` | Comma-separated upstream spec IDs. |
| `--version` `SPEC_VERSION` | Target SemVer version (e.g. 0.27.0). |
| `--author` `AUTHOR` | Author handle (defaults to SPECHATCH_AUTHOR or source authors). |
| `--remote` | Atomically allocate target ID from the incubator and upsert both specs. |
| `--local` | Force local-only promotion even when SPECHATCH_INCUBATOR_AUTO_SYNC=true. |
| `--id` `ID` | Explicit target spec ID override. |
| `--force` | Allow re-promoting a spec that already has promoted_to set. |
| `--no-hooks` | Skip configured after-spec hooks. |

**Examples:**

```bash
# Promote brainstorm BS-0001 to a full multi-artifact spec and sync ROADMAP.md.
spechatch promote BS-0001 --version 0.27.0

# Promote nice-to-have NTH-0002 to an epic with atomic remote ID allocation.
spechatch promote NTH-0002 --to epic --remote

# Re-promote BS-0001 with a custom title even if previously promoted.
spechatch promote BS-0001 --title "Optional Agent Packs Phase A" --force
```

**Exit Codes:** `0` Source spec promoted and ROADMAP.md synced. · `1` Spec not found, non-promotable kind, already promoted without --force, or remote error.

**See also:** [`spechatch new`](#spechatch-new), [`spechatch roadmap`](#spechatch-roadmap), [`spechatch verify`](#spechatch-verify)

---

## `spechatch resolve`

Deterministically resolve post-merge SDD conflicts in standalone or multi-branch repositories: renumbers duplicate spec IDs (keeping the earliest or --keep spec), regenerates conflicted specs/ROADMAP.md, and reports any spec files containing unresolved prose Git conflict markers without touching them.

```bash
spechatch resolve [--dry-run] [--keep PATH] [--json]
```

| Argument / Option | Description |
| :--- | :--- |
| `--dry-run` | Preview planned renumbering and roadmap regeneration without writing files. |
| `--keep` `PATH` | Spec path that should retain its original ID when resolving a duplicate (repeatable). |
| `--json` | Emit machine-readable JSON resolution report. |

**Examples:**

```bash
# Preview planned duplicate ID renumbering and roadmap regeneration.
spechatch resolve --dry-run

# Resolve duplicate ID 000005 while keeping specs/000005-search on 000005.
spechatch resolve --keep specs/000005-search
```

**Relevant Files:**

- `specs/ROADMAP.md` — Regenerated cleanly when conflicted or drifted.

**Exit Codes:** `0` Repository is clean or all duplicate ID and roadmap conflicts were resolved. · `1` Unresolved prose Git conflict markers remain in spec files, or config error.

**See also:** [`spechatch roadmap`](#spechatch-roadmap), [`spechatch verify`](#spechatch-verify), [`spechatch sync`](#spechatch-sync)

---

## `spechatch retro`

Generate an offline-first, deterministic sprint, release, or epic retrospective report (Markdown, JSON, or plain text) from local SDD lifecycle data: delivery and defect mix, friction hotspots (repair-loop stalls, post-merge Change Delta revisions, blocked/stale specs), captured DEC-*/LL-* memory, and defects missing retrospective lessons.

```bash
spechatch retro [--since SINCE] [--from DATE_FROM] [--to DATE_TO] [--epic EPIC] [--format {markdown|json|text}] [--output OUTPUT] [--config CONFIG]
```

| Argument / Option | Description |
| :--- | :--- |
| `--since` `SINCE` | Relative lookback window (e.g. 7d, 2w, 1m). Mutually exclusive with --from. |
| `--from` `DATE_FROM` | Start date (YYYY-MM-DD, inclusive). |
| `--to` `DATE_TO` | End date (YYYY-MM-DD, inclusive). |
| `--epic` `EPIC` | Filter retrospective to a single epic ID (e.g. E-0009). |
| `--format` `markdown`/`json`/`text` | Output format: markdown (default), json, or text. |
| `-o`, `--output` `OUTPUT` | Write the retrospective report to a file instead of stdout. |
| `--config` `CONFIG` | Path to spechatch.project.yml (default: spechatch.project.yml). |

**Examples:**

```bash
# Render a Markdown retrospective for the last 14 days.
spechatch retro --since 14d

# Emit a structured JSON retrospective for epic E-0009.
spechatch retro --epic E-0009 --format json

# Write the monthly retrospective report to reports/retro.md.
spechatch retro --since 1m -o reports/retro.md
```

**Exit Codes:** `0` Retrospective report generated successfully. · `1` Configuration error or invalid date/filter arguments.

**See also:** [`spechatch roadmap`](#spechatch-roadmap), [`spechatch lessons`](#spechatch-lessons), [`spechatch decisions`](#spechatch-decisions), [`spechatch changelog`](#spechatch-changelog)

---

## `spechatch revalidate`

Refresh recorded `upstream_hashes` in downstream spec YAML frontmatter after reviewing changes to upstream `depends_on:` specs. Clears `needs_revalidation` warnings in `spechatch verify`, `spechatch_context`, `specs/ROADMAP.md`, and the Live Spec Board without modifying unrelated branches.

```bash
spechatch revalidate [SPEC_ID] [--all-stale] [--json]
```

| Argument / Option | Description |
| :--- | :--- |
| `SPEC_ID` | Spec ID(s) to revalidate (e.g. 000042). |
| `--all-stale` | Revalidate all specs currently flagged as needing revalidation. |
| `--json` | Output revalidated spec IDs and refreshed hashes as JSON. |

**Examples:**

```bash
# Refresh upstream_hashes on spec 000042 and sync specs/ROADMAP.md.
spechatch revalidate 000042

# Refresh all specs currently flagged as stale and print JSON summary.
spechatch revalidate --all-stale --json
```

**Relevant Files:**

- `specs/**/specification.md` — Downstream spec YAML frontmatter (`upstream_hashes`).

**Exit Codes:** `0` Revalidation succeeded. · `1` Unknown spec ID or invalid frontmatter.

**See also:** [`spechatch revise`](#spechatch-revise), [`spechatch verify`](#spechatch-verify), [`spechatch roadmap`](#spechatch-roadmap), [`spechatch board`](#spechatch-board)

---

## `spechatch revise`

Open a new living specification revision (rev + 1) with a structured Change Delta (Added / Modified / Removed) on the Incubator, append the Change Delta section to the local spec Markdown file (unless --no-local-delta), and reopen a 'done' spec to 'in_progress'.

```bash
spechatch revise <spec_id> [--summary SUMMARY] [--added ADDED] [--modified MODIFIED] [--removed REMOVED] [--no-local-delta]
```

| Argument / Option | Description |
| :--- | :--- |
| `spec_id` | Spec ID to revise. |
| `--summary` `SUMMARY` | *(required)* Revision summary. |
| `--added` `ADDED` | Added requirement. |
| `--modified` `MODIFIED` | Modified requirement. |
| `--removed` `REMOVED` | Removed requirement. |
| `--no-local-delta` | Do not append the Change Delta section to the local markdown file. |

**Examples:**

```bash
# Record revision delta on the Incubator and append it to spec 000012.
spechatch revise 000012 --summary "Add rate limiting" --added "100 req/min limit"

# Record revision on the Incubator without editing local Markdown.
spechatch revise 000012 --summary "Clarify retry policy" --modified "Exponential backoff" --no-local-delta
```

**Exit Codes:** `0` Command succeeded. · `1` Configuration error, validation failure, or runtime error.

**See also:** [`spechatch approve`](#spechatch-approve), [`spechatch verify`](#spechatch-verify), [`spechatch roadmap`](#spechatch-roadmap)

---

## `spechatch roadmap`

Deterministically render or diff paths.roadmap_file (default specs/ROADMAP.md) grouped by spec kind (Epics, Specs, Bugfixes, Hotfixes, etc.) in the active BCP 47 locale. Pass --remote on 'roadmap sync' to also upsert all local specs into the Incubator database, and combine with --prune (maintainer+) to remove orphaned remote ledger rows and reconcile per-kind Incubator counters with Git.

```bash
spechatch roadmap <diff|summarize|sync>
```

### `spechatch roadmap diff`

Check for drift between disk specs and roadmap file.

```bash
spechatch roadmap diff
```

### `spechatch roadmap summarize`

Generate an audience-aware summary report of implemented and active specs.

```bash
spechatch roadmap summarize [--audience {engineering|stakeholders}] [--format {markdown|html|json|text|csv}] [--from YYYY-MM-DD] [--since DURATION] [--to YYYY-MM-DD] [--status STATUS] [--epic EPIC_ID] [--sort {newest|oldest}] [--mode {chronological|grouped}] [--output PATH] [--notify] [--webhook WEBHOOK_ID] [--webhook-url URL] [--webhook-format {json|slack|discord|teams}] [--webhook-secret SECRET]
```

| Argument / Option | Description |
| :--- | :--- |
| `--audience` `engineering`/`stakeholders` | Target audience: 'engineering' (default) or 'stakeholders'. |
| `--format` `markdown`/`html`/`json`/`text`/`csv` | Output format: markdown (default), html, json, text, or csv. |
| `--from` `YYYY-MM-DD` | Inclusive start date (YYYY-MM-DD) matched against spec updated/created date. |
| `--since` `DURATION` | Relative start window (e.g. 7d, 2w, 1m); mutually exclusive with --from. |
| `--to` `YYYY-MM-DD` | Inclusive end date (YYYY-MM-DD) matched against spec updated/created date. |
| `--status` `STATUS` | Filter by status (repeatable or comma-separated, e.g. --status done). |
| `--epic` `EPIC_ID` | Filter report to a specific epic and its child specs (e.g. E-0003). |
| `--sort` `newest`/`oldest` | Sort specs and webhook highlights by date/ID: 'newest' or 'oldest' (webhooks default to 'newest'). |
| `--mode` `chronological`/`grouped` | Webhook highlight layout: 'chronological' (default, single date-ordered list) or 'grouped' (Shipped Epics + Recent Highlights). |
| `-o`, `--output` `PATH` | Write rendered summary report to PATH instead of stdout. |
| `--notify` | Dispatch a roadmap.summarized event to matching Incubator webhooks. |
| `--webhook` `WEBHOOK_ID` | Target a single registered Incubator webhook ID (requires --notify; bypasses '*' fan-out). |
| `--webhook-url` `URL` | Standalone Git-only delivery: POST the summary directly to a webhook URL (no Incubator required). |
| `--webhook-format` `json`/`slack`/`discord`/`teams` | Payload format for standalone --webhook-url delivery (default: json). |
| `--webhook-secret` `SECRET` | Optional HMAC-SHA256 signing secret (X-SpecHatch-Signature-256) for --webhook-url. |

### `spechatch roadmap sync`

Write deterministic roadmap file.

```bash
spechatch roadmap sync [--dry-run] [--remote] [--local] [--prune] [--changelog] [--no-changelog]
```

| Argument / Option | Description |
| :--- | :--- |
| `--dry-run` | Preview roadmap diff without writing to disk. |
| `--remote` | Also upsert all local specs to the incubator database ledger. |
| `--local` | Update local ROADMAP.md only, even when SPECHATCH_INCUBATOR_AUTO_SYNC=true. |
| `--prune` | Prune orphaned Incubator spec rows and reconcile SpecCounters to match Git (requires --remote or auto-sync). |
| `--changelog` | Also regenerate paths.changelog_file from completed specs (overrides changelog.auto_sync). |
| `--no-changelog` | Skip automatic CHANGELOG.md regeneration even when changelog.auto_sync is true. |

**Examples:**

```bash
# Deterministically update specs/ROADMAP.md from all specs on disk.
spechatch roadmap sync

# Update specs/ROADMAP.md and upsert every spec's metadata to the Incubator.
spechatch roadmap sync --remote

# Preview orphaned Incubator ledger rows and counter resets without modifying remote state.
spechatch roadmap sync --remote --prune --dry-run

# Upsert local specs, prune orphaned remote ledger rows, and reconcile Incubator counters.
spechatch roadmap sync --remote --prune

# Exit 0 if specs/ROADMAP.md matches disk, or print a unified diff and exit 1.
spechatch roadmap diff

# Generate a self-contained stakeholder HTML summary report for specs updated since 2026-12-01.
spechatch roadmap summarize --audience stakeholders --format html --from 2026-12-01 -o report.html

# Generate an engineering Markdown report with IDs, versions, tasks, and file/test counts.
spechatch roadmap summarize --audience engineering --format markdown --from 2026-12-01 --to 2026-12-31

# Dispatch a roadmap.summarized event to matching Incubator webhooks (or pass --webhook ID to target one).
spechatch roadmap summarize --since 7d --audience stakeholders --notify

# Standalone Git-only delivery: POST a Teams Adaptive Card summary directly without an Incubator server.
spechatch roadmap summarize --since 7d --audience stakeholders --webhook-url https://hooks.example.com --webhook-format teams
```

**Relevant Files:**

- `specs/ROADMAP.md` — Deterministically generated roadmap table.

**Exit Codes:** `0` Roadmap synced or already up to date. · `1` Roadmap drift detected ('diff') or Incubator sync failed.

**See also:** [`spechatch new`](#spechatch-new), [`spechatch verify`](#spechatch-verify), [`spechatch bootstrap`](#spechatch-bootstrap)

---

## `spechatch rules`

List or synchronize bundled SDD rule packs (spechatch-core, gitflow, quality-gate, release), canonical command entrypoint rules, Cursor .cursor/rules/*.mdc mirrors, Claude Code CLAUDE.md, and Codex AGENTS.md.

```bash
spechatch rules <add|catalog|list|remove|sync>
```

### `spechatch rules add`

Enable one or more bundled rules in spechatch.project.yml.

```bash
spechatch rules add <NAME...> [--sync] [--global] [--ide CSV] [--target-dir PATH] [--force] [--dry-run]
```

| Argument / Option | Description |
| :--- | :--- |
| `NAME` | Skill or rule pack name(s) to enable. |
| `--sync` | Immediately render and sync the newly enabled files. |
| `--global` | Install bundled skill(s) into user-level global IDE skill directories (no spechatch.project.yml required). |
| `--ide` `CSV` | Global IDE target(s) for --global: auto, all, or comma-separated antigravity,claude,cursor,codex (default: auto). |
| `--target-dir` `PATH` | Explicit destination directory override for --global skill installation. |
| `--force` | Overwrite existing unmanaged files when using --global. |
| `--dry-run` | Preview planned global skill installations without writing files. |

### `spechatch rules catalog`

Browse available bundled rules by tier.

```bash
spechatch rules catalog [--tier {core|methodology|tooling|custom}]
```

| Argument / Option | Description |
| :--- | :--- |
| `--tier` `core`/`methodology`/`tooling`/`custom` | Optional tier filter (core, methodology, tooling, or custom). |

### `spechatch rules list`

Show sync status for configured rules.

```bash
spechatch rules list
```

### `spechatch rules remove`

Disable one or more bundled rules in spechatch.project.yml.

```bash
spechatch rules remove <NAME...>
```

| Argument / Option | Description |
| :--- | :--- |
| `NAME` | Skill or rule pack name(s) to disable. |

### `spechatch rules sync`

Render and sync configured rules.

```bash
spechatch rules sync [--dry-run] [--diff] [--force] [--targets TARGETS]
```

| Argument / Option | Description |
| :--- | :--- |
| `--dry-run` | Show planned actions without modifying any files. |
| `--diff` | Show unified diffs without modifying any files. |
| `--force` | Overwrite existing unmanaged files. |
| `--targets` `TARGETS` | Optional comma-separated IDE target override when agents.compiler.enabled is true (e.g. cursor,claude). |

**Examples:**

```bash
# Show sync status for all configured rule targets.
spechatch rules list

# Preview planned rule creations, updates, and Cursor deletions without writing.
spechatch rules sync --dry-run
```

**Relevant Files:**

- `.agents/rules/` — Antigravity rule files.
- `.cursor/rules/` — Mirrored Cursor .mdc rules.

**Exit Codes:** `0` Command succeeded. · `1` Configuration error, validation failure, or runtime error.

**See also:** [`spechatch skills`](#spechatch-skills), [`spechatch agents`](#spechatch-agents)

---

## `spechatch sandbox`

Compile the canonical `sandbox:` policy declared in spechatch.project.yml into deterministic, zero-token IDE-native sandbox and ignore files across Claude Code (`.claude/settings.json`), Cursor (`.cursor/sandbox.json`), OpenAI Codex CLI (`.codex/config.toml`), JetBrains / IntelliJ IDEs (`.aiignore` and opt-in `--global` `~/.junie/allowlist.json`), and VS Code (`.vscode/settings.json`). Supports `--dry-run` previews, `--check` drift detection, and `sandbox targets`.

```bash
spechatch sandbox <compile|sync|targets>
```

### `spechatch sandbox compile`

Compile `sandbox:` policy from spechatch.project.yml to IDE configs.

```bash
spechatch sandbox compile [--target TARGET] [--dry-run] [--check] [--global] [--json]
```

| Argument / Option | Description |
| :--- | :--- |
| `--target` `TARGET` | Target IDE(s) to compile (repeatable: claude-code, cursor, codex, jetbrains, vscode). |
| `--dry-run` | Preview unified diffs without writing any files. |
| `--check` | Exit 1 if any compiled sandbox file has drifted (no writes). |
| `--global` | Also merge opt-in user-global files (e.g. ~/.junie/allowlist.json for jetbrains). |
| `--json` | Emit machine-readable JSON output. |

### `spechatch sandbox sync`

Alias for `sandbox compile`.

```bash
spechatch sandbox sync [--target TARGET] [--dry-run] [--check] [--global] [--json]
```

| Argument / Option | Description |
| :--- | :--- |
| `--target` `TARGET` | Target IDE(s) to compile (repeatable: claude-code, cursor, codex, jetbrains, vscode). |
| `--dry-run` | Preview unified diffs without writing any files. |
| `--check` | Exit 1 if any compiled sandbox file has drifted (no writes). |
| `--global` | Also merge opt-in user-global files (e.g. ~/.junie/allowlist.json for jetbrains). |
| `--json` | Emit machine-readable JSON output. |

### `spechatch sandbox targets`

List supported IDE sandbox targets and capability support.

```bash
spechatch sandbox targets [--json]
```

| Argument / Option | Description |
| :--- | :--- |
| `--json` | Emit machine-readable JSON output. |

**Examples:**

```bash
# List supported IDE sandbox targets, output paths, and native capability support.
spechatch sandbox targets

# Preview unified diffs and capability warnings without writing any files.
spechatch sandbox compile --dry-run

# Compile `sandbox:` policy in spechatch.project.yml to all configured targets.
spechatch sandbox compile

# Exit non-zero if any compiled IDE sandbox file has drifted from spechatch.project.yml.
spechatch sandbox compile --check

# Update repo-local `.aiignore` and opt-in merge `~/.junie/allowlist.json`.
spechatch sandbox compile --target jetbrains --global
```

**Relevant Files:**

- `spechatch.project.yml` — Holds the canonical `sandbox:` policy block.
- `.claude/settings.json` — Claude Code OS sandbox settings (`sandbox` key).
- `.cursor/sandbox.json` — Cursor workspace sandbox configuration.
- `.codex/config.toml` — OpenAI Codex CLI TOML sandbox configuration.
- `.aiignore` — JetBrains / IntelliJ AI Assistant & Junie ignore file.
- `.vscode/settings.json` — VS Code terminal command auto-approval settings.

**Exit Codes:** `0` Compilation succeeded or `--check` confirmed zero drift. · `1` Configuration/parse error, unknown target, or `--check` detected drift.

**See also:** [`spechatch config`](#spechatch-config), [`spechatch security`](#spechatch-security), [`spechatch agents`](#spechatch-agents), [`spechatch doctor`](#spechatch-doctor)

---

## `spechatch search`

Deterministic, zero-dependency local full-text search across all project specs (specification.md, plan.md, tasks.md, EPIC.md, bugfixes, hotfixes, brainstorms, nice-to-haves) and DEC-* architectural decisions (including choice, rationale, rejected alternatives, and scope globs). Uses field-weighted BM25 with exact-ID and phrase boosts, deduplicating multi-file specs to one top hit per record.

```bash
spechatch search <query...> [--kind KIND] [--status STATUS] [--epic EPIC] [--section SECTION] [--limit LIMIT] [--json]
```

| Argument / Option | Description |
| :--- | :--- |
| `query` | Keywords, phrases, or IDs to search across local specs and decisions. |
| `--kind` `KIND` | Filter by kind (repeatable or comma-separated, e.g. spec,decision,bugfix). |
| `--status` `STATUS` | Filter by status (repeatable or comma-separated, e.g. draft,done,active). |
| `--epic` `EPIC` | Filter results to a specific parent epic ID (e.g. E-0004). |
| `--section` `SECTION` | Filter matches to headings containing this text (e.g. 'Acceptance Criteria'). |
| `--limit` `LIMIT` | Maximum number of ranked matches to return (1-50, default: 10). |
| `--json` | Emit machine-readable JSON output. |

**Examples:**

```bash
# Search all local specs and decisions and print ranked snippets with file locations.
spechatch search "webhook digest"

# Search only DEC-* architectural decisions (including rejected alternatives).
spechatch search "sqlite" --kind decision

# Filter matches by epic and status and emit structured JSON output.
spechatch search "sandbox" --epic E-0007 --status done --json

# Search only within Acceptance Criteria sections, capped at 5 results.
spechatch search "timeout" --section "Acceptance Criteria" --limit 5
```

**Relevant Files:**

- `specs/` — Local specifications and single-file spec records indexed on demand.
- `specs/decisions/` — Standalone DEC-* architectural decision files indexed on demand.

**Exit Codes:** `0` Search completed cleanly (with zero or more matches). · `1` Empty query, invalid --limit or --kind, or missing spechatch.project.yml.

**See also:** [`spechatch ask`](#spechatch-ask), [`spechatch understand`](#spechatch-understand), [`spechatch decisions`](#spechatch-decisions), [`spechatch status`](#spechatch-status)

---

## `spechatch secret`

Manage local (.spechatch/.env) and user-global (~/.config/spechatch/.env) SPECHATCH_* configuration and secrets with chmod 0600 permissions, automatic .gitignore guards, project secret_prefix isolation, and automatic outer whitespace trimming on write.

```bash
spechatch secret <delete|edit|get|list|put>
```

### `spechatch secret delete`

Remove a secret key from the store.

```bash
spechatch secret delete <key> [--local] [--global] [--shared]
```

| Argument / Option | Description |
| :--- | :--- |
| `key` | Secret key name to delete. |
| `--local` | Delete from repo-local .spechatch/.env instead of ~/.config/spechatch/.env. |
| `--global` | Delete from user-global ~/.config/spechatch/.env (default). |
| `--shared` | Delete unprefixed shared SPECHATCH_<KEY> instead of using secret_prefix. |

### `spechatch secret edit`

Update an existing secret key (fails if missing).

```bash
spechatch secret edit <key> [value] [--local] [--global] [--shared]
```

| Argument / Option | Description |
| :--- | :--- |
| `key` | Secret key name (e.g. API_KEY or SPECHATCH_API_KEY). |
| `value` | Secret value (omit to prompt). |
| `--local` | Store in repo-local .spechatch/.env instead of ~/.config/spechatch/.env. |
| `--global` | Store in user-global ~/.config/spechatch/.env (default). |
| `--shared` | Store as unprefixed shared SPECHATCH_<KEY> instead of using secret_prefix. |

### `spechatch secret get`

Display a stored secret (masked by default).

```bash
spechatch secret get <key> [--local] [--global] [--shared] [--reveal]
```

| Argument / Option | Description |
| :--- | :--- |
| `key` | Secret key name. |
| `--local` | Read repo-local store only. |
| `--global` | Read user-global store only. |
| `--shared` | Read unprefixed shared SPECHATCH_<KEY> instead of using secret_prefix. |
| `--reveal` | Print plaintext value. |

### `spechatch secret list`

List stored secrets (masked by default).

```bash
spechatch secret list [--local] [--global] [--reveal]
```

| Argument / Option | Description |
| :--- | :--- |
| `--local` | List repo-local store only. |
| `--global` | List user-global store only. |
| `--reveal` | Print plaintext values. |

### `spechatch secret put`

Create or update a secret key (prompts securely if value omitted).

```bash
spechatch secret put <key> [value] [--local] [--global] [--shared]
```

| Argument / Option | Description |
| :--- | :--- |
| `key` | Secret key name (e.g. API_KEY or SPECHATCH_API_KEY). |
| `value` | Secret value (omit to prompt). |
| `--local` | Store in repo-local .spechatch/.env instead of ~/.config/spechatch/.env. |
| `--global` | Store in user-global ~/.config/spechatch/.env (default). |
| `--shared` | Store as unprefixed shared SPECHATCH_<KEY> instead of using secret_prefix. |

**Examples:**

```bash
# Prompt securely (masked) and save SPECHATCH_<PREFIX>_API_KEY in ~/.config/spechatch/.env.
spechatch secret put API_KEY

# Store repo-local SPECHATCH_INCUBATOR_AUTO_SYNC=true in .spechatch/.env.
spechatch secret put INCUBATOR_AUTO_SYNC true --local

# Display all stored global and local secrets with masked values (pass --reveal for plaintext).
spechatch secret list
```

**Relevant Files:**

- `~/.config/spechatch/.env` — User-global secrets store (chmod 0600).
- `.spechatch/.env` — Repo-local secrets store (auto-gitignored, chmod 0600).

**Exit Codes:** `0` Command succeeded. · `1` Configuration error, validation failure, or runtime error.

**See also:** [`spechatch admin`](#spechatch-admin), [`spechatch serve`](#spechatch-serve), [`spechatch healthcheck`](#spechatch-healthcheck)

---

## `spechatch security`

Run Layer 1 built-in SDD & AI-agent security audits (`security audit`) and Layer 2 project-configured external security scanners (`security scan`) declared under `security.scanners` in spechatch.project.yml. Supports unified JSON and SARIF 2.1.0 export for GitHub Code Scanning.

```bash
spechatch security <audit|scan>
```

### `spechatch security audit`

Scan specs, AI rules, workspace config, and CI workflows for security risks.

```bash
spechatch security audit [--category {all|secrets|ai-rules|workspace|ci}] [--fail-on {critical|high|medium|low}] [--json] [--sarif] [--output PATH]
```

| Argument / Option | Description |
| :--- | :--- |
| `--category` `all`/`secrets`/`ai-rules`/`workspace`/`ci` | Audit category to run (default: all). |
| `--fail-on` `critical`/`high`/`medium`/`low` | Minimum severity that causes a non-zero exit code (default: high). |
| `--json` | Emit machine-readable JSON security audit report. |
| `--sarif` | Emit SARIF 2.1.0 report for GitHub Code Scanning. |
| `-o`, `--output` `PATH` | Write JSON or SARIF output to PATH instead of stdout. |

### `spechatch security scan`

Run configured external security scanners from spechatch.project.yml.

```bash
spechatch security scan [--scanner NAME] [--include-audit] [--fail-on {critical|high|medium|low}] [--allow-missing] [--json] [--sarif] [--output PATH]
```

| Argument / Option | Description |
| :--- | :--- |
| `--scanner` `NAME` | Run only the named configured scanner(s) (repeatable). |
| `--include-audit` | Merge built-in Layer 1 `security audit` findings into the scan report. |
| `--fail-on` `critical`/`high`/`medium`/`low` | Override `security.fail_on` severity threshold (default: config value or high). |
| `--allow-missing` | Do not fail the run when a configured scanner binary is not installed. |
| `--json` | Emit machine-readable JSON security scan report. |
| `--sarif` | Emit SARIF 2.1.0 report for GitHub Code Scanning. |
| `-o`, `--output` `PATH` | Write JSON or SARIF output to PATH instead of stdout. |

**Examples:**

```bash
# Run all four built-in security audit categories and fail on high or critical findings.
spechatch security audit

# Audit .agents/, .cursor/, CLAUDE.md, AGENTS.md, and specs/ for hidden Unicode or curl|sh.
spechatch security audit --category ai-rules --fail-on medium

# Run configured external scanners + Layer 1 audit and export a SARIF 2.1.0 report.
spechatch security scan --include-audit --sarif -o security.sarif

# Run a single configured scanner and emit normalized JSON findings.
spechatch security scan --scanner pip-audit --json
```

**Relevant Files:**

- `spechatch.project.yml` — Checked for plaintext secrets and holds `security.scanners` config.
- `.github/workflows/*.yml` — Checked for unpinned actions and write-all permissions.
- `.agents/, .cursor/, specs/` — Checked for hidden Unicode and unsafe shell pipes.

**Exit Codes:** `0` No findings at or above the configured --fail-on severity threshold. · `1` Findings met or exceeded --fail-on, missing scanner binary, or configuration error.

**See also:** [`spechatch secret`](#spechatch-secret), [`spechatch verify`](#spechatch-verify), [`spechatch doctor`](#spechatch-doctor), [`spechatch ci`](#spechatch-ci)

---

## `spechatch serve`

Start the stateless FastAPI + SQLModel Incubator server (requires the optional [incubator] extra). Runs Alembic migrations automatically on startup against PostgreSQL/Neon, MySQL/MariaDB, or local SQLite. Bearer API-key authentication and RBAC are enabled by default (SPECHATCH_AUTH_ENABLED=true); pass --auth to explicitly override SPECHATCH_AUTH_ENABLED=false, or pass --allow-insecure-open-mode for solo local development without auth. Refuses non-loopback binding in open mode unless --allow-insecure-open-mode is set.

```bash
spechatch serve [--host HOST] [--port PORT] [--reload] [--auth] [--allow-insecure-open-mode]
```

| Argument / Option | Description |
| :--- | :--- |
| `--host` `HOST` | Bind host (default 127.0.0.1). |
| `--port` `PORT` | Bind port (default 8787). |
| `--reload` | Enable auto-reload for dev. |
| `--auth` | Enforce Bearer API-key authentication and RBAC (default; overrides SPECHATCH_AUTH_ENABLED=false). |
| `--allow-insecure-open-mode` | Start in unauthenticated superuser open mode (sets SPECHATCH_AUTH_ENABLED=false; local dev only). |

**Examples:**

```bash
# Start the authenticated Incubator server on 127.0.0.1:8787 (auth enabled by default).
spechatch serve

# Bind on all interfaces for Docker or shared network access with auth enforced.
spechatch serve --host 0.0.0.0 --port 8787

# Start in unauthenticated local open mode (prints a warning; local dev only).
spechatch serve --allow-insecure-open-mode
```

**Exit Codes:** `0` Server shut down cleanly. · `1` Missing [incubator] extra, insecure non-loopback bind refused, or startup error.

**See also:** [`spechatch admin`](#spechatch-admin), [`spechatch healthcheck`](#spechatch-healthcheck), [`spechatch bootstrap`](#spechatch-bootstrap)

---

## `spechatch setup`

Guided 0-to-hero repository onboarding and setup command group. Running bare `spechatch setup` or `spechatch setup wizard` orchestrates repository scanning, `spechatch.project.yml`, `specs/constitution.md`, optional Architecture Blueprint, AI IDE target sync / Universal Agent Compiler, optional skill/rule packs, managed Git pre-commit hooks, copy-paste MCP config, optional Incubator URL/database secrets & superuser bootstrap, and a final local `spechatch doctor` health summary.

```bash
spechatch setup [--defaults] [--dry-run] <self-update|summarize|wizard>
```

| Argument / Option | Description |
| :--- | :--- |
| `-y`, `--yes`, `--defaults` | Run non-interactively using detected repository defaults. |
| `--dry-run` | Preview planned setup actions without creating or modifying any files. |

### `spechatch setup self-update`

Check PyPI for a newer spechatch release and safely upgrade the installed CLI.

```bash
spechatch setup self-update [--dry-run] [--yes] [--check] [--json]
```

| Argument / Option | Description |
| :--- | :--- |
| `--dry-run` | Show detected install method and upgrade command without executing it. |
| `-y`, `--yes` | Execute the upgrade command without prompting for confirmation. |
| `--check` | Check if a newer release is available (exit 0 if up to date, 2 if update available). |
| `--json` | Emit machine-readable JSON output. |

### `spechatch setup summarize`

Print a read-only, secret-free onboarding summary of the repository's SpecHatch setup.

```bash
spechatch setup summarize [--format {text|markdown|json}] [--output PATH] [--profile {full|core}]
```

| Argument / Option | Description |
| :--- | :--- |
| `--format` `text`/`markdown`/`json` | Output format (default: text). |
| `-o`, `--output` `PATH` | Write the rendered summary to PATH instead of stdout. |
| `--profile` `full`/`core` | MCP tool profile to show in the embedded config snippet (default: full). |

### `spechatch setup wizard`

Run the interactive 7-step setup wizard (default when running 'spechatch setup').

```bash
spechatch setup wizard [--defaults] [--dry-run]
```

| Argument / Option | Description |
| :--- | :--- |
| `-y`, `--yes`, `--defaults` | Run non-interactively using detected repository defaults. |
| `--dry-run` | Preview planned setup actions without creating or modifying any files. |

**Examples:**

```bash
# Launch the interactive 7-step setup wizard in the current repository.
spechatch setup

# Run non-interactively using detected repository defaults.
spechatch setup wizard --yes

# Preview all planned setup actions without creating or modifying files.
spechatch setup wizard --dry-run --yes

# Export a secret-free Markdown onboarding summary of the repository setup.
spechatch setup summarize --format markdown -o ONBOARDING.md

# Check PyPI for a newer spechatch release and preview the upgrade command safely.
spechatch setup self-update --dry-run
```

**Relevant Files:**

- `spechatch.project.yml` — Created or updated from repository scan and wizard answers.
- `specs/constitution.md` — Generated from repository scan when selected.
- `.spechatch/.env` — Optional Incubator secrets stored with mode 0600.

**Exit Codes:** `0` Setup wizard completed cleanly (or dry-run preview succeeded). · `1` Non-interactive stdin without --yes, invalid locale, or setup error. · `130` Interactive setup cancelled by user (Ctrl+C).

**See also:** [`spechatch init`](#spechatch-init), [`spechatch constitute`](#spechatch-constitute), [`spechatch agents`](#spechatch-agents), [`spechatch doctor`](#spechatch-doctor)

---

## `spechatch skills`

List or synchronize bundled SDD agent skills (spechatch-driven-development, spechatch-context, spechatch-sync-cursor) into .agents/skills/ (Antigravity) and .claude/skills/ (when 'claude' is enabled in agents.targets).

```bash
spechatch skills <add|catalog|list|remove|sync>
```

### `spechatch skills add`

Enable one or more bundled skills in spechatch.project.yml.

```bash
spechatch skills add <NAME...> [--sync] [--global] [--ide CSV] [--target-dir PATH] [--force] [--dry-run]
```

| Argument / Option | Description |
| :--- | :--- |
| `NAME` | Skill or rule pack name(s) to enable. |
| `--sync` | Immediately render and sync the newly enabled files. |
| `--global` | Install bundled skill(s) into user-level global IDE skill directories (no spechatch.project.yml required). |
| `--ide` `CSV` | Global IDE target(s) for --global: auto, all, or comma-separated antigravity,claude,cursor,codex (default: auto). |
| `--target-dir` `PATH` | Explicit destination directory override for --global skill installation. |
| `--force` | Overwrite existing unmanaged files when using --global. |
| `--dry-run` | Preview planned global skill installations without writing files. |

### `spechatch skills catalog`

Browse available bundled skills by tier.

```bash
spechatch skills catalog [--tier {core|methodology|tooling|custom}]
```

| Argument / Option | Description |
| :--- | :--- |
| `--tier` `core`/`methodology`/`tooling`/`custom` | Optional tier filter (core, methodology, tooling, or custom). |

### `spechatch skills list`

Show sync status for configured skills.

```bash
spechatch skills list
```

### `spechatch skills remove`

Disable one or more bundled skills in spechatch.project.yml.

```bash
spechatch skills remove <NAME...>
```

| Argument / Option | Description |
| :--- | :--- |
| `NAME` | Skill or rule pack name(s) to disable. |

### `spechatch skills sync`

Render and sync configured skills.

```bash
spechatch skills sync [--dry-run] [--diff] [--force] [--targets TARGETS]
```

| Argument / Option | Description |
| :--- | :--- |
| `--dry-run` | Show planned actions without modifying any files. |
| `--diff` | Show unified diffs without modifying any files. |
| `--force` | Overwrite existing unmanaged files. |
| `--targets` `TARGETS` | Optional comma-separated IDE target override when agents.compiler.enabled is true (e.g. cursor,claude). |

**Examples:**

```bash
# Show sync status for configured SDD skills.
spechatch skills list

# Show unified diffs for skill updates without modifying files.
spechatch skills sync --diff
```

**Relevant Files:**

- `.agents/skills/` — Antigravity SDD skill directories.
- `.claude/skills/` — Claude Code SDD skill directories (when 'claude' target enabled).

**Exit Codes:** `0` Command succeeded. · `1` Configuration error, validation failure, or runtime error.

**See also:** [`spechatch rules`](#spechatch-rules), [`spechatch agents`](#spechatch-agents)

---

## `spechatch status`

Display a local-first morning status cockpit for your repository: project version, Git branch, enforcement mode, overall spec completion bar, roadmap & agent-compiler drift health, active/open specs with task progress bars, active architectural decisions, and recently shipped specs. Pass --board for a 3-column terminal Kanban board, --graph for an epic & depends_on dependency tree, --json for machine-readable output, or --remote to enrich with live Incubator claims and test regressions.

```bash
spechatch status [--board] [--graph] [--epic EPIC_ID] [--recent N] [--remote] [--local] [--no-color] [--json]
```

| Argument / Option | Description |
| :--- | :--- |
| `--board` | Render a 3-column terminal Kanban board (OPEN \| IN PROGRESS \| DONE). |
| `--graph` | Render an epic and depends_on dependency tree with ready/blocked badges. |
| `--epic` `EPIC_ID` | Filter status view to a single epic and its child specs. |
| `--recent` `N` | Number of recently shipped specs to display (default: 5). |
| `--remote` | Enrich status with live Incubator claims and regression health. |
| `--local` | Use local Git state only, even when SPECHATCH_INCUBATOR_AUTO_SYNC=true. |
| `--no-color` | Disable ANSI colors (also disabled automatically when stdout is not a TTY or NO_COLOR is set). |
| `--json` | Output the structured StatusSnapshot as JSON. |

**Examples:**

```bash
# Show the default local-first morning cockpit.
spechatch status

# Render a 3-column Kanban board (OPEN | IN PROGRESS | DONE · RECENT).
spechatch status --board --recent 5

# Show the epic & depends_on dependency tree with ready/blocked badges.
spechatch status --graph --epic E-0006

# Enrich the cockpit with live Incubator claims and test health.
spechatch status --remote

# Output the full structured StatusSnapshot as JSON.
spechatch status --json
```

**Relevant Files:**

- `spechatch.project.yml` — Project configuration, statuses, and compiler settings.
- `specs/` — Discovered specs, tasks, and active architectural decisions.

**Exit Codes:** `0` Status snapshot rendered successfully. · `1` Invalid configuration or explicit --remote Incubator request failed.

**See also:** [`spechatch decisions`](#spechatch-decisions), [`spechatch roadmap`](#spechatch-roadmap), [`spechatch verify`](#spechatch-verify), [`spechatch epic`](#spechatch-epic)

---

## `spechatch step`

Inspect tasks.md checkbox progress (completed vs. total tasks) for one or more chained spec IDs (space- or comma-separated) and optionally push the updated progress counters to the Incubator with --remote.

```bash
spechatch step <SPEC_ID...> [--remote] [--local]
```

| Argument / Option | Description |
| :--- | :--- |
| `SPEC_ID` | One or more spec IDs to inspect/sync (space- or comma-separated). |
| `--remote` | Upsert updated task counts to the incubator ledger. |
| `--local` | Skip remote upsert even when SPECHATCH_INCUBATOR_AUTO_SYNC=true. |

**Examples:**

```bash
# Display local tasks.md completion progress for spec 000018.
spechatch step 000018

# Report progress for multiple chained spec IDs in one pass.
spechatch step 000018 000019 BUG-0001

# Report progress and upsert tasks_done/tasks_total to the Incubator.
spechatch step 000018 --remote
```

**Exit Codes:** `0` Command succeeded. · `1` Configuration error, validation failure, or runtime error.

**See also:** [`spechatch roadmap`](#spechatch-roadmap), [`spechatch verify`](#spechatch-verify), [`spechatch claim`](#spechatch-claim)

---

## `spechatch sync`

Reconcile offline DRAFT-* specs against the Incubator server: atomically allocates sequential IDs via deterministic Idempotency-Keys, renames draft folders/files, rewrites frontmatter id/headings and cross-references (epic_id / depends_on), upserts to /roadmap, and syncs specs/ROADMAP.md.

```bash
spechatch sync
```

**Examples:**

```bash
# Preview which local DRAFT-* specs would be reconciled without modifying files.
spechatch sync --dry-run

# Promote all offline DRAFT-* specs to sequential Incubator IDs and sync roadmap.
spechatch sync
```

**Exit Codes:** `0` Command succeeded. · `1` Configuration error, validation failure, or runtime error.

**See also:** [`spechatch new`](#spechatch-new), [`spechatch bootstrap`](#spechatch-bootstrap), [`spechatch roadmap`](#spechatch-roadmap)

---

## `spechatch test`

Validate spec frontmatter, required artifacts, Clarify ambiguity markers, and dead linked test paths; run configured language-agnostic test runners into JUnit XML ('test run'); or ingest existing JUnit XML reports ('test ingest') to update live spec health (healthy / regressed) on the Incubator.

```bash
spechatch test [spec_id] [--run-linked] [--junit JUNIT] [--commit COMMIT] [--branch BRANCH] [--runner RUNNER] [--remote] [--local] [--timeout SECONDS]
```

| Argument / Option | Description |
| :--- | :--- |
| `spec_id` | Optional spec ID to validate (defaults to all specs). |
| `--run-linked` | Also execute linked test commands declared in spec frontmatter. |
| `--junit` `JUNIT` | JUnit XML file path or glob to ingest (use with 'spechatch test ingest'). |
| `--commit` `COMMIT` | Git commit SHA for JUnit ingest. |
| `--branch` `BRANCH` | Git branch name for JUnit ingest. |
| `--runner` `RUNNER` | Optional configured test runner name to execute (use with 'spechatch test run'). |
| `--remote` | Push JUnit attribution results to the incubator server. |
| `--local` | Skip remote test ingest even when SPECHATCH_INCUBATOR_AUTO_SYNC=true. |
| `--timeout` `SECONDS` | HTTP timeout in seconds for remote test ingest (overrides SPECHATCH_TIMEOUT; default: 30). |

**Examples:**

```bash
# Validate all specs under paths.specs_dir in configured enforcement mode.
spechatch test

# Execute configured tests.runners, attribute JUnit results, and ingest health to Neon.
spechatch test run --remote

# Ingest an existing CI JUnit XML report and attribute regressions to specs.
spechatch test ingest --junit report.xml --commit abc1234 --branch main --remote
```

**Exit Codes:** `0` All specs validated and all executed/ingested tests passed. · `1` Validation failure, test failure/regression, or Incubator ingest error.

**See also:** [`spechatch verify`](#spechatch-verify), [`spechatch roadmap`](#spechatch-roadmap), [`spechatch install-hooks`](#spechatch-install-hooks)

---

## `spechatch transition`

Validate and transition a specification's lifecycle status (e.g., approved, in_progress, in_review, done), update its YAML frontmatter and updated timestamp, regenerate specs/ROADMAP.md, and auto-sync to the Incubator so the Live Spec Board moves the card in real time.

```bash
spechatch transition <SPEC_ID> <STATUS> [--version VERSION] [--force] [--json] [--remote] [--no-remote]
```

| Argument / Option | Description |
| :--- | :--- |
| `SPEC_ID` | Spec ID to transition (e.g. 000124, E-0009, BUG-0017). |
| `STATUS` | Target status declared in spechatch.project.yml (e.g. approved, in_progress, in_review, done). |
| `--version` `VERSION` | Optional release version (e.g. 0.139.2) written atomically alongside status. |
| `--force` | Override statuses.transitions or requires_no_ambiguity guards. |
| `--json` | Emit machine-readable JSON output. |
| `--remote` | Upsert updated status to the Incubator ledger. |
| `--local`, `--no-remote` | Skip remote upsert even when SPECHATCH_INCUBATOR_AUTO_SYNC=true. |

**Examples:**

```bash
# Transition spec 000124 to in_progress, sync ROADMAP.md, and upsert to Incubator.
spechatch transition 000124 in_progress

# Transition locally without remote Incubator sync and emit JSON output.
spechatch transition 000124 approved --no-remote --json

# Override configured statuses.transitions or requires_no_ambiguity guards.
spechatch transition 000124 in_progress --force
```

**Exit Codes:** `0` Command succeeded. · `1` Configuration error, validation failure, or runtime error.

**See also:** [`spechatch clarify`](#spechatch-clarify), [`spechatch step`](#spechatch-step), [`spechatch roadmap`](#spechatch-roadmap), [`spechatch board`](#spechatch-board)

---

## `spechatch understand`

Deterministic, zero-LLM comprehension report explaining what was actually implemented for a spec, epic (with automatic child-spec roll-up), bugfix, or hotfix. Combines spec artifacts, BDD Acceptance Criteria, Git commits and diff stats, extracted code surfaces (endpoints, CLI commands, models, public symbols), and linked test counts. Supports both engineering (`--audience technical`) and stakeholder (`--audience non-technical`) briefs in text, Markdown, or JSON.

```bash
spechatch understand <spec_id> [--audience {technical|non-technical}] [--format {text|markdown|json}] [--no-git] [--review-package] [--json] [--output FILE]
```

| Argument / Option | Description |
| :--- | :--- |
| `spec_id` | Spec, epic, bugfix, or hotfix ID to explain (e.g. 000090, E-0006, BUG-0015). |
| `--audience` `technical`/`non-technical` | Target audience for the explanation (default: technical). |
| `--format` `text`/`markdown`/`json` | Output format (default: text). |
| `--no-git` | Skip Git commit history inspection. |
| `--review-package` | Generate a deterministic Human Review Package for an in_review checkpoint. |
| `--json` | Output JSON (shortcut for --format json when using --review-package). |
| `-o`, `--output` `FILE` | Write the Human Review Package to FILE instead of stdout. |

**Examples:**

```bash
# Show a technical breakdown of what was implemented for BUG-0015.
spechatch understand BUG-0015

# Generate a plain-English stakeholder brief rolling up all child specs in E-0006.
spechatch understand E-0006 --audience non-technical

# Emit the full structured evidence bundle as JSON for AI agent consumption.
spechatch understand 000090 --format json

# Render a shareable Markdown summary without inspecting Git history.
spechatch understand 000090 --format markdown --no-git
```

**Exit Codes:** `0` Comprehension report generated successfully. · `1` Spec ID not found or repository is not initialized.

**See also:** [`spechatch inspect`](#spechatch-inspect), [`spechatch hatch`](#spechatch-hatch), [`spechatch roadmap`](#spechatch-roadmap), [`spechatch status`](#spechatch-status)

---

## `spechatch verify`

Run the complete pre-commit / CI verification gate: validates all specs, checks specs/ROADMAP.md for drift (unless --no-roadmap), optionally runs linked tests (--run-linked) or polyglot anti-fake-green static test linting (--lint-tests / verify.lint_tests across Python, JS/TS, Go, Rust, and PHP), and when --staged or --diff <base> is passed detects spec-to-code drift, opt-in living-spec drift / scope-creep (verify.live_spec_drift), and active architectural decision scope matches.

```bash
spechatch verify [--staged] [--diff BASE] [--spec SPEC_ID] [--strict-scope] [--lint-tests] [--coverage] [--allow-orphan] [--run-linked] [--no-roadmap] [--json]
```

| Argument / Option | Description |
| :--- | :--- |
| `--staged` | Inspect staged Git files for spec-to-implementation drift. |
| `--diff` `BASE` | Inspect files changed on HEAD relative to merge-base with BASE (e.g. origin/main). |
| `--spec` `SPEC_ID` | Evaluate scope-creep guard strictly against this spec ID (e.g. 000042). |
| `--strict-scope` | Elevate spec_scope_creep findings from warning to error. |
| `--lint-tests` | Run polyglot anti-fake-green static test linting (Python, JS/TS, Go, Rust, PHP) across linked tests.paths. |
| `--coverage` | Detect orphan/unspecced source file edits across --staged or --diff changes (000159). |
| `--allow-orphan` | Suppress unspecced_code_change findings for chore/Dependabot PRs while still reporting coverage. |
| `--run-linked` | Execute linked test commands declared in spec frontmatter. |
| `--no-roadmap` | Skip roadmap drift verification. |
| `--json` | Emit machine-readable JSON verification report. |

**Examples:**

```bash
# Validate all specs and verify specs/ROADMAP.md is up to date.
spechatch verify

# Run staged drift detection plus polyglot anti-fake-green test linting.
spechatch verify --staged --lint-tests

# Verify branch changes relative to origin/main and fail on spec_scope_creep.
spechatch verify --diff origin/main --strict-scope
```

**Exit Codes:** `0` Verification passed (or mode=advisory emitted warnings only). · `1` One or more error findings in mode=strict.

**See also:** [`spechatch attest`](#spechatch-attest), [`spechatch test`](#spechatch-test), [`spechatch install-hooks`](#spechatch-install-hooks), [`spechatch revise`](#spechatch-revise), [`spechatch roadmap`](#spechatch-roadmap)

---

## `spechatch version`

Inspect or bump the project's version across all discovered manifests (pyproject.toml + uv.lock, package.json + package-lock.json, Cargo.toml, VERSION, and README.md Shields.io version badges). Supports Semantic Versioning (--semver, default) with optional pre-release tags (--pre) and Calendar Versioning (--calver, YYYY.MM.MICRO).

```bash
spechatch version [--file PATH] [--remote] [--local] [--json] <bump|show>
```

| Argument / Option | Description |
| :--- | :--- |
| `--file` `PATH` | Explicit manifest path to inspect/update (repeatable; overrides auto-discovery). |
| `--remote` | Query or atomically allocate the project version on the Incubator server. |
| `--local` | Force local-only operation even when SPECHATCH_INCUBATOR_AUTO_SYNC=true. |
| `--json` | Emit machine-readable JSON output. |

### `spechatch version bump`

Bump and synchronize version across project manifests (pyproject.toml, package.json, Cargo.toml, VERSION, README.md).

```bash
spechatch version bump [target] [--semver] [--calver] [--pre LABEL] [--file PATH] [--remote] [--local] [--dry-run] [--no-lock] [--changelog] [--no-changelog] [--json]
```

| Argument / Option | Description |
| :--- | :--- |
| `target` | SemVer part ('patch', 'minor', 'major') or explicit version (e.g. '1.2.3'). Defaults to 'patch'. |
| `--semver` | Use Semantic Versioning (X.Y.Z; default). |
| `--calver` | Use Calendar Versioning (YYYY.MM.MICRO). |
| `--pre` `LABEL` | Create or increment a SemVer pre-release tag (e.g. 'rc', 'alpha', 'beta'). |
| `--file` `PATH` | Explicit manifest path to update (repeatable; overrides auto-discovery). |
| `--remote` | Atomically allocate the next monotonic version on the Incubator before updating local manifests. |
| `--local` | Bump locally only even when SPECHATCH_INCUBATOR_AUTO_SYNC=true. |
| `--dry-run` | Preview version bump and affected files without modifying disk. |
| `--no-lock` | Skip refreshing uv.lock after updating pyproject.toml. |
| `--changelog` | Also regenerate paths.changelog_file from completed specs (overrides changelog.auto_sync). |
| `--no-changelog` | Skip automatic CHANGELOG.md regeneration even when changelog.auto_sync is true. |
| `--json` | Emit machine-readable JSON bump report. |

### `spechatch version show`

Print the current project version.

```bash
spechatch version show [--file PATH] [--remote] [--local] [--json]
```

| Argument / Option | Description |
| :--- | :--- |
| `--file` `PATH` | Explicit manifest path to inspect (repeatable). |
| `--remote` | Also fetch the Incubator's tracked version and flag local drift. |
| `--local` | Skip Incubator lookup even when SPECHATCH_INCUBATOR_AUTO_SYNC=true. |
| `--json` | Emit machine-readable JSON output. |

**Examples:**

```bash
# Display the current project version detected from manifests.
spechatch version show

# Bump the minor SemVer version across all detected manifests and refresh uv.lock.
spechatch version bump minor

# Preview a SemVer release-candidate bump without writing files.
spechatch version bump patch --pre rc --dry-run

# Bump using Calendar Versioning (YYYY.MM.MICRO).
spechatch version bump --calver
```

**Relevant Files:**

- `pyproject.toml / uv.lock` — Python package version and lockfile.
- `package.json / package-lock.json` — Node/TypeScript package version.
- `Cargo.toml` — Rust crate version.
- `VERSION / README.md` — Plain version file and Shields.io version badge.

**Exit Codes:** `0` Version inspected or bumped successfully. · `1` No supported manifests found, invalid version target, or file error.

**See also:** [`spechatch changelog`](#spechatch-changelog), [`spechatch roadmap`](#spechatch-roadmap), [`spechatch verify`](#spechatch-verify)

---

## `spechatch webhook`

Manage project-scoped actionable webhooks on the Incubator server: register endpoints with event filters and payload format presets (json, slack, discord, teams), list webhooks, toggle active state, send a signed webhook.ping test delivery, inspect recent delivery logs, or delete webhooks.

```bash
spechatch webhook <add|delete|deliveries|list|test|toggle|update>
```

### `spechatch webhook add`

Register a new project webhook.

```bash
spechatch webhook add <url> [--events EVENTS] [--format {json|slack|discord|teams}] [--template PATH] [--secret SECRET] [--project PROJECT]
```

| Argument / Option | Description |
| :--- | :--- |
| `url` | Target HTTP(S) webhook URL. |
| `--events` `EVENTS` | Comma-separated event filter (e.g. spec.regressed,spec.approved; empty = all). |
| `--format` `json`/`slack`/`discord`/`teams` | Payload format preset (default: json). |
| `--template` `PATH` | Optional local JSON or text/Markdown payload template file ({{token}} placeholders). |
| `--secret` `SECRET` | Optional HMAC-SHA256 signing secret. |
| `--project` `PROJECT` | Override project slug. |

### `spechatch webhook delete`

Delete a registered webhook.

```bash
spechatch webhook delete <webhook_id> [--project PROJECT]
```

| Argument / Option | Description |
| :--- | :--- |
| `webhook_id` | Webhook ID (e.g. whk_...). |
| `--project` `PROJECT` | Override project slug. |

### `spechatch webhook deliveries`

List recent webhook delivery logs.

```bash
spechatch webhook deliveries <webhook_id> [--limit LIMIT] [--project PROJECT] [--json]
```

| Argument / Option | Description |
| :--- | :--- |
| `webhook_id` | Webhook ID (e.g. whk_...). |
| `--limit` `LIMIT` | Max deliveries to show (1-50). |
| `--project` `PROJECT` | Override project slug. |
| `--json` | Emit JSON output. |

### `spechatch webhook list`

List webhooks registered for the project.

```bash
spechatch webhook list [--project PROJECT] [--json]
```

| Argument / Option | Description |
| :--- | :--- |
| `--project` `PROJECT` | Override project slug. |
| `--json` | Emit JSON output. |

### `spechatch webhook test`

Send a signed webhook.ping test delivery.

```bash
spechatch webhook test <webhook_id> [--project PROJECT]
```

| Argument / Option | Description |
| :--- | :--- |
| `webhook_id` | Webhook ID (e.g. whk_...). |
| `--project` `PROJECT` | Override project slug. |

### `spechatch webhook toggle`

Enable or disable a webhook.

```bash
spechatch webhook toggle <webhook_id> [--enable] [--disable] [--project PROJECT]
```

| Argument / Option | Description |
| :--- | :--- |
| `webhook_id` | Webhook ID (e.g. whk_...). |
| `--enable` | Enable the webhook. |
| `--disable` | Disable the webhook. |
| `--project` `PROJECT` | Override project slug. |

### `spechatch webhook update`

Update a webhook's events, format, or custom payload template.

```bash
spechatch webhook update <webhook_id> [--events EVENTS] [--format {json|slack|discord|teams}] [--template PATH] [--clear-template] [--project PROJECT]
```

| Argument / Option | Description |
| :--- | :--- |
| `webhook_id` | Webhook ID (e.g. whk_...). |
| `--events` `EVENTS` | Comma-separated event filter (empty string clears filter to all events). |
| `--format` `json`/`slack`/`discord`/`teams` | Change payload format preset. |
| `--template` `PATH` | Upload a local JSON or text/Markdown payload template file. |
| `--clear-template` | Remove the custom template and revert to the built-in format preset. |
| `--project` `PROJECT` | Override project slug. |

**Examples:**

```bash
# Register a Slack webhook for regression and approval alerts.
spechatch webhook add https://hooks.slack.com/services/... --events spec.regressed,spec.approved --format slack

# Send a signed webhook.ping delivery and print HTTP status and latency.
spechatch webhook test whk_0123456789abcdef

# Inspect the most recent delivery attempts persisted in the Incubator DB.
spechatch webhook deliveries whk_0123456789abcdef
```

**Exit Codes:** `0` Webhook operation succeeded. · `1` Incubator unreachable, authentication failed, or webhook not found.

**See also:** [`spechatch serve`](#spechatch-serve), [`spechatch test`](#spechatch-test), [`spechatch approve`](#spechatch-approve), [`spechatch claim`](#spechatch-claim)
