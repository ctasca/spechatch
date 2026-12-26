"""Dynamic Unix roff/troff man page generator, rich command docs, and viewer for spechatch."""

from __future__ import annotations

import argparse
import re
import shutil
import subprocess
import sys
import tempfile
from dataclasses import dataclass
from datetime import date
from pathlib import Path

from spechatch.settings import SpechatchSettings


class ManPageError(Exception):
    """Raised when a requested man page cannot be rendered or installed."""


@dataclass(frozen=True)
class CommandDoc:
    """Structured documentation metadata rendered into `--help` and `spechatch-<cmd>(1)`."""

    description: str
    examples: tuple[tuple[str, str], ...]
    exit_codes: tuple[tuple[str, str], ...]
    files: tuple[tuple[str, str], ...] = ()
    see_also: tuple[str, ...] = ()


_STD_EXIT_CODES: tuple[tuple[str, str], ...] = (
    ("0", "Command succeeded."),
    ("1", "Configuration error, validation failure, or runtime error."),
)

COMMAND_DOCS: dict[str, CommandDoc] = {
    "admin": CommandDoc(
        description=(
            "Database-direct operator bootstrap and break-glass recovery commands against "
            "SPECHATCH_DATABASE_URL (requires the optional [incubator] extra). All privileged "
            "actions are recorded in the auth_audit_events table."
        ),
        examples=(
            (
                "spechatch admin init",
                "Interactively create the initial superuser and print a one-time shk_* human API key.",
            ),
            (
                "spechatch admin reset-password alice --rotate-key",
                "Reset alice's Argon2id password, revoke prior API keys, and mint a fresh shk_* key.",
            ),
            (
                "spechatch admin transfer-superuser --from alice --to bob",
                "Demote and deactivate alice (revoking keys) and promote bob to superuser.",
            ),
        ),
        exit_codes=(
            ("0", "Administrative operation succeeded."),
            ("1", "Missing [incubator] extra, superuser lock conflict, or database error."),
        ),
        files=(
            ("~/.config/spechatch/.env", "Global secret store containing SPECHATCH_DATABASE_URL."),
        ),
        see_also=("serve", "healthcheck", "secret"),
    ),
    "agents": CommandDoc(
        description=(
            "List, synchronize, or install bundled and marketplace SDD agent skills and rule packs "
            "across all targets configured in spechatch.project.yml (antigravity, cursor, claude, "
            "codex, copilot). Use `agents market` to discover, pre-install security-scan, install, "
            "and update skills from public GitHub repositories or open JSON marketplace indexes."
        ),
        examples=(
            (
                "spechatch agents list",
                "Inspect sync status (synced, drifted, missing, unmanaged) for all configured skills and rules.",
            ),
            (
                "spechatch agents sync --diff",
                "Preview unified diffs for .agents/, .cursor/, .claude/, CLAUDE.md, and AGENTS.md without writing.",
            ),
            (
                "spechatch agents market list anthropics/skills",
                "List all Agent Skills (SKILL.md) published in a public GitHub repository.",
            ),
            (
                "spechatch agents market install anthropics/skills pdf --sync",
                "Security-scan and install a skill into .spechatch/packs/skills/ and sync all IDEs.",
            ),
        ),
        exit_codes=_STD_EXIT_CODES,
        files=(
            (
                "spechatch.project.yml",
                "Defines agents.targets, agents.skills, agents.rule_packs, and agents.marketplaces.",
            ),
            (
                ".spechatch/packs/skills/",
                "Installed third-party marketplace skills and provenance manifests.",
            ),
            (".agents/skills/", "Antigravity SDD skill directories."),
            (".cursor/rules/", "Cursor .mdc rule mirrors."),
            (
                "CLAUDE.md / AGENTS.md",
                "Consolidated managed instructions for Claude Code and Codex.",
            ),
        ),
        see_also=("skills", "rules", "security", "mcp"),
    ),
    "approve": CommandDoc(
        description=(
            "Record an immutable human checkpoint approval for a specification phase (specify, "
            "clarify, plan, tasks, or implement) on the Incubator server. Approvals are cryptographically "
            "bound to the spec's current content_hash and constitution_hash, and require a human API key "
            "when SPECHATCH_AUTH_ENABLED=true."
        ),
        examples=(
            (
                "spechatch approve 000012 --phase plan",
                "Approve the technical plan for spec 000012 on the Incubator.",
            ),
            (
                'spechatch approve 000012 --phase implement --comment "Verified tests and migrations"',
                "Record final implementation sign-off with an audit comment.",
            ),
        ),
        exit_codes=(
            ("0", "Approval checkpoint recorded."),
            ("1", "Spec not found, Incubator unreachable, or 403 Forbidden (non-human API key)."),
        ),
        see_also=("revise", "context", "verify"),
    ),
    "bootstrap": CommandDoc(
        description=(
            "Idempotently seed the Incubator server's monotonic ID counters (highest local ID + 1) "
            "and upsert all existing local specs into the project's live roadmap ledger. Run this "
            "once when connecting an existing local repository to an Incubator server or after "
            "offline local ID creation."
        ),
        examples=(
            (
                "spechatch bootstrap",
                "Seed counters and import all local specs into the Incubator project matching spechatch.project.yml.",
            ),
            (
                "spechatch --config custom.project.yml bootstrap",
                "Bootstrap using an explicit project configuration file.",
            ),
        ),
        exit_codes=_STD_EXIT_CODES,
        files=(("spechatch.project.yml", "Project slug and counter definitions."),),
        see_also=("serve", "roadmap", "sync"),
    ),
    "retro": CommandDoc(
        description=(
            "Generate an offline-first, deterministic sprint, release, or epic retrospective "
            "report (Markdown, JSON, or plain text) from local SDD lifecycle data: delivery "
            "and defect mix, friction hotspots (repair-loop stalls, post-merge Change Delta "
            "revisions, blocked/stale specs), captured DEC-*/LL-* memory, and defects missing "
            "retrospective lessons."
        ),
        examples=(
            (
                "spechatch retro --since 14d",
                "Render a Markdown retrospective for the last 14 days.",
            ),
            (
                "spechatch retro --epic E-0009 --format json",
                "Emit a structured JSON retrospective for epic E-0009.",
            ),
            (
                "spechatch retro --since 1m -o reports/retro.md",
                "Write the monthly retrospective report to reports/retro.md.",
            ),
        ),
        exit_codes=(
            ("0", "Retrospective report generated successfully."),
            ("1", "Configuration error or invalid date/filter arguments."),
        ),
        see_also=("roadmap", "lessons", "decisions", "changelog"),
    ),
    "git": CommandDoc(
        description=(
            "Offline-first Git workflow helpers grounded in local SpecHatch metadata. "
            "Currently provides `spechatch git pr` to generate deterministic, template-backed "
            "Pull Request titles and ready-to-paste Markdown descriptions from a Git branch "
            "range (`--from-branch` -> `--to-branch`) using either `{{placeholder}}` templates "
            "or plain Markdown templates such as `.github/PULL_REQUEST_TEMPLATE.md`."
        ),
        examples=(
            (
                "spechatch git pr",
                "Output both the suggested PR title and ready-to-paste description for the current branch into the configured base branch.",
            ),
            (
                "spechatch git pr --description --from-branch develop --to-branch main",
                "Generate only the Markdown PR description for a release PR from develop into main.",
            ),
            (
                "spechatch git pr --title",
                "Output only the single-line PR title (pipe-friendly across macOS, Linux, and Windows).",
            ),
            (
                "spechatch git pr --description --template .spechatch/templates/release-pr.md -o pr.md",
                "Render using a custom template and write UTF-8 Markdown to pr.md.",
            ),
        ),
        exit_codes=(
            ("0", "PR title and/or description generated successfully."),
            ("1", "Not a Git repository, invalid branch/ref, missing template, or config error."),
        ),
        files=(
            (
                "spechatch.project.yml",
                "Optional `git:` defaults (default_base_branch, default_merge_branch, pr_template, auto_check_checklist).",
            ),
            (
                ".github/PULL_REQUEST_TEMPLATE.md",
                "Auto-discovered default Markdown PR template when configured or present.",
            ),
        ),
        see_also=("verify", "roadmap", "changelog", "link"),
    ),
    "estimate": CommandDoc(
        description=(
            "Offline-first Fibonacci complexity estimation helper for specs, epics, bugfixes, "
            "and hotfixes. Supports setting strict Fibonacci cards (1, 2, 3, 5, 8, 13, 21) "
            "with split warnings at >= 13, rolling up `[N]` task tags from `tasks.md` via "
            "`--from-tasks`, clearing estimates, and listing shipped calibration anchors for "
            "Human-AI Planning Poker (`spechatch-planning-poker`)."
        ),
        examples=(
            (
                "spechatch estimate 000145 5",
                "Assign a 5-point Fibonacci complexity estimate to spec 000145 and sync ROADMAP.md.",
            ),
            (
                "spechatch estimate 000145 --from-tasks",
                "Sum `[N]` task point tags in tasks.md and persist the nearest Fibonacci card.",
            ),
            (
                "spechatch estimate calibrate --json",
                "List completed estimated specs grouped by Fibonacci card as Planning Poker anchors.",
            ),
            (
                "spechatch estimate clear 000145",
                "Remove the `estimate:` field from spec 000145 frontmatter.",
            ),
        ),
        exit_codes=(
            ("0", "Estimate updated, cleared, or calibration anchors printed successfully."),
            ("1", "Invalid Fibonacci card, missing spec, no task point tags, or config error."),
        ),
        files=(
            (
                "specs/ROADMAP.md",
                "Conditionally displays a localized Points column when estimates exist.",
            ),
        ),
        see_also=("roadmap", "retro", "skills"),
    ),
    "changelog": CommandDoc(
        description=(
            "Generate a deterministic Keep a Changelog Markdown document (or structured JSON) "
            "directly from completed, versioned specifications on disk. Releases are ordered "
            "by descending SemVer and grouped into Features (spec, epic), Bug Fixes (bugfix, "
            "hotfix), and Other."
        ),
        examples=(
            (
                "spechatch changelog",
                "Render the full changelog across all completed versions to stdout.",
            ),
            (
                "spechatch changelog -o CHANGELOG.md",
                "Write the deterministic changelog to CHANGELOG.md using UTF-8 LF line endings.",
            ),
            (
                "spechatch changelog --version 0.39.0",
                "Render release notes for a single SemVer version (useful for GitHub Releases).",
            ),
            (
                "spechatch changelog --include-unreleased --json",
                "Emit structured JSON including active non-done specs under unreleased.",
            ),
        ),
        exit_codes=(
            ("0", "Changelog generated successfully."),
            ("1", "Configuration error or requested --version has no completed specs."),
        ),
        files=(
            ("spechatch.project.yml", "Project paths and status definitions."),
            ("CHANGELOG.md", "Common target when passing -o / --output."),
        ),
        see_also=("roadmap", "verify", "new"),
    ),
    "ci": CommandDoc(
        description=(
            "Scaffold a ready-to-run GitHub Actions verification workflow "
            "(.github/workflows/spechatch-verify.yml) and generate idempotent Markdown or JSON "
            "PR summary reports showing touched specs, Acceptance Criteria (AC) progress, and "
            "verification/drift findings."
        ),
        examples=(
            (
                "spechatch ci init",
                "Scaffold .github/workflows/spechatch-verify.yml with PR commenting and optional Incubator sync.",
            ),
            (
                "spechatch ci init --branches main --no-remote --dry-run",
                "Preview a standalone GitHub Actions workflow without writing to disk.",
            ),
            (
                "spechatch ci summary --base origin/main --markdown -o spechatch-pr-summary.md",
                "Verify specs against origin/main and write an idempotent PR summary comment.",
            ),
            (
                "spechatch ci summary --json",
                "Emit structured JSON with touched specs, AC counts, and verification findings.",
            ),
        ),
        exit_codes=(
            ("0", "Workflow scaffolded or CI verification summary passed."),
            ("1", "Workflow already exists (without --force) or strict verification failed."),
        ),
        files=(
            (
                ".github/workflows/spechatch-verify.yml",
                "Default generated GitHub Actions workflow.",
            ),
            ("spechatch.project.yml", "Project paths, test runners, and verification mode."),
        ),
        see_also=("verify", "test", "install-hooks", "doctor"),
    ),
    "claim": CommandDoc(
        description=(
            "Acquire, renew, or release a soft advisory TTL lease on a specification in the Incubator "
            "so parallel developers or AI agents do not pick up the same spec simultaneously. "
            "Expired leases release automatically."
        ),
        examples=(
            (
                "spechatch claim 000015 --ttl 3600",
                "Acquire or renew a 60-minute advisory lease on spec 000015.",
            ),
            (
                "spechatch claim 000015 --release",
                "Explicitly release your active lease on spec 000015.",
            ),
        ),
        exit_codes=(
            ("0", "Lease acquired, renewed, or released."),
            (
                "1",
                "Spec already leased by another actor (use --force to steal) or Incubator unreachable.",
            ),
        ),
        see_also=("context", "epic", "step"),
    ),
    "clarify": CommandDoc(
        description=(
            "Audit a specification for ambiguities (SDD Clarify phase — eliminate the Ambiguity Tax): "
            "finds numbered [NEEDS CLARIFICATION] markers, TBD/TODO placeholders, missing or vague "
            "GIVEN/WHEN/THEN Acceptance Criteria, and missing Out of Scope sections. Supports "
            "interactive (--interactive) or scripted (--answer N=TEXT) resolution with a dated "
            "## Clarifications Q&A log and gated transition to status: clarified (--mark-clarified)."
        ),
        examples=(
            (
                "spechatch clarify 000052",
                "Audit spec 000052 for unresolved ambiguities, vague ACs, and missing sections.",
            ),
            (
                "spechatch clarify 000052 --interactive --mark-clarified",
                "Interactively resolve every [NEEDS CLARIFICATION] marker and promote to clarified.",
            ),
            (
                "spechatch clarify 000052 --answer 1='Use 30m TTL' --mark-clarified",
                "Resolve marker #1 non-interactively, log Q&A, transition to clarified, and sync roadmap.",
            ),
            (
                "spechatch clarify 000052 --json",
                "Emit structured JSON clarify audit output for CI or AI agents.",
            ),
        ),
        exit_codes=(
            ("0", "Specification has 0 blocking ambiguities and is ready for clarified."),
            ("1", "Blocking ambiguities remain, invalid spec/marker ID, or configuration error."),
        ),
        files=(
            ("specs/<id>-<slug>/specification.md", "Primary specification scanned and updated."),
            ("specs/ROADMAP.md", "Synchronized when --mark-clarified transitions status."),
        ),
        see_also=("new", "test", "verify", "approve"),
    ),
    "inspect": CommandDoc(
        description=(
            "Inspect one or all specifications for structural conformance against their configured "
            "templates (honoring custom overrides in paths.templates_dir first, then built-in "
            "localized templates). Verifies required sibling artifacts, frontmatter keys, H2 "
            "section headings (normalizing optional numbering), and unfilled template boilerplate."
        ),
        examples=(
            (
                "spechatch inspect 000055",
                "Inspect spec 000055 against its configured template.",
            ),
            (
                "spechatch inspect --active-only --strict",
                "Inspect all non-closed specs and fail on warnings like unfilled placeholders.",
            ),
            (
                "spechatch inspect --kind bugfix --json",
                "Inspect all bugfix specs and emit structured JSON conformance output.",
            ),
        ),
        exit_codes=(
            ("0", "All inspected specs conform to their configured templates."),
            ("1", "One or more specs have template conformance failures, or unknown spec ID."),
        ),
        files=(
            (
                ".spechatch/templates/",
                "Optional project template overrides inspected before built-ins.",
            ),
            ("specs/", "Specification files checked for template conformance."),
        ),
        see_also=("clarify", "verify", "new", "doctor"),
    ),
    "completion": CommandDoc(
        description=(
            "Generate or install zero-dependency native shell autocompletion scripts for zsh, "
            "bash, or fish derived directly from the live CLI parser. Scripts complete all "
            "top-level commands, nested subcommands, option flags, value choices (--lang, --phase, "
            "--transport, man <command>, new <kind>), file/directory paths, and live spec/epic IDs "
            "from specs/ with instant Tab response."
        ),
        examples=(
            (
                'eval "$(spechatch completion zsh)"',
                "Activate zsh completions dynamically in the current shell (add to ~/.zshrc).",
            ),
            (
                "spechatch completion zsh --install",
                "Install _spechatch into ~/.zsh/completions/ for fpath autoloading.",
            ),
            (
                "spechatch completion bash --install",
                "Install bash completions into ~/.local/share/bash-completion/completions/spechatch.",
            ),
            (
                "spechatch completion fish --install",
                "Install fish completions into ~/.config/fish/completions/spechatch.fish.",
            ),
        ),
        exit_codes=(
            ("0", "Completion script printed or installed successfully."),
            ("1", "Unsupported shell or filesystem write error during --install."),
        ),
        files=(
            ("~/.zsh/completions/_spechatch", "Default zsh completion install target."),
            (
                "~/.local/share/bash-completion/completions/spechatch",
                "Default bash completion install target.",
            ),
            (
                "~/.config/fish/completions/spechatch.fish",
                "Default fish completion install target.",
            ),
        ),
        see_also=("man", "create"),
    ),
    "config": CommandDoc(
        description=(
            "Inspect, validate, and edit spechatch.project.yml safely from the CLI without "
            "hand-editing YAML. Supports dot-path queries (show, get, path), schema-validated "
            "mutations (set, add, remove, unset) with --dry-run and --json, and strict "
            "unknown-key detection (validate)."
        ),
        examples=(
            (
                "spechatch config show --section agents.compiler",
                "Display only the agents.compiler configuration subtree as YAML.",
            ),
            (
                "spechatch config set agents.compiler.enabled true",
                "Enable the Universal Agent Compiler and validate spechatch.project.yml before writing.",
            ),
            (
                "spechatch config add agents.targets windsurf cline",
                "Idempotently append new IDE targets to agents.targets.",
            ),
            (
                "spechatch config validate",
                "Validate spechatch.project.yml against ProjectConfig and flag any unknown/typo keys.",
            ),
        ),
        exit_codes=_STD_EXIT_CODES,
        files=(
            (
                "spechatch.project.yml",
                "Project configuration manifest (override via --config or SPECHATCH_CONFIG).",
            ),
        ),
        see_also=("init", "doctor", "secret"),
    ),
    "constitute": CommandDoc(
        description=(
            "Generate a starter Phase 0 constitution.md at paths.constitution_file (default "
            "specs/constitution.md) grounded in spechatch.project.yml, an optional repository scan, "
            "and the active BCP 47 locale. Resolves templates in order: --template > "
            ".spechatch/templates/constitution.md > built-in localized renderer."
        ),
        examples=(
            (
                "spechatch constitute --scan",
                "Scan repo languages, frameworks, and package managers and write specs/constitution.md.",
            ),
            (
                "spechatch --lang it-IT constitute --force",
                "Regenerate specs/constitution.md using the Italian (it-IT) starter template.",
            ),
            (
                "spechatch constitute --template templates/custom-constitution.md --force",
                "Render constitution.md from a custom Markdown template with {{project}} tokens.",
            ),
        ),
        exit_codes=_STD_EXIT_CODES,
        files=(
            ("specs/constitution.md", "Default Phase 0 engineering constitution output."),
            (
                ".spechatch/templates/constitution.md",
                "Optional project-local constitution override.",
            ),
        ),
        see_also=("init", "new", "create"),
    ),
    "context": CommandDoc(
        description=(
            "Fetch structured project orientation context from the Incubator server, including "
            "active specs, active TTL leases, regressed specs, parent epic progress, upstream "
            "depends_on specs, active siblings, and local constitution.md SHA-256 hash."
        ),
        examples=(
            (
                "spechatch context",
                "Show project-wide active specs, active leases, and any regressed specs.",
            ),
            (
                "spechatch context --spec 000018 --json",
                "Output machine-readable orientation context focused on spec 000018.",
            ),
        ),
        exit_codes=_STD_EXIT_CODES,
        see_also=("epic", "claim", "mcp"),
    ),
    "create": CommandDoc(
        description=(
            "Scaffold high-level project documents and developer tooling outside individual specs, "
            "including architecture blueprints ('create blueprint') and collision-free sh-* "
            "Makefile shortcut blocks ('create makefile'). Works even before 'spechatch init'."
        ),
        examples=(
            (
                'spechatch create blueprint --name "Payments Platform"',
                "Scaffold payments-platform-blueprint.md in the active locale.",
            ),
            (
                "spechatch create makefile --append",
                "Append or idempotently update managed sh-* spechatch shortcuts in your existing Makefile.",
            ),
            (
                "spechatch create makefile --dir makefiles --local-only",
                "Create makefiles/Makefile with standalone Local SDD shortcuts only.",
            ),
        ),
        exit_codes=_STD_EXIT_CODES,
        files=(
            (
                ".spechatch/templates/blueprint.md",
                "Optional project-local blueprint template override.",
            ),
            ("Makefile", "Default target for 'spechatch create makefile'."),
        ),
        see_also=("init", "constitute", "new"),
    ),
    "doctor": CommandDoc(
        description=(
            "Run a read-only, single-command diagnostic audit of this spechatch workspace. Checks "
            "spechatch.project.yml validity, constitution.md presence, spec & roadmap verification, "
            "managed git pre-commit hook status, agent skills/rules sync drift, secret file "
            "permissions (0600) and environment summary (without ever printing secret values), "
            "installed shell completions and man pages, and live Incubator HTTP/DB health."
        ),
        examples=(
            (
                "spechatch doctor",
                "Run all 8 workspace diagnostic checks and print actionable hints for any warnings.",
            ),
            (
                "spechatch doctor --skip-remote --json",
                "Run offline local diagnostics and emit a machine-readable JSON report.",
            ),
            (
                "spechatch doctor --strict",
                "Fail with exit code 1 on any warning as well as any error (ideal for CI checks).",
            ),
            (
                "spechatch doctor --tokens --skip-remote",
                "Measure static per-session AI context token footprint (rules, skills, decisions, MCP schemas).",
            ),
        ),
        exit_codes=(
            ("0", "No errors detected (and no warnings when --strict is set)."),
            ("1", "One or more errors detected (or warnings when --strict is set)."),
        ),
        see_also=("verify", "healthcheck", "agents", "install-hooks"),
    ),
    "epic": CommandDoc(
        description=(
            "Inspect multi-spec Epic initiatives tracked in the Incubator. Displays dynamically "
            "computed roll-up progress (done/total, active, ready, blocked, derived_status) and "
            "lists unblocked, unleased child specs ready for parallel dispatch."
        ),
        examples=(
            (
                "spechatch epic status E-0001",
                "Display roll-up progress and derived status for epic E-0001.",
            ),
            (
                "spechatch epic next E-0001",
                "List child specs whose upstream depends_on are complete and have no active lease.",
            ),
        ),
        exit_codes=_STD_EXIT_CODES,
        see_also=("context", "claim", "new"),
    ),
    "healthcheck": CommandDoc(
        description=(
            "Probe Incubator server availability, version, auth mode, and live database latency "
            "(executing SELECT 1 via GET /api/spechatch/v1/health). Works against local 'spechatch serve', "
            "Docker containers, and remote deployments. Pass --db to ping SPECHATCH_DATABASE_URL "
            "directly without a running server (ideal for waking scale-to-zero Neon databases)."
        ),
        examples=(
            (
                "spechatch healthcheck",
                "Probe the running Incubator server and its backing database at SPECHATCH_URL.",
            ),
            (
                "spechatch healthcheck --db --json",
                "Ping SPECHATCH_DATABASE_URL directly (SELECT 1) and emit JSON latency metrics.",
            ),
            (
                "spechatch healthcheck --timeout 30",
                "Allow up to 30 seconds for a sleeping serverless database to wake up.",
            ),
        ),
        exit_codes=(
            ("0", "Server and database (or direct database ping) responded healthy."),
            (
                "1",
                "Server unreachable, database degraded (HTTP 503), or missing [incubator] extra for --db.",
            ),
        ),
        see_also=("ping", "serve", "admin"),
    ),
    "incubator": CommandDoc(
        description=(
            "Scaffold PyPI-based Docker deployment files (init) and manage Incubator users, "
            "API keys, projects, per-project RBAC memberships, and audit logs over HTTP "
            "(user, key, project, member, audit)."
        ),
        examples=(
            (
                "spechatch incubator init --filename Dockerfile.spechatch",
                "Generate Dockerfile.spechatch alongside an existing project Dockerfile.",
            ),
            (
                "spechatch incubator user create alice --role member",
                "Create a new Incubator user account (superuser only).",
            ),
            (
                "spechatch incubator key create alice --name laptop --actor-type human",
                "Mint a one-time shk_* API key for alice.",
            ),
            (
                "spechatch incubator project create billing --name 'Billing API'",
                "Create a new project on the Incubator (superuser only).",
            ),
            (
                "spechatch incubator member add billing alice --role developer",
                "Grant alice the developer role on the billing project.",
            ),
            (
                "spechatch incubator audit --limit 25",
                "Inspect the 25 most recent auth/admin audit events (superuser only).",
            ),
        ),
        exit_codes=(
            ("0", "Operation succeeded."),
            (
                "1",
                "Permission denied (403), conflict (409), invalid arguments, or server unreachable.",
            ),
        ),
        files=(
            ("Dockerfile", "PyPI-based non-root container image generated by `incubator init`."),
            (".dockerignore", "Excludes VCS, virtualenvs, and local .env secrets from builds."),
        ),
        see_also=("serve", "admin", "healthcheck"),
    ),
    "init": CommandDoc(
        description=(
            "Generate spechatch.project.yml in the repository root with paths, spec kinds, "
            "monotonic counters, default BCP 47 locale, statuses, agent targets, and optional "
            "auto-detected test runners and Makefile entrypoints."
        ),
        examples=(
            (
                "spechatch init --scan",
                "Scan the repository for languages, Makefile targets, and test runners to pre-populate config.",
            ),
            (
                "spechatch init --project acme-api --lang it-IT",
                "Create spechatch.project.yml with project slug 'acme-api' and Italian (it-IT) templates.",
            ),
        ),
        exit_codes=_STD_EXIT_CODES,
        files=(("spechatch.project.yml", "Primary repository configuration file."),),
        see_also=("constitute", "agents", "create"),
    ),
    "install-hooks": CommandDoc(
        description=(
            "Install or uninstall a managed .git/hooks/pre-commit shim (supporting both standard "
            "repositories and git worktrees) that runs 'spechatch verify --staged' before every commit."
        ),
        examples=(
            (
                "spechatch install-hooks",
                "Install the managed pre-commit verification hook.",
            ),
            (
                "spechatch install-hooks --uninstall",
                "Remove the managed pre-commit hook cleanly.",
            ),
        ),
        exit_codes=_STD_EXIT_CODES,
        files=((".git/hooks/pre-commit", "Managed pre-commit hook script."),),
        see_also=("verify", "test"),
    ),
    "man": CommandDoc(
        description=(
            "Dynamically render, view, install, or export Unix roff/troff manual pages "
            "(spechatch(1) and spechatch-<command>(1)) or GitHub-Flavored Markdown (--markdown) "
            "derived directly from the live CLI parser and SpechatchSettings so documentation "
            "never drifts out of sync with the installed version."
        ),
        examples=(
            (
                "spechatch man",
                "Open the top-level spechatch(1) manual page in your system man pager.",
            ),
            (
                "spechatch man new",
                "Open the dedicated manual page for 'spechatch new'.",
            ),
            (
                "spechatch man --install",
                "Install spechatch.1 and all spechatch-<cmd>.1 pages into ~/.local/share/man/man1.",
            ),
            (
                "spechatch man --markdown -o docs/cli-reference.md",
                "Export the complete CLI reference as deterministic GitHub-Flavored Markdown.",
            ),
            (
                "spechatch man ci --markdown",
                "Print the Markdown reference for a single command ('spechatch ci') to stdout.",
            ),
        ),
        exit_codes=_STD_EXIT_CODES,
        files=(
            ("~/.local/share/man/man1/", "Default local man page installation directory."),
            ("docs/cli-reference.md", "Common target when passing --markdown -o."),
        ),
        see_also=("init", "mcp", "ci"),
    ),
    "mcp": CommandDoc(
        description=(
            "Start the native Model Context Protocol (MCP) server for AI coding agents "
            "(Antigravity, Cursor, Claude Code). Exposes spechatch://constitution, "
            "spechatch://roadmap, and spechatch://config resources plus structured local-first "
            "and Incubator tools. Requires the optional [mcp] extra."
        ),
        examples=(
            (
                "spechatch mcp",
                "Start the MCP server over stdio (standard mode for editor mcp_config.json).",
            ),
            (
                "spechatch mcp --profile core",
                "Start the MCP server exposing only the 5 essential core SDD lifecycle tools.",
            ),
            (
                "spechatch mcp --transport streamable-http --host 127.0.0.1 --port 8788",
                "Start the MCP server over Streamable HTTP on localhost:8788.",
            ),
        ),
        exit_codes=(
            ("0", "MCP server exited cleanly."),
            ("1", "Optional [mcp] extra is not installed or configuration failed."),
        ),
        files=(
            ("~/.gemini/config/mcp_config.json", "Antigravity global MCP server configuration."),
        ),
        see_also=("agents", "context", "healthcheck"),
    ),
    "new": CommandDoc(
        description=(
            "Scaffold a new specification (spec, epic, bugfix, hotfix, brainstorm, nice-to-have, "
            "or code-review) using configured counters, active BCP 47 locale, optional "
            ".spechatch/templates/ overrides, and SPECHATCH_AUTHOR default handle. Allocates "
            "sequential IDs locally by default, atomically via the Incubator with --remote, or "
            "collision-free DRAFT-* IDs with --offline."
        ),
        examples=(
            (
                'spechatch new spec "OAuth2 PKCE Login"',
                "Scaffold a multi-file spec (specification.md, plan.md, tasks.md) with the next local ID.",
            ),
            (
                'spechatch new bugfix "Fix null pointer in parser" --remote',
                "Allocate an atomic sequential BUG-* ID from the Incubator and upsert immediately.",
            ),
            (
                'spechatch --lang es-ES new spec "Pagos con Tarjeta" --offline',
                "Create an offline Spanish DRAFT-* spec to reconcile later with 'spechatch sync'.",
            ),
        ),
        exit_codes=_STD_EXIT_CODES,
        files=(
            ("specs/", "Default directory for scaffolded specs."),
            (".spechatch/templates/", "Optional project-local Markdown template overrides."),
        ),
        see_also=("sync", "roadmap", "verify", "test"),
    ),
    "ping": CommandDoc(
        description=(
            "Concise alias for 'spechatch healthcheck'. Probes the running Incubator server and "
            "its backing database (SELECT 1) at SPECHATCH_URL, or pings SPECHATCH_DATABASE_URL "
            "directly when --db is passed."
        ),
        examples=(
            (
                "spechatch ping",
                "Check Incubator HTTP + database health and display round-trip latency.",
            ),
            (
                "spechatch ping --db",
                "Wake and verify a scale-to-zero database (e.g. Neon) directly without a server.",
            ),
        ),
        exit_codes=(
            ("0", "Target responded healthy."),
            ("1", "Target unreachable, degraded, or missing [incubator] extra for --db."),
        ),
        see_also=("healthcheck", "serve"),
    ),
    "promote": CommandDoc(
        description=(
            "Promote an ideation spec ('brainstorm' BS-* or 'nice-to-have' NTH-*) into a full "
            "executable 'spec' or 'epic' while preserving the source document and full audit trail. "
            "Adds promoted_from/promoted_to cross-links, appends an Origin reference to the new "
            "spec, marks the source spec complete, and syncs specs/ROADMAP.md (plus optional "
            "Incubator ID allocation and upsert with --remote)."
        ),
        examples=(
            (
                "spechatch promote BS-0001 --version 0.27.0",
                "Promote brainstorm BS-0001 to a full multi-artifact spec and sync ROADMAP.md.",
            ),
            (
                "spechatch promote NTH-0002 --to epic --remote",
                "Promote nice-to-have NTH-0002 to an epic with atomic remote ID allocation.",
            ),
            (
                'spechatch promote BS-0001 --title "Optional Agent Packs Phase A" --force',
                "Re-promote BS-0001 with a custom title even if previously promoted.",
            ),
        ),
        exit_codes=(
            ("0", "Source spec promoted and ROADMAP.md synced."),
            (
                "1",
                "Spec not found, non-promotable kind, already promoted without --force, or remote error.",
            ),
        ),
        see_also=("new", "roadmap", "verify"),
    ),
    "revise": CommandDoc(
        description=(
            "Open a new living specification revision (rev + 1) with a structured Change Delta "
            "(Added / Modified / Removed) on the Incubator, append the Change Delta section to "
            "the local spec Markdown file (unless --no-local-delta), and reopen a 'done' spec "
            "to 'in_progress'."
        ),
        examples=(
            (
                'spechatch revise 000012 --summary "Add rate limiting" --added "100 req/min limit"',
                "Record revision delta on the Incubator and append it to spec 000012.",
            ),
            (
                'spechatch revise 000012 --summary "Clarify retry policy" --modified "Exponential backoff" --no-local-delta',
                "Record revision on the Incubator without editing local Markdown.",
            ),
        ),
        exit_codes=_STD_EXIT_CODES,
        see_also=("approve", "verify", "roadmap"),
    ),
    "status": CommandDoc(
        description=(
            "Display a local-first morning status cockpit for your repository: project version, "
            "Git branch, enforcement mode, overall spec completion bar, roadmap & agent-compiler "
            "drift health, active/open specs with task progress bars, active architectural "
            "decisions, and recently shipped specs. Pass --board for a 3-column terminal Kanban "
            "board, --graph for an epic & depends_on dependency tree, --json for machine-readable "
            "output, or --remote to enrich with live Incubator claims and test regressions."
        ),
        examples=(
            (
                "spechatch status",
                "Show the default local-first morning cockpit.",
            ),
            (
                "spechatch status --board --recent 5",
                "Render a 3-column Kanban board (OPEN | IN PROGRESS | DONE · RECENT).",
            ),
            (
                "spechatch status --graph --epic E-0006",
                "Show the epic & depends_on dependency tree with ready/blocked badges.",
            ),
            (
                "spechatch status --remote",
                "Enrich the cockpit with live Incubator claims and test health.",
            ),
            (
                "spechatch status --json",
                "Output the full structured StatusSnapshot as JSON.",
            ),
        ),
        exit_codes=(
            ("0", "Status snapshot rendered successfully."),
            ("1", "Invalid configuration or explicit --remote Incubator request failed."),
        ),
        files=(
            ("spechatch.project.yml", "Project configuration, statuses, and compiler settings."),
            ("specs/", "Discovered specs, tasks, and active architectural decisions."),
        ),
        see_also=("decisions", "roadmap", "verify", "epic"),
    ),
    "decisions": CommandDoc(
        description=(
            "Manage first-class architectural decision memory across standalone Markdown files "
            "(paths.decisions_dir, default specs/decisions/DEC-0001-<slug>.md) and legacy inline "
            "spec YAML frontmatter ('decisions:'). Record why an approach was chosen, which "
            "alternatives were rejected, which specs it affects, and which file globs it governs. "
            "Only 'active' decisions are surfaced automatically by 'spechatch_context' (MCP) so "
            "fresh AI agent sessions never revert deliberate engineering choices without polluting "
            "prompts with superseded or deprecated history."
        ),
        examples=(
            (
                "spechatch decisions list",
                "List all active architectural decisions across standalone files and specs.",
            ),
            (
                "spechatch decisions show DEC-0001",
                "Inspect full rationale, affected specs, and live matched repo files for DEC-0001.",
            ),
            (
                "spechatch decisions add -i",
                "Launch the interactive decision wizard with ?keyword scope file picker and live glob match preview.",
            ),
            (
                'spechatch decisions add --choice "Use pydantic-settings" --rejected "Direct os.getenv()" --reason "Typed validation and test isolation" --scope "src/spechatch/**" --specs 000070,000073',
                "Create a standalone decision file with an auto-allocated DEC-0001 ID.",
            ),
            (
                'spechatch decisions add 000070 --inline --choice "Use pydantic-settings" --reason "Inline legacy mode"',
                "Record a decision inline inside a spec's YAML frontmatter.",
            ),
            (
                "spechatch decisions supersede DEC-0001 --by DEC-0002",
                "Mark DEC-0001 as superseded by DEC-0002 so fresh agent sessions stop obeying the obsolete choice.",
            ),
            (
                'spechatch decisions deprecate DEC-0001 --reason "Legacy adapter removed"',
                "Mark DEC-0001 as deprecated without a replacement decision.",
            ),
        ),
        exit_codes=(
            ("0", "Decision command succeeded."),
            (
                "1",
                "Unknown spec/decision ID, malformed counter ID, duplicate ID, or validation error.",
            ),
        ),
        files=(
            ("specs/decisions/DEC-*.md", "Standalone architectural decision documents (default)."),
            (
                ".spechatch/templates/decision.md",
                "Optional project-specific decision Markdown template.",
            ),
            ("specs/**/specification.md", "Legacy inline YAML frontmatter 'decisions:' list."),
        ),
        see_also=("context", "status", "verify", "doctor", "roadmap"),
    ),
    "lessons": CommandDoc(
        description=(
            "Manage Git-first retrospective Lessons Learned memory (paths.lessons_dir, "
            "default specs/lessons/LL-0001-<slug>.md). Capture real codebase gotchas, root causes, "
            "and prevention guardrails scoped to file globs so spechatch_context, spechatch search, "
            "spechatch verify, specs/ROADMAP.md, and the Live Spec Board surface them automatically. "
            "Promote recurring lessons into .agents/rules/ or DEC-* decisions (requiring explicit "
            "confirmation or --yes)."
        ),
        examples=(
            (
                "spechatch lessons list",
                "List all active lessons learned across the repository.",
            ),
            (
                "spechatch lessons list --path src/spechatch/incubator/database.py --json",
                "List active lessons whose scope matches a specific file.",
            ),
            (
                'spechatch lessons add --title "Publish SSE strictly after DB commit" --severity high --source-spec HF-0027 --scope "src/spechatch/incubator/**"',
                "Record a new scoped retrospective lesson (LL-0001).",
            ),
            (
                "spechatch lessons show LL-0001",
                "Display full metadata and body sections for a lesson.",
            ),
            (
                "spechatch lessons promote LL-0001 --to rule --yes",
                "Promote a recurring lesson into an .agents/rules/ rule file.",
            ),
            (
                'spechatch lessons retire LL-0001 --reason "Legacy code removed"',
                "Retire an obsolete lesson so it is no longer surfaced.",
            ),
        ),
        exit_codes=(
            ("0", "Lesson command succeeded."),
            (
                "1",
                "Unknown lesson ID, invalid error_signature regex, missing confirmation, or validation error.",
            ),
        ),
        files=(
            ("specs/lessons/LL-*.md", "Standalone retrospective lesson documents (default)."),
            (
                ".spechatch/templates/lesson.md",
                "Optional project-specific lesson Markdown template.",
            ),
        ),
        see_also=("decisions", "search", "verify", "roadmap", "board"),
    ),
    "revalidate": CommandDoc(
        description=(
            "Refresh recorded `upstream_hashes` in downstream spec YAML frontmatter after "
            "reviewing changes to upstream `depends_on:` specs. Clears `needs_revalidation` "
            "warnings in `spechatch verify`, `spechatch_context`, `specs/ROADMAP.md`, and "
            "the Live Spec Board without modifying unrelated branches."
        ),
        examples=(
            (
                "spechatch revalidate 000042",
                "Refresh upstream_hashes on spec 000042 and sync specs/ROADMAP.md.",
            ),
            (
                "spechatch revalidate --all-stale --json",
                "Refresh all specs currently flagged as stale and print JSON summary.",
            ),
        ),
        exit_codes=(
            ("0", "Revalidation succeeded."),
            ("1", "Unknown spec ID or invalid frontmatter."),
        ),
        files=(
            ("specs/**/specification.md", "Downstream spec YAML frontmatter (`upstream_hashes`)."),
        ),
        see_also=("revise", "verify", "roadmap", "board"),
    ),
    "roadmap": CommandDoc(
        description=(
            "Deterministically render or diff paths.roadmap_file (default specs/ROADMAP.md) "
            "grouped by spec kind (Epics, Specs, Bugfixes, Hotfixes, etc.) in the active BCP 47 "
            "locale. Pass --remote on 'roadmap sync' to also upsert all local specs into the "
            "Incubator database, and combine with --prune (maintainer+) to remove orphaned remote "
            "ledger rows and reconcile per-kind Incubator counters with Git."
        ),
        examples=(
            (
                "spechatch roadmap sync",
                "Deterministically update specs/ROADMAP.md from all specs on disk.",
            ),
            (
                "spechatch roadmap sync --remote",
                "Update specs/ROADMAP.md and upsert every spec's metadata to the Incubator.",
            ),
            (
                "spechatch roadmap sync --remote --prune --dry-run",
                "Preview orphaned Incubator ledger rows and counter resets without modifying remote state.",
            ),
            (
                "spechatch roadmap sync --remote --prune",
                "Upsert local specs, prune orphaned remote ledger rows, and reconcile Incubator counters.",
            ),
            (
                "spechatch roadmap diff",
                "Exit 0 if specs/ROADMAP.md matches disk, or print a unified diff and exit 1.",
            ),
            (
                "spechatch roadmap summarize --audience stakeholders --format html --from 2026-12-01 -o report.html",
                "Generate a self-contained stakeholder HTML summary report for specs updated since 2026-12-01.",
            ),
            (
                "spechatch roadmap summarize --audience engineering --format markdown --from 2026-12-01 --to 2026-12-31",
                "Generate an engineering Markdown report with IDs, versions, tasks, and file/test counts.",
            ),
            (
                "spechatch roadmap summarize --since 7d --audience stakeholders --notify",
                "Dispatch a roadmap.summarized event to matching Incubator webhooks (or pass --webhook ID to target one).",
            ),
            (
                "spechatch roadmap summarize --since 7d --audience stakeholders --webhook-url https://hooks.example.com --webhook-format teams",
                "Standalone Git-only delivery: POST a Teams Adaptive Card summary directly without an Incubator server.",
            ),
        ),
        exit_codes=(
            ("0", "Roadmap synced or already up to date."),
            ("1", "Roadmap drift detected ('diff') or Incubator sync failed."),
        ),
        files=(("specs/ROADMAP.md", "Deterministically generated roadmap table."),),
        see_also=("new", "verify", "bootstrap"),
    ),
    "resolve": CommandDoc(
        description=(
            "Deterministically resolve post-merge SDD conflicts in standalone or multi-branch "
            "repositories: renumbers duplicate spec IDs (keeping the earliest or --keep spec), "
            "regenerates conflicted specs/ROADMAP.md, and reports any spec files containing "
            "unresolved prose Git conflict markers without touching them."
        ),
        examples=(
            (
                "spechatch resolve --dry-run",
                "Preview planned duplicate ID renumbering and roadmap regeneration.",
            ),
            (
                "spechatch resolve --keep specs/000005-search",
                "Resolve duplicate ID 000005 while keeping specs/000005-search on 000005.",
            ),
        ),
        exit_codes=(
            ("0", "Repository is clean or all duplicate ID and roadmap conflicts were resolved."),
            ("1", "Unresolved prose Git conflict markers remain in spec files, or config error."),
        ),
        files=(("specs/ROADMAP.md", "Regenerated cleanly when conflicted or drifted."),),
        see_also=("roadmap", "verify", "sync"),
    ),
    "rules": CommandDoc(
        description=(
            "List or synchronize bundled SDD rule packs (spechatch-core, gitflow, quality-gate, "
            "release), canonical command entrypoint rules, Cursor .cursor/rules/*.mdc mirrors, "
            "Claude Code CLAUDE.md, and Codex AGENTS.md."
        ),
        examples=(
            (
                "spechatch rules list",
                "Show sync status for all configured rule targets.",
            ),
            (
                "spechatch rules sync --dry-run",
                "Preview planned rule creations, updates, and Cursor deletions without writing.",
            ),
        ),
        exit_codes=_STD_EXIT_CODES,
        files=(
            (".agents/rules/", "Antigravity rule files."),
            (".cursor/rules/", "Mirrored Cursor .mdc rules."),
        ),
        see_also=("skills", "agents"),
    ),
    "secret": CommandDoc(
        description=(
            "Manage local (.spechatch/.env) and user-global (~/.config/spechatch/.env) "
            "SPECHATCH_* configuration and secrets with chmod 0600 permissions, automatic "
            ".gitignore guards, project secret_prefix isolation, and automatic outer whitespace "
            "trimming on write."
        ),
        examples=(
            (
                "spechatch secret put API_KEY",
                "Prompt securely (masked) and save SPECHATCH_<PREFIX>_API_KEY in ~/.config/spechatch/.env.",
            ),
            (
                "spechatch secret put INCUBATOR_AUTO_SYNC true --local",
                "Store repo-local SPECHATCH_INCUBATOR_AUTO_SYNC=true in .spechatch/.env.",
            ),
            (
                "spechatch secret list",
                "Display all stored global and local secrets with masked values (pass --reveal for plaintext).",
            ),
        ),
        exit_codes=_STD_EXIT_CODES,
        files=(
            ("~/.config/spechatch/.env", "User-global secrets store (chmod 0600)."),
            (".spechatch/.env", "Repo-local secrets store (auto-gitignored, chmod 0600)."),
        ),
        see_also=("admin", "serve", "healthcheck"),
    ),
    "serve": CommandDoc(
        description=(
            "Start the stateless FastAPI + SQLModel Incubator server (requires the optional "
            "[incubator] extra). Runs Alembic migrations automatically on startup against "
            "PostgreSQL/Neon, MySQL/MariaDB, or local SQLite. Bearer API-key authentication "
            "and RBAC are enabled by default (SPECHATCH_AUTH_ENABLED=true); pass --auth to "
            "explicitly override SPECHATCH_AUTH_ENABLED=false, or pass "
            "--allow-insecure-open-mode for solo local development without auth. Refuses "
            "non-loopback binding in open mode unless --allow-insecure-open-mode is set."
        ),
        examples=(
            (
                "spechatch serve",
                "Start the authenticated Incubator server on 127.0.0.1:8787 (auth enabled by default).",
            ),
            (
                "spechatch serve --host 0.0.0.0 --port 8787",
                "Bind on all interfaces for Docker or shared network access with auth enforced.",
            ),
            (
                "spechatch serve --allow-insecure-open-mode",
                "Start in unauthenticated local open mode (prints a warning; local dev only).",
            ),
        ),
        exit_codes=(
            ("0", "Server shut down cleanly."),
            (
                "1",
                "Missing [incubator] extra, insecure non-loopback bind refused, or startup error.",
            ),
        ),
        see_also=("admin", "healthcheck", "bootstrap"),
    ),
    "skills": CommandDoc(
        description=(
            "List or synchronize bundled SDD agent skills (spechatch-driven-development, "
            "spechatch-context, spechatch-sync-cursor) into .agents/skills/ (Antigravity) "
            "and .claude/skills/ (when 'claude' is enabled in agents.targets)."
        ),
        examples=(
            (
                "spechatch skills list",
                "Show sync status for configured SDD skills.",
            ),
            (
                "spechatch skills sync --diff",
                "Show unified diffs for skill updates without modifying files.",
            ),
        ),
        exit_codes=_STD_EXIT_CODES,
        files=(
            (".agents/skills/", "Antigravity SDD skill directories."),
            (
                ".claude/skills/",
                "Claude Code SDD skill directories (when 'claude' target enabled).",
            ),
        ),
        see_also=("rules", "agents"),
    ),
    "step": CommandDoc(
        description=(
            "Inspect tasks.md checkbox progress (completed vs. total tasks) for one or more "
            "chained spec IDs (space- or comma-separated) and optionally push the updated "
            "progress counters to the Incubator with --remote."
        ),
        examples=(
            (
                "spechatch step 000018",
                "Display local tasks.md completion progress for spec 000018.",
            ),
            (
                "spechatch step 000018 000019 BUG-0001",
                "Report progress for multiple chained spec IDs in one pass.",
            ),
            (
                "spechatch step 000018 --remote",
                "Report progress and upsert tasks_done/tasks_total to the Incubator.",
            ),
        ),
        exit_codes=_STD_EXIT_CODES,
        see_also=("roadmap", "verify", "claim"),
    ),
    "transition": CommandDoc(
        description=(
            "Validate and transition a specification's lifecycle status (e.g., approved, "
            "in_progress, in_review, done), update its YAML frontmatter and updated timestamp, "
            "regenerate specs/ROADMAP.md, and auto-sync to the Incubator so the Live Spec Board "
            "moves the card in real time."
        ),
        examples=(
            (
                "spechatch transition 000124 in_progress",
                "Transition spec 000124 to in_progress, sync ROADMAP.md, and upsert to Incubator.",
            ),
            (
                "spechatch transition 000124 approved --no-remote --json",
                "Transition locally without remote Incubator sync and emit JSON output.",
            ),
            (
                "spechatch transition 000124 in_progress --force",
                "Override configured statuses.transitions or requires_no_ambiguity guards.",
            ),
        ),
        exit_codes=_STD_EXIT_CODES,
        see_also=("clarify", "step", "roadmap", "board"),
    ),
    "sync": CommandDoc(
        description=(
            "Reconcile offline DRAFT-* specs against the Incubator server: atomically allocates "
            "sequential IDs via deterministic Idempotency-Keys, renames draft folders/files, "
            "rewrites frontmatter id/headings and cross-references (epic_id / depends_on), "
            "upserts to /roadmap, and syncs specs/ROADMAP.md."
        ),
        examples=(
            (
                "spechatch sync --dry-run",
                "Preview which local DRAFT-* specs would be reconciled without modifying files.",
            ),
            (
                "spechatch sync",
                "Promote all offline DRAFT-* specs to sequential Incubator IDs and sync roadmap.",
            ),
        ),
        exit_codes=_STD_EXIT_CODES,
        see_also=("new", "bootstrap", "roadmap"),
    ),
    "test": CommandDoc(
        description=(
            "Validate spec frontmatter, required artifacts, Clarify ambiguity markers, and dead "
            "linked test paths; run configured language-agnostic test runners into JUnit XML "
            "('test run'); or ingest existing JUnit XML reports ('test ingest') to update live "
            "spec health (healthy / regressed) on the Incubator."
        ),
        examples=(
            (
                "spechatch test",
                "Validate all specs under paths.specs_dir in configured enforcement mode.",
            ),
            (
                "spechatch test run --remote",
                "Execute configured tests.runners, attribute JUnit results, and ingest health to Neon.",
            ),
            (
                "spechatch test ingest --junit report.xml --commit abc1234 --branch main --remote",
                "Ingest an existing CI JUnit XML report and attribute regressions to specs.",
            ),
        ),
        exit_codes=(
            ("0", "All specs validated and all executed/ingested tests passed."),
            ("1", "Validation failure, test failure/regression, or Incubator ingest error."),
        ),
        see_also=("verify", "roadmap", "install-hooks"),
    ),
    "verify": CommandDoc(
        description=(
            "Run the complete pre-commit / CI verification gate: validates all specs, checks "
            "specs/ROADMAP.md for drift (unless --no-roadmap), optionally runs linked tests "
            "(--run-linked) or polyglot anti-fake-green static test linting (--lint-tests / "
            "verify.lint_tests across Python, JS/TS, Go, Rust, and PHP), and when --staged or "
            "--diff <base> is passed detects spec-to-code drift, opt-in living-spec drift / "
            "scope-creep (verify.live_spec_drift), and active architectural decision scope matches."
        ),
        examples=(
            (
                "spechatch verify",
                "Validate all specs and verify specs/ROADMAP.md is up to date.",
            ),
            (
                "spechatch verify --staged --lint-tests",
                "Run staged drift detection plus polyglot anti-fake-green test linting.",
            ),
            (
                "spechatch verify --diff origin/main --strict-scope",
                "Verify branch changes relative to origin/main and fail on spec_scope_creep.",
            ),
        ),
        exit_codes=(
            ("0", "Verification passed (or mode=advisory emitted warnings only)."),
            ("1", "One or more error findings in mode=strict."),
        ),
        see_also=("attest", "test", "install-hooks", "revise", "roadmap"),
    ),
    "attest": CommandDoc(
        description=(
            "Generate or verify a deterministic, SHA-256-hashed Release Truth Bundle JSON "
            "manifest capturing the repository's Single Source of Truth (Git commit/branch, "
            "constitution SHA-256, roadmap drift, DEC-* decision hashes, spec content hashes "
            "and AC completion counts, verification findings, and optional JUnit/SARIF summaries)."
        ),
        examples=(
            (
                "spechatch attest -o truth-bundle.json",
                "Emit a deterministic Truth Bundle JSON manifest for the current commit.",
            ),
            (
                "spechatch attest -o release-truth.json --junit report.xml --sarif scan.sarif --lint-tests",
                "Include JUnit test results, SARIF security results, and anti-fake-green lint status.",
            ),
            (
                "spechatch attest --verify truth-bundle.json",
                "Verify bundle SHA-256 integrity and assert zero constitution or spec drift.",
            ),
        ),
        exit_codes=(
            ("0", "Truth Bundle generated cleanly or --verify passed with zero mismatches."),
            ("1", "Invalid JUnit/SARIF input, tampered bundle SHA-256, or repository drift."),
        ),
        see_also=("verify", "test", "security", "changelog"),
    ),
    "board": CommandDoc(
        description=(
            "Open the live interactive Spec Board & Dependency Graph ([ Board | Graph | Decisions ]) "
            "in your browser. In Incubator mode, exchanges your project-scoped API key for a "
            "single-use 30-second launch ticket that sets a project-scoped HttpOnly session cookie "
            "(never placing API keys in URLs) and streams real-time SSE updates. Pass --local to "
            "preview the exact same zero-XSS static board locally on 127.0.0.1 with zero server."
        ),
        examples=(
            (
                "spechatch board",
                "Mint a single-use launch ticket on the Incubator and open the live Spec Board.",
            ),
            (
                "spechatch board --view graph --no-open --json",
                "Print a one-time launch URL opening directly in the Dependency Graph view.",
            ),
            (
                "spechatch board --local",
                "Serve the interactive Spec Board & Dependency Graph locally on 127.0.0.1.",
            ),
        ),
        exit_codes=(
            ("0", "Launch URL generated/opened or local preview server exited cleanly."),
            ("1", "Missing project config, unreachable Incubator, or unauthorized API key."),
        ),
        see_also=("status", "serve", "context", "link"),
    ),
    "link": CommandDoc(
        description=(
            "Link one or more SpecHatch specs to external issue trackers, pull/merge requests, "
            "GitHub Projects, design docs, or incident records directly in Git Markdown "
            "frontmatter (`links:`) with zero external API keys required. Auto-detects 13 built-in "
            "providers (jira, github, gitlab, linear, azure-devops, shortcut, bitbucket, youtrack, "
            "confluence, notion, figma, sentry, pagerduty) plus custom URLs and expands "
            "`trackers.<provider>.base_url` shorthands configured in spechatch.project.yml."
        ),
        examples=(
            (
                "spechatch link add 000042 https://github.com/acme/app/issues/17",
                "Link spec 000042 to a GitHub issue with auto-detected provider, kind, and ref.",
            ),
            (
                "spechatch link add 000042 000043 PROJ-123 --relation implements",
                "Link two specs at once using a configured Jira shorthand key.",
            ),
            (
                "spechatch link list --ref PROJ-123",
                "Reverse-lookup all local specs linked to Jira ticket PROJ-123.",
            ),
            (
                "spechatch link remove 000042 PROJ-123",
                "Remove PROJ-123 from spec 000042 frontmatter.",
            ),
        ),
        exit_codes=(
            ("0", "Link added, removed, or listed cleanly."),
            ("1", "Unknown spec ID, unsafe URL, or unmatched tracker shorthand."),
        ),
        see_also=("new", "config", "search", "roadmap", "understand"),
    ),
    "version": CommandDoc(
        description=(
            "Inspect or bump the project's version across all discovered manifests "
            "(pyproject.toml + uv.lock, package.json + package-lock.json, Cargo.toml, VERSION, "
            "and README.md Shields.io version badges). Supports Semantic Versioning (--semver, "
            "default) with optional pre-release tags (--pre) and Calendar Versioning (--calver, "
            "YYYY.MM.MICRO)."
        ),
        examples=(
            (
                "spechatch version show",
                "Display the current project version detected from manifests.",
            ),
            (
                "spechatch version bump minor",
                "Bump the minor SemVer version across all detected manifests and refresh uv.lock.",
            ),
            (
                "spechatch version bump patch --pre rc --dry-run",
                "Preview a SemVer release-candidate bump without writing files.",
            ),
            (
                "spechatch version bump --calver",
                "Bump using Calendar Versioning (YYYY.MM.MICRO).",
            ),
        ),
        exit_codes=(
            ("0", "Version inspected or bumped successfully."),
            ("1", "No supported manifests found, invalid version target, or file error."),
        ),
        files=(
            ("pyproject.toml / uv.lock", "Python package version and lockfile."),
            ("package.json / package-lock.json", "Node/TypeScript package version."),
            ("Cargo.toml", "Rust crate version."),
            ("VERSION / README.md", "Plain version file and Shields.io version badge."),
        ),
        see_also=("changelog", "roadmap", "verify"),
    ),
    "webhook": CommandDoc(
        description=(
            "Manage project-scoped actionable webhooks on the Incubator server: register endpoints "
            "with event filters and payload format presets (json, slack, discord, teams), list "
            "webhooks, toggle active state, send a signed webhook.ping test delivery, inspect "
            "recent delivery logs, or delete webhooks."
        ),
        examples=(
            (
                "spechatch webhook add https://hooks.slack.com/services/... --events spec.regressed,spec.approved --format slack",
                "Register a Slack webhook for regression and approval alerts.",
            ),
            (
                "spechatch webhook test whk_0123456789abcdef",
                "Send a signed webhook.ping delivery and print HTTP status and latency.",
            ),
            (
                "spechatch webhook deliveries whk_0123456789abcdef",
                "Inspect the most recent delivery attempts persisted in the Incubator DB.",
            ),
        ),
        exit_codes=(
            ("0", "Webhook operation succeeded."),
            ("1", "Incubator unreachable, authentication failed, or webhook not found."),
        ),
        see_also=("serve", "test", "approve", "claim"),
    ),
    "sandbox": CommandDoc(
        description=(
            "Compile the canonical `sandbox:` policy declared in spechatch.project.yml into "
            "deterministic, zero-token IDE-native sandbox and ignore files across Claude Code "
            "(`.claude/settings.json`), Cursor (`.cursor/sandbox.json`), OpenAI Codex CLI "
            "(`.codex/config.toml`), JetBrains / IntelliJ IDEs (`.aiignore` and opt-in `--global` "
            "`~/.junie/allowlist.json`), and VS Code (`.vscode/settings.json`). Supports "
            "`--dry-run` previews, `--check` drift detection, and `sandbox targets`."
        ),
        examples=(
            (
                "spechatch sandbox targets",
                "List supported IDE sandbox targets, output paths, and native capability support.",
            ),
            (
                "spechatch sandbox compile --dry-run",
                "Preview unified diffs and capability warnings without writing any files.",
            ),
            (
                "spechatch sandbox compile",
                "Compile `sandbox:` policy in spechatch.project.yml to all configured targets.",
            ),
            (
                "spechatch sandbox compile --check",
                "Exit non-zero if any compiled IDE sandbox file has drifted from spechatch.project.yml.",
            ),
            (
                "spechatch sandbox compile --target jetbrains --global",
                "Update repo-local `.aiignore` and opt-in merge `~/.junie/allowlist.json`.",
            ),
        ),
        exit_codes=(
            ("0", "Compilation succeeded or `--check` confirmed zero drift."),
            (
                "1",
                "Configuration/parse error, unknown target, or `--check` detected drift.",
            ),
        ),
        files=(
            ("spechatch.project.yml", "Holds the canonical `sandbox:` policy block."),
            (".claude/settings.json", "Claude Code OS sandbox settings (`sandbox` key)."),
            (".cursor/sandbox.json", "Cursor workspace sandbox configuration."),
            (".codex/config.toml", "OpenAI Codex CLI TOML sandbox configuration."),
            (".aiignore", "JetBrains / IntelliJ AI Assistant & Junie ignore file."),
            (".vscode/settings.json", "VS Code terminal command auto-approval settings."),
        ),
        see_also=("config", "security", "agents", "doctor"),
    ),
    "security": CommandDoc(
        description=(
            "Run Layer 1 built-in SDD & AI-agent security audits (`security audit`) and Layer 2 "
            "project-configured external security scanners (`security scan`) declared under "
            "`security.scanners` in spechatch.project.yml. Supports unified JSON and SARIF 2.1.0 "
            "export for GitHub Code Scanning."
        ),
        examples=(
            (
                "spechatch security audit",
                "Run all four built-in security audit categories and fail on high or critical findings.",
            ),
            (
                "spechatch security audit --category ai-rules --fail-on medium",
                "Audit .agents/, .cursor/, CLAUDE.md, AGENTS.md, and specs/ for hidden Unicode or curl|sh.",
            ),
            (
                "spechatch security scan --include-audit --sarif -o security.sarif",
                "Run configured external scanners + Layer 1 audit and export a SARIF 2.1.0 report.",
            ),
            (
                "spechatch security scan --scanner pip-audit --json",
                "Run a single configured scanner and emit normalized JSON findings.",
            ),
        ),
        exit_codes=(
            ("0", "No findings at or above the configured --fail-on severity threshold."),
            (
                "1",
                "Findings met or exceeded --fail-on, missing scanner binary, or configuration error.",
            ),
        ),
        files=(
            (
                "spechatch.project.yml",
                "Checked for plaintext secrets and holds `security.scanners` config.",
            ),
            (".github/workflows/*.yml", "Checked for unpinned actions and write-all permissions."),
            (".agents/, .cursor/, specs/", "Checked for hidden Unicode and unsafe shell pipes."),
        ),
        see_also=("secret", "verify", "doctor", "ci"),
    ),
    "hatch": CommandDoc(
        description=(
            "Deterministic, zero-LLM brownfield surface discovery and starter draft spec "
            "scaffolding for existing codebases. Inspects Python (stdlib AST), "
            "TypeScript/JavaScript, Go, Rust, and PHP modules for HTTP routes, CLI commands, "
            "data models, public symbols, and correlated test files. Runs read-only by default; "
            "pass --write, --all, or -i to scaffold draft specs with pre-linked tests.paths "
            "and targeted [NEEDS CLARIFICATION] markers."
        ),
        examples=(
            (
                "spechatch hatch --dry-run",
                "Preview ranked starter-spec candidates across the current repository.",
            ),
            (
                "spechatch hatch src/payments --write",
                "Scaffold draft specs for discovered modules under src/payments and sync ROADMAP.md.",
            ),
            (
                "spechatch hatch -i --limit 10",
                "Interactively select from the top 10 discovered candidates to hatch into draft specs.",
            ),
            (
                "spechatch hatch --lang-filter php --all --dry-run",
                "Preview all PHP (Laravel/Symfony) draft specs that would be created without writing.",
            ),
        ),
        exit_codes=(
            ("0", "Discovery or scaffolding completed cleanly."),
            ("1", "Invalid target path, uninitialized repo in write mode, or invalid flag value."),
        ),
        see_also=("setup", "new", "clarify", "inspect"),
    ),
    "search": CommandDoc(
        description=(
            "Deterministic, zero-dependency local full-text search across all project specs "
            "(specification.md, plan.md, tasks.md, EPIC.md, bugfixes, hotfixes, brainstorms, "
            "nice-to-haves) and DEC-* architectural decisions (including choice, rationale, "
            "rejected alternatives, and scope globs). Uses field-weighted BM25 with exact-ID "
            "and phrase boosts, deduplicating multi-file specs to one top hit per record."
        ),
        examples=(
            (
                'spechatch search "webhook digest"',
                "Search all local specs and decisions and print ranked snippets with file locations.",
            ),
            (
                'spechatch search "sqlite" --kind decision',
                "Search only DEC-* architectural decisions (including rejected alternatives).",
            ),
            (
                'spechatch search "sandbox" --epic E-0007 --status done --json',
                "Filter matches by epic and status and emit structured JSON output.",
            ),
            (
                'spechatch search "timeout" --section "Acceptance Criteria" --limit 5',
                "Search only within Acceptance Criteria sections, capped at 5 results.",
            ),
        ),
        files=(
            ("specs/", "Local specifications and single-file spec records indexed on demand."),
            (
                "specs/decisions/",
                "Standalone DEC-* architectural decision files indexed on demand.",
            ),
        ),
        exit_codes=(
            ("0", "Search completed cleanly (with zero or more matches)."),
            ("1", "Empty query, invalid --limit or --kind, or missing spechatch.project.yml."),
        ),
        see_also=("ask", "understand", "decisions", "status"),
    ),
    "ask": CommandDoc(
        description=(
            "Deterministic, zero-LLM documentation Q&A against the official locale-aware "
            "guides index at https://spechatch.dev[/<lang>]/guides/index.json (supports en-US, "
            "it-IT, es-ES, fr-FR with automatic fallback to en-US). Caches the index locally "
            "with ETag validation and falls back cleanly to the built-in CLI reference when "
            "offline or when --offline is passed."
        ),
        examples=(
            (
                'spechatch ask "how do I configure sandbox"',
                "Search English guides (default en-US) and print ranked excerpts with links.",
            ),
            (
                'spechatch ask "come configurare sandbox" --locale it-IT',
                "Search the Italian guides index at https://spechatch.dev/it/guides/index.json.",
            ),
            (
                'spechatch ask "architectural decisions" --json --limit 3',
                "Emit structured JSON matches for AI agent consumption via the spechatch-ask skill.",
            ),
            (
                'spechatch ask "secret put" --offline',
                "Search local cache or built-in CLI reference without network access.",
            ),
        ),
        files=(
            (
                "~/.cache/spechatch/guides-index-<lang>.json",
                "Local TTL/ETag cache of the fetched spechatch.dev guides index.",
            ),
        ),
        exit_codes=(
            ("0", "Query completed (with zero or more ranked matches)."),
            ("1", "Invalid query or out-of-range --limit."),
        ),
        see_also=("man", "understand", "doctor", "agents"),
    ),
    "understand": CommandDoc(
        description=(
            "Deterministic, zero-LLM comprehension report explaining what was actually implemented "
            "for a spec, epic (with automatic child-spec roll-up), bugfix, or hotfix. Combines "
            "spec artifacts, BDD Acceptance Criteria, Git commits and diff stats, extracted code "
            "surfaces (endpoints, CLI commands, models, public symbols), and linked test counts. "
            "Supports both engineering (`--audience technical`) and stakeholder "
            "(`--audience non-technical`) briefs in text, Markdown, or JSON."
        ),
        examples=(
            (
                "spechatch understand BUG-0015",
                "Show a technical breakdown of what was implemented for BUG-0015.",
            ),
            (
                "spechatch understand E-0006 --audience non-technical",
                "Generate a plain-English stakeholder brief rolling up all child specs in E-0006.",
            ),
            (
                "spechatch understand 000090 --format json",
                "Emit the full structured evidence bundle as JSON for AI agent consumption.",
            ),
            (
                "spechatch understand 000090 --format markdown --no-git",
                "Render a shareable Markdown summary without inspecting Git history.",
            ),
        ),
        exit_codes=(
            ("0", "Comprehension report generated successfully."),
            ("1", "Spec ID not found or repository is not initialized."),
        ),
        see_also=("inspect", "hatch", "roadmap", "status"),
    ),
    "setup": CommandDoc(
        description=(
            "Guided 0-to-hero repository onboarding and setup command group. Running bare "
            "`spechatch setup` or `spechatch setup wizard` orchestrates repository scanning, "
            "`spechatch.project.yml`, `specs/constitution.md`, optional Architecture Blueprint, "
            "AI IDE target sync / Universal "
            "Agent Compiler, optional skill/rule packs, managed Git pre-commit hooks, copy-paste "
            "MCP config, optional Incubator URL/database secrets & superuser bootstrap, and a "
            "final local `spechatch doctor` health summary."
        ),
        examples=(
            (
                "spechatch setup",
                "Launch the interactive 7-step setup wizard in the current repository.",
            ),
            (
                "spechatch setup wizard --yes",
                "Run non-interactively using detected repository defaults.",
            ),
            (
                "spechatch setup wizard --dry-run --yes",
                "Preview all planned setup actions without creating or modifying files.",
            ),
            (
                "spechatch setup summarize --format markdown -o ONBOARDING.md",
                "Export a secret-free Markdown onboarding summary of the repository setup.",
            ),
            (
                "spechatch setup self-update --dry-run",
                "Check PyPI for a newer spechatch release and preview the upgrade command safely.",
            ),
        ),
        exit_codes=(
            ("0", "Setup wizard completed cleanly (or dry-run preview succeeded)."),
            ("1", "Non-interactive stdin without --yes, invalid locale, or setup error."),
            ("130", "Interactive setup cancelled by user (Ctrl+C)."),
        ),
        files=(
            (
                "spechatch.project.yml",
                "Created or updated from repository scan and wizard answers.",
            ),
            ("specs/constitution.md", "Generated from repository scan when selected."),
            (".spechatch/.env", "Optional Incubator secrets stored with mode 0600."),
        ),
        see_also=("init", "constitute", "agents", "doctor"),
    ),
}


_ENV_DESCRIPTIONS: dict[str, str] = {
    "url": "Base URL of the optional spechatch Incubator server.",
    "config": "Path to spechatch.project.yml (overridden by --config).",
    "locale": "Default BCP 47 locale for generated templates and roadmap (en-US, es-ES, it-IT, fr-FR, de-DE).",
    "author": "Default author handle auto-populated into frontmatter authors: by spechatch new.",
    "incubator_auto_sync": "Set true so MCP tools automatically sync with the Incubator when remote is omitted.",
    "api_key": "Bearer API key (shk_...) for authenticating against the Incubator.",
    "api_token": "Legacy alias for SPECHATCH_API_KEY.",
    "database_url": "SQLAlchemy connection URL for PostgreSQL/Neon, MySQL/MariaDB, or SQLite (server/operator only).",
    "table_prefix": "Table prefix applied to Incubator SQLModel and Alembic tables (server/operator only).",
    "auth_enabled": "Enforce Bearer API keys, RBAC, and human-only approvals (default: true; server/operator only).",
    "admin_username": "Headless bootstrap superuser username (server/operator only).",
    "admin_password": "Headless bootstrap superuser password (server/operator only).",
    "bootstrap_api_key": "Optional deterministic initial shk_... API key for headless bootstrap.",
}


def _roff_escape(text: str) -> str:
    """Escape backslashes, hyphens, and leading roff macro characters."""
    escaped = text.replace("\\", "\\\\").replace("-", "\\-")
    safe_lines: list[str] = []
    for line in escaped.splitlines():
        if line.startswith((".", "'")):
            safe_lines.append(f"\\&{line}")
        else:
            safe_lines.append(line)
    return "\n".join(safe_lines)


def _get_subparsers_action(parser: argparse.ArgumentParser) -> argparse._SubParsersAction | None:  # type: ignore[type-arg]
    for action in parser._actions:
        if isinstance(action, argparse._SubParsersAction):
            return action
    return None


def _get_subcommand_help_map(parser: argparse.ArgumentParser) -> dict[str, str]:
    sub = _get_subparsers_action(parser)
    if sub is None:
        return {}
    return {item.dest: (item.help or "") for item in sub._choices_actions}


def _format_action_spec(action: argparse.Action) -> str:
    if action.option_strings:
        flags = ", ".join(action.option_strings)
        if action.nargs != 0 and not isinstance(
            action,
            (
                argparse._StoreTrueAction,
                argparse._StoreFalseAction,
                argparse._HelpAction,
                argparse._VersionAction,
            ),
        ):
            meta = action.metavar or action.dest.upper()
            if isinstance(meta, tuple):
                meta = " ".join(meta)
            return f"{flags} {meta}"
        return flags
    meta = action.metavar or action.dest
    if isinstance(meta, tuple):
        meta = " ".join(meta)
    return str(meta)


def _render_actions_section(actions: list[argparse.Action]) -> list[str]:
    lines: list[str] = []
    for action in actions:
        if isinstance(action, argparse._SubParsersAction):
            continue
        if action.help == argparse.SUPPRESS:
            continue
        spec = _roff_escape(_format_action_spec(action))
        help_text = _roff_escape(action.help or "")
        lines.append(".TP")
        lines.append(f".B {spec}")
        if help_text:
            lines.append(help_text)
    return lines


def _render_environment_section() -> list[str]:
    lines: list[str] = [".SH ENVIRONMENT"]
    for field_name, field_info in SpechatchSettings.model_fields.items():
        env_var = f"SPECHATCH_{field_name.upper()}"
        desc = _ENV_DESCRIPTIONS.get(field_name, f"Runtime setting for '{field_name}'.")
        default = field_info.default
        if default is not None and default != "":
            desc = f"{desc} (default: {default})"
        lines.append(".TP")
        lines.append(f".B {_roff_escape(env_var)}")
        lines.append(_roff_escape(desc))
    return lines


def render_root_manpage(
    parser: argparse.ArgumentParser,
    *,
    version: str,
    local_commands: frozenset[str],
    incubator_commands: frozenset[str],
    today: date | None = None,
) -> str:
    """Render the top-level `spechatch(1)` Unix man page in roff format."""
    date_str = (today or date.today()).isoformat()
    help_map = _get_subcommand_help_map(parser)

    lines: list[str] = [
        f'.TH SPECHATCH 1 "{date_str}" "spechatch {version}" "User Commands"',
        ".SH NAME",
        "spechatch \\- Spec\\-Driven Development CLI, Native MCP Server, and Multi\\-Project Incubator",
        ".SH SYNOPSIS",
        ".B spechatch",
        "[\\fB\\-\\-version\\fR] [\\fB\\-\\-config\\fR \\fIPATH\\fR] [\\fB\\-\\-lang\\fR \\fILOCALE\\fR] \\fICOMMAND\\fR [\\fIOPTIONS\\fR]",
        ".SH DESCRIPTION",
        _roff_escape(
            "spechatch keeps specifications as the living source of truth across one or many "
            "repositories. All Local SDD commands work 100% standalone without a running server "
            "or database (supporting BCP 47 locales en-US, es-ES, it-IT, fr-FR, de-DE, AI agent "
            "skills/rules for Antigravity, Cursor, Claude Code, and Codex, deterministic roadmaps, "
            "pre-commit drift guards, and a native MCP server)."
        ),
        ".PP",
        _roff_escape(
            "Optional Incubator & Team commands connect to a stateless FastAPI + SQLModel server "
            "(backed by PostgreSQL/Neon, MySQL/MariaDB, or SQLite) for atomic sequential ID "
            "allocation, soft advisory TTL leases, human-only approval checkpoints, living "
            "revisions, epic DAG queues, and live CI test health attribution."
        ),
        ".SH OPTIONS",
    ]
    lines.extend(_render_actions_section(list(parser._actions)))

    lines.append(".SH COMMANDS")
    lines.append(".SS Local SDD Commands")
    for cmd in sorted(local_commands):
        if cmd not in help_map:
            continue
        lines.append(".TP")
        lines.append(f".B {_roff_escape(cmd)}")
        lines.append(_roff_escape(help_map[cmd]))

    lines.append(".SS Incubator & Team Commands (optional)")
    for cmd in sorted(incubator_commands):
        if cmd not in help_map:
            continue
        lines.append(".TP")
        lines.append(f".B {_roff_escape(cmd)}")
        lines.append(_roff_escape(help_map[cmd]))

    lines.extend(_render_environment_section())

    lines.extend(
        [
            ".SH FILES",
            ".TP",
            ".I spechatch.project.yml",
            _roff_escape(
                "Repository configuration (paths, counters, locale, statuses, runners, agent targets, entrypoints)."
            ),
            ".TP",
            ".I specs/constitution.md",
            _roff_escape("Phase 0 engineering guardrails and quality gates."),
            ".TP",
            ".I specs/ROADMAP.md",
            _roff_escape(
                "Deterministically generated roadmap of all epics, specs, bugfixes, and hotfixes."
            ),
            ".TP",
            ".I .spechatch/.env",
            _roff_escape("Repo-local secrets file (auto-gitignored, chmod 0600)."),
            ".TP",
            ".I ~/.config/spechatch/.env",
            _roff_escape("User-global secrets file (chmod 0600)."),
            ".SH EXAMPLES",
            ".TP",
            f".B {_roff_escape('spechatch init --scan --lang en-US && spechatch constitute --scan')}",
            _roff_escape(
                "Initialize spechatch.project.yml and specs/constitution.md from a repo scan."
            ),
            ".TP",
            ".B " + _roff_escape('spechatch new spec "OAuth Login Flow"'),
            _roff_escape("Scaffold a new multi-file specification with the next sequential ID."),
            ".TP",
            f".B {_roff_escape('spechatch verify --staged && spechatch test run --remote')}",
            _roff_escape(
                "Run staged drift verification, execute test runners, and ingest health to the Incubator."
            ),
            ".TP",
            f".B {_roff_escape('spechatch create makefile --append && make sh-help')}",
            _roff_escape("Append managed sh-* Makefile shortcuts to your project Makefile."),
            ".TP",
            f".B {_roff_escape('spechatch ping')}",
            _roff_escape(
                "Check Incubator server availability and live database latency (pass --db to wake Neon directly)."
            ),
            ".TP",
            f".B {_roff_escape('spechatch man new')}",
            _roff_escape("Open the dedicated manual page for any subcommand."),
            ".SH EXIT STATUS",
            ".TP",
            ".B 0",
            _roff_escape("Command completed successfully."),
            ".TP",
            ".B 1",
            _roff_escape(
                "Configuration error, validation/drift failure, test failure, or unreachable Incubator."
            ),
            ".SH SEE ALSO",
            _roff_escape(
                "Run 'spechatch man <command>' for detailed documentation and examples on any "
                "subcommand, or 'spechatch man --install' to install native man pages into "
                "~/.local/share/man/man1."
            ),
        ]
    )

    return "\n".join(lines) + "\n"


def render_command_manpage(
    parser: argparse.ArgumentParser,
    command: str,
    *,
    version: str,
    today: date | None = None,
) -> str:
    """Render a per-command `spechatch-<command>(1)` Unix man page in roff format."""
    sub = _get_subparsers_action(parser)
    if sub is None or not isinstance(sub.choices, dict) or command not in sub.choices:
        valid = (
            ", ".join(sorted(sub.choices.keys())) if sub and isinstance(sub.choices, dict) else ""
        )
        raise ManPageError(f"Unknown command '{command}'. Available commands: {valid}")

    cmd_parser = sub.choices[command]
    if not isinstance(cmd_parser, argparse.ArgumentParser):
        raise ManPageError(f"Command '{command}' does not expose a subparser.")

    help_map = _get_subcommand_help_map(parser)
    summary = help_map.get(command, f"spechatch {command} subcommand")
    doc = COMMAND_DOCS.get(command)
    description = doc.description if doc is not None else (cmd_parser.description or summary)
    date_str = (today or date.today()).isoformat()
    title_upper = f"SPECHATCH-{command.upper()}"

    usage_line = re.sub(r"\x1b\[[0-9;]*[A-Za-z]", "", cmd_parser.format_usage())
    usage_line = " ".join(usage_line.split())
    if usage_line.lower().startswith("usage:"):
        usage_line = usage_line[6:].strip()

    lines: list[str] = [
        f'.TH "{_roff_escape(title_upper)}" 1 "{date_str}" "spechatch {version}" "User Commands"',
        ".SH NAME",
        f"{_roff_escape(f'spechatch-{command}')} \\- {_roff_escape(summary)}",
        ".SH SYNOPSIS",
        f".B {_roff_escape(usage_line)}",
        ".SH DESCRIPTION",
        _roff_escape(description),
    ]

    positionals = [
        a
        for a in cmd_parser._actions
        if not a.option_strings and not isinstance(a, argparse._SubParsersAction)
    ]
    optionals = [a for a in cmd_parser._actions if a.option_strings]

    if positionals:
        lines.append(".SH ARGUMENTS")
        lines.extend(_render_actions_section(positionals))

    if optionals:
        lines.append(".SH OPTIONS")
        lines.extend(_render_actions_section(optionals))

    nested_sub = _get_subparsers_action(cmd_parser)
    if nested_sub is not None and isinstance(nested_sub.choices, dict):
        nested_help = _get_subcommand_help_map(cmd_parser)
        lines.append(".SH SUBCOMMANDS")
        for sub_name in sorted(nested_sub.choices.keys()):
            sub_parser = nested_sub.choices[sub_name]
            lines.append(f".SS {_roff_escape(sub_name)}")
            if nested_help.get(sub_name):
                lines.append(_roff_escape(nested_help[sub_name]))
            if isinstance(sub_parser, argparse.ArgumentParser):
                sub_actions = [
                    a
                    for a in sub_parser._actions
                    if not isinstance(a, (argparse._SubParsersAction, argparse._HelpAction))
                ]
                lines.extend(_render_actions_section(sub_actions))

    if doc is not None and doc.examples:
        lines.append(".SH EXAMPLES")
        for example_cmd, example_desc in doc.examples:
            lines.append(".TP")
            lines.append(f".B {_roff_escape(example_cmd)}")
            lines.append(_roff_escape(example_desc))

    if doc is not None and doc.files:
        lines.append(".SH FILES")
        for file_path, file_desc in doc.files:
            lines.append(".TP")
            lines.append(f".I {_roff_escape(file_path)}")
            lines.append(_roff_escape(file_desc))

    exit_codes = doc.exit_codes if doc is not None else _STD_EXIT_CODES
    lines.append(".SH EXIT STATUS")
    for code, meaning in exit_codes:
        lines.append(".TP")
        lines.append(f".B {_roff_escape(code)}")
        lines.append(_roff_escape(meaning))

    lines.append(".SH SEE ALSO")
    refs = [".BR spechatch (1)"]
    if doc is not None:
        for related in doc.see_also:
            refs.append(f".BR {_roff_escape(f'spechatch-{related}')} (1)")
    lines.append(",\n".join(refs))

    return "\n".join(lines) + "\n"


def install_manpages(
    parser: argparse.ArgumentParser,
    target_dir: Path,
    *,
    version: str,
    local_commands: frozenset[str],
    incubator_commands: frozenset[str],
    today: date | None = None,
) -> list[Path]:
    """Write `spechatch.1` and every `spechatch-<cmd>.1` page into `target_dir`."""
    try:
        target_dir.mkdir(parents=True, exist_ok=True)
    except OSError as exc:
        raise ManPageError(f"Failed to create man directory {target_dir}: {exc}") from exc

    written: list[Path] = []
    root_path = target_dir / "spechatch.1"
    try:
        root_content = render_root_manpage(
            parser,
            version=version,
            local_commands=local_commands,
            incubator_commands=incubator_commands,
            today=today,
        )
        root_path.write_text(root_content, encoding="utf-8")
        written.append(root_path)

        sub = _get_subparsers_action(parser)
        if sub is not None and isinstance(sub.choices, dict):
            for cmd in sorted(sub.choices.keys()):
                cmd_path = target_dir / f"spechatch-{cmd}.1"
                cmd_content = render_command_manpage(parser, cmd, version=version, today=today)
                cmd_path.write_text(cmd_content, encoding="utf-8")
                written.append(cmd_path)
    except OSError as exc:
        raise ManPageError(f"Failed to write man pages to {target_dir}: {exc}") from exc

    return written


def view_manpage(roff_content: str, *, page_name: str = "spechatch.1") -> int:
    """Open `roff_content` in the system `man` pager, falling back cleanly to stdout."""
    man_bin = shutil.which("man")
    if man_bin is None:
        print(
            "Warning: 'man' executable not found on PATH; printing raw roff source.",
            file=sys.stderr,
        )
        print(roff_content, end="")
        return 0

    with tempfile.TemporaryDirectory(prefix="spechatch-man-") as tmp_dir:
        page_path = Path(tmp_dir) / page_name
        page_path.write_text(roff_content, encoding="utf-8")
        proc = subprocess.run([man_bin, str(page_path)], check=False)
        return proc.returncode


def _md_clean(text: str | None) -> str:
    if not text or text == argparse.SUPPRESS:
        return ""
    return " ".join(text.split()).replace("|", "\\|")


def _md_usage(parser: argparse.ArgumentParser, cmd_path: str) -> str:
    parts = [cmd_path]
    for action in parser._actions:
        if action.option_strings:
            if "-h" in action.option_strings:
                continue
            opt = action.option_strings[-1]
            if action.nargs == 0:
                parts.append(f"[{opt}]")
            elif action.choices:
                ch = "|".join(str(c) for c in action.choices)
                parts.append(f"[{opt} {{{ch}}}]")
            else:
                mv = str(action.metavar or action.dest.upper())
                parts.append(f"[{opt} {mv}]")
        elif isinstance(action, argparse._SubParsersAction):
            ch = "|".join(sorted(action.choices.keys()))
            parts.append(f"<{ch}>")
        else:
            mv = str(action.metavar or action.dest)
            if action.nargs in ("?", "*"):
                parts.append(f"[{mv}]")
            elif action.nargs == "+":
                parts.append(f"<{mv}...>")
            else:
                parts.append(f"<{mv}>")
    return " ".join(parts)


def _md_options_table(parser: argparse.ArgumentParser) -> list[str]:
    rows: list[str] = []
    for action in parser._actions:
        if isinstance(action, argparse._SubParsersAction):
            continue
        if action.option_strings and "-h" in action.option_strings:
            continue
        if action.option_strings:
            flag_str = ", ".join(f"`{o}`" for o in action.option_strings)
            if action.nargs != 0:
                if action.choices:
                    flag_str += " " + "/".join(f"`{c}`" for c in action.choices)
                else:
                    mv = str(action.metavar or action.dest.upper())
                    flag_str += f" `{mv}`"
        else:
            mv = str(action.metavar or action.dest)
            flag_str = f"`{mv}`"
            if action.choices:
                flag_str += " (" + ", ".join(f"`{c}`" for c in action.choices) + ")"
        desc = _md_clean(action.help) or "—"
        if action.required and action.option_strings:
            desc = f"*(required)* {desc}"
        rows.append(f"| {flag_str} | {desc} |")
    if not rows:
        return []
    return ["| Argument / Option | Description |", "| :--- | :--- |", *rows, ""]


def _md_subcommands(parser: argparse.ArgumentParser, prefix: str, level: int) -> list[str]:
    out: list[str] = []
    for action in parser._actions:
        if isinstance(action, argparse._SubParsersAction) and isinstance(action.choices, dict):
            help_map = {item.dest: _md_clean(item.help) for item in action._choices_actions}
            for name in sorted(action.choices.keys()):
                sub = action.choices[name]
                if not isinstance(sub, argparse.ArgumentParser):
                    continue
                full = f"{prefix} {name}"
                hashes = "#" * min(level, 6)
                out.extend([f"{hashes} `{full}`", ""])
                if help_map.get(name):
                    out.extend([help_map[name], ""])
                out.extend(["```bash", _md_usage(sub, full), "```", ""])
                out.extend(_md_options_table(sub))
                out.extend(_md_subcommands(sub, full, level + 1))
    return out


def _render_md_command_block(
    cmd: str,
    sub: argparse.ArgumentParser,
    all_cmds: set[str],
    *,
    heading_level: int = 2,
) -> list[str]:
    doc = COMMAND_DOCS.get(cmd)
    hashes = "#" * heading_level
    lines: list[str] = [f"{hashes} `spechatch {cmd}`", ""]
    if doc:
        lines.extend([doc.description, ""])
    lines.extend(["```bash", _md_usage(sub, f"spechatch {cmd}"), "```", ""])
    lines.extend(_md_options_table(sub))
    lines.extend(_md_subcommands(sub, f"spechatch {cmd}", heading_level + 1))
    if doc and doc.examples:
        lines.extend(["**Examples:**", "", "```bash"])
        for ex_cmd, ex_desc in doc.examples:
            lines.extend([f"# {ex_desc}", ex_cmd, ""])
        if lines[-1] == "":
            lines.pop()
        lines.extend(["```", ""])
    if doc and doc.files:
        lines.extend(["**Relevant Files:**", ""])
        for fpath, fdesc in doc.files:
            lines.append(f"- `{fpath}` — {fdesc}")
        lines.append("")
    if doc and doc.exit_codes:
        codes = " · ".join(f"`{code}` {desc}" for code, desc in doc.exit_codes)
        lines.extend([f"**Exit Codes:** {codes}", ""])
    if doc and doc.see_also:
        see = ", ".join(f"[`spechatch {s}`](#spechatch-{s})" for s in doc.see_also if s in all_cmds)
        if see:
            lines.extend([f"**See also:** {see}", ""])
    return lines


def render_markdown_reference(
    parser: argparse.ArgumentParser,
    command: str | None = None,
    *,
    local_commands: frozenset[str] = frozenset(),
    incubator_commands: frozenset[str] = frozenset(),
) -> str:
    """Render deterministic GitHub-Flavored Markdown CLI reference from the live parser."""
    sub_action = _get_subparsers_action(parser)
    subparsers: dict[str, argparse.ArgumentParser] = {}
    if sub_action is not None and isinstance(sub_action.choices, dict):
        for name, sub in sub_action.choices.items():
            if isinstance(sub, argparse.ArgumentParser):
                subparsers[str(name)] = sub

    all_cmds = set(subparsers.keys())

    if command is not None:
        if command not in subparsers:
            available = ", ".join(sorted(all_cmds))
            raise ManPageError(f"Unknown command '{command}'. Available commands: {available}")
        block = _render_md_command_block(command, subparsers[command], all_cmds, heading_level=1)
        return "\n".join(block).rstrip() + "\n"

    local_cmds = sorted(c for c in subparsers if c in local_commands)
    incubator_cmds = sorted(c for c in subparsers if c in incubator_commands)
    other_cmds = sorted(
        c for c in subparsers if c not in local_commands and c not in incubator_commands
    )

    lines: list[str] = [
        "# Complete CLI Reference",
        "",
        "Complete reference of every `spechatch` command, nested subcommand, flag, option, example, file, and exit code — generated directly from the live CLI parser (`spechatch man --markdown`).",
        "",
        "---",
        "",
        "## Global Options",
        "",
        "```bash",
        "spechatch [--version] [--config PATH] [--lang LOCALE] <command> [options]",
        "```",
        "",
        *_md_options_table(parser),
        "---",
        "",
        "## Commands Index",
        "",
    ]
    if local_cmds:
        lines.append(
            "- **Local SDD Commands:** "
            + " · ".join(f"[`{c}`](#spechatch-{c})" for c in local_cmds)
        )
    if incubator_cmds:
        lines.append(
            "- **Incubator & Team Commands (optional):** "
            + " · ".join(f"[`{c}`](#spechatch-{c})" for c in incubator_cmds)
        )
    if other_cmds:
        lines.append(
            "- **Other Commands:** " + " · ".join(f"[`{c}`](#spechatch-{c})" for c in other_cmds)
        )
    lines.extend(["", "---", ""])

    for cmd in sorted(subparsers.keys()):
        lines.extend(_render_md_command_block(cmd, subparsers[cmd], all_cmds, heading_level=2))
        lines.extend(["---", ""])

    if lines[-2:] == ["---", ""]:
        lines = lines[:-2]

    return "\n".join(lines).rstrip() + "\n"
