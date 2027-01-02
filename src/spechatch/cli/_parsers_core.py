"""Core CLI subparsers (init through estimate) (000151)."""

from __future__ import annotations

from typing import Any

from spechatch.agent_compiler import IMPORT_SOURCES
from spechatch.cli._common import _add_list_sync_subparsers
from spechatch.completion import SUPPORTED_SHELLS
from spechatch.i18n import SUPPORTED_LOCALES
from spechatch.links import VALID_LINK_KINDS, VALID_LINK_PROVIDERS, VALID_LINK_RELATIONS
from spechatch.specs import PROMOTE_TARGET_KINDS


def register_core_parsers(subparsers: Any) -> None:
    init_parser = subparsers.add_parser(
        "init",
        help="Generate spechatch.project.yml for this repository.",
    )
    init_parser.add_argument(
        "--scan",
        action="store_true",
        help="Scan the repository to pre-populate project metadata, runners, and entrypoints.",
    )
    init_parser.add_argument(
        "--force",
        action="store_true",
        help="Overwrite an existing spechatch.project.yml.",
    )
    init_parser.add_argument(
        "--project",
        default=None,
        help="Explicit project slug (defaults to scanned name or directory name).",
    )
    init_parser.add_argument(
        "--lang",
        dest="init_lang",
        default=None,
        help=f"Default project locale written to spechatch.project.yml ({', '.join(SUPPORTED_LOCALES)}).",
    )
    init_parser.add_argument(
        "--auto-packs",
        action="store_true",
        help="Automatically enable stack-detected Tier 2 rule packs (use with --scan).",
    )
    init_parser.add_argument(
        "--packs",
        default=None,
        metavar="NAMES",
        help="Comma-separated bundled skills or rule packs to enable in spechatch.project.yml.",
    )

    man_parser = subparsers.add_parser(
        "man",
        help="View, print, or install Unix man pages for spechatch commands.",
    )
    man_parser.add_argument(
        "target_command",
        nargs="?",
        default=None,
        metavar="COMMAND",
        help="Optional subcommand name (e.g. new, roadmap, secret). Omit for spechatch(1).",
    )
    man_mode = man_parser.add_mutually_exclusive_group()
    man_mode.add_argument(
        "--raw",
        action="store_true",
        help="Print raw roff/troff man page source to stdout instead of opening the pager.",
    )
    man_mode.add_argument(
        "--install",
        action="store_true",
        help="Install spechatch.1 and all spechatch-<command>.1 man pages locally.",
    )
    man_mode.add_argument(
        "--markdown",
        action="store_true",
        help="Export GitHub-Flavored Markdown reference (full CLI or single COMMAND) to stdout or -o PATH.",
    )
    man_parser.add_argument(
        "--dir",
        default=None,
        metavar="PATH",
        help="Target directory for --install (defaults to ~/.local/share/man/man1).",
    )
    man_parser.add_argument(
        "-o",
        "--output",
        dest="output",
        default=None,
        metavar="PATH",
        help="Write --markdown output to PATH instead of stdout (e.g. docs/cli-reference.md).",
    )

    completion_parser = subparsers.add_parser(
        "completion",
        help="Generate or install shell autocompletion scripts (zsh, bash, fish).",
    )
    completion_parser.add_argument(
        "shell",
        choices=SUPPORTED_SHELLS,
        help="Target shell (zsh, bash, or fish).",
    )
    completion_parser.add_argument(
        "--install",
        action="store_true",
        help="Install the completion script into the shell's user completion directory.",
    )
    completion_parser.add_argument(
        "--dir",
        default=None,
        metavar="PATH",
        help="Custom target directory for --install.",
    )

    doctor_parser = subparsers.add_parser(
        "doctor",
        help="Run a single-command health and configuration audit of this spechatch workspace.",
    )
    doctor_parser.add_argument(
        "--skip-remote",
        action="store_true",
        help="Skip the Incubator HTTP/DB health probe (for offline workspaces).",
    )
    doctor_parser.add_argument(
        "--timeout",
        type=float,
        default=5.0,
        help="HTTP timeout in seconds for the Incubator probe (default: 5.0).",
    )
    doctor_parser.add_argument(
        "--strict",
        action="store_true",
        help="Treat warnings as failures (exit code 1).",
    )
    doctor_parser.add_argument(
        "--tokens",
        action="store_true",
        help="Measure static per-session AI context token footprint (rules, skill frontmatter, global decisions, MCP schemas).",
    )
    doctor_parser.add_argument(
        "--token-budget",
        dest="token_budget",
        type=int,
        default=None,
        metavar="N",
        help="Warn when always-on workspace context exceeds N estimated tokens (implies --tokens; default: 4000).",
    )
    doctor_parser.add_argument(
        "--json",
        dest="as_json",
        action="store_true",
        help="Print diagnostic report as machine-readable JSON.",
    )

    mcp_parser = subparsers.add_parser(
        "mcp",
        help="Start the native Model Context Protocol (MCP) server for AI coding agents.",
    )
    mcp_parser.add_argument(
        "--transport",
        choices=("stdio", "streamable-http"),
        default="stdio",
        help="MCP transport mode (default: stdio).",
    )
    mcp_parser.add_argument(
        "--host",
        default="127.0.0.1",
        help="Bind host when using --transport streamable-http (default: 127.0.0.1).",
    )
    mcp_parser.add_argument(
        "--port",
        type=int,
        default=8788,
        help="Bind port when using --transport streamable-http (default: 8788).",
    )
    mcp_parser.add_argument(
        "--profile",
        choices=("full", "core"),
        default=None,
        help=(
            "MCP tool exposure profile: 'full' (default, all 11 tools) or 'core' "
            "(5 essential lifecycle tools: context, new_spec, clarify, verify, roadmap_sync). "
            "Overrides SPECHATCH_MCP_PROFILE."
        ),
    )

    for hc_name, hc_help in (
        (
            "healthcheck",
            "Check Incubator server health and live database latency (or ping DB directly with --db).",
        ),
        (
            "ping",
            "Alias for 'healthcheck': ping the Incubator server and backing database.",
        ),
    ):
        hc_parser = subparsers.add_parser(hc_name, help=hc_help)
        hc_parser.add_argument(
            "--db",
            dest="db_only",
            action="store_true",
            help="Ping SPECHATCH_DATABASE_URL directly (SELECT 1) without requiring a running server.",
        )
        hc_parser.add_argument(
            "--timeout",
            type=float,
            default=15.0,
            help="HTTP request timeout in seconds (default: 15.0 for scale-to-zero DB wakeups).",
        )
        hc_parser.add_argument(
            "--json",
            dest="as_json",
            action="store_true",
            help="Print healthcheck results as machine-readable JSON.",
        )

    const_parser = subparsers.add_parser(
        "constitute",
        help="Generate starter constitution.md at paths.constitution_file from spechatch.project.yml.",
    )
    const_parser.add_argument(
        "--scan",
        action="store_true",
        help="Scan the repository to pre-populate tech stack details in constitution.md.",
    )
    const_parser.add_argument(
        "--template",
        default=None,
        help="Optional path to a custom constitution Markdown template file.",
    )
    const_parser.add_argument(
        "--force",
        action="store_true",
        help="Overwrite an existing constitution file.",
    )

    create_parser = subparsers.add_parser(
        "create",
        help="Scaffold high-level project documents (e.g. architecture blueprints).",
    )
    create_sub = create_parser.add_subparsers(dest="subcommand")
    bp_parser = create_sub.add_parser(
        "blueprint",
        help="Create a blueprint Markdown file from a built-in or custom template.",
    )
    bp_parser.add_argument("--name", required=True, help="Blueprint title/name.")
    bp_parser.add_argument(
        "--template",
        default=None,
        help="Optional path to a custom Markdown template file.",
    )
    bp_parser.add_argument(
        "--output",
        default=None,
        help="Optional output file path (defaults to <slug>-blueprint.md).",
    )
    bp_parser.add_argument(
        "--force",
        action="store_true",
        help="Overwrite an existing blueprint file.",
    )

    mk_parser = create_sub.add_parser(
        "makefile",
        help="Generate or append a Makefile with low-typing sh-* spechatch shortcuts.",
    )
    mk_parser.add_argument(
        "--dir",
        default=None,
        metavar="PATH",
        help="Target directory where the Makefile will be created (defaults to project root).",
    )
    mk_parser.add_argument(
        "--output",
        default=None,
        metavar="PATH",
        help="Output filename or path (defaults to Makefile inside --dir).",
    )
    mk_parser.add_argument(
        "--runner",
        default=None,
        metavar="CMD",
        help="Override spechatch command prefix (auto-detects 'uv run spechatch' or 'spechatch').",
    )
    mk_parser.add_argument(
        "--local-only",
        action="store_true",
        help="Include only standalone Local SDD shortcuts (omit Incubator targets).",
    )
    mk_parser.add_argument(
        "--append",
        action="store_true",
        help="Non-destructively append or update the managed spechatch block in an existing Makefile.",
    )
    mk_parser.add_argument(
        "--force",
        action="store_true",
        help="Overwrite an existing Makefile completely.",
    )

    jf_parser = create_sub.add_parser(
        "justfile",
        help="Generate or append a cross-platform justfile with sh-* spechatch recipes.",
    )
    jf_parser.add_argument(
        "--dir",
        default=None,
        metavar="PATH",
        help="Target directory where the justfile will be created (defaults to project root).",
    )
    jf_parser.add_argument(
        "--output",
        default=None,
        metavar="PATH",
        help="Output filename or path (defaults to justfile inside --dir).",
    )
    jf_parser.add_argument(
        "--runner",
        default=None,
        metavar="CMD",
        help="Override spechatch command prefix (auto-detects 'uv run spechatch' or 'spechatch').",
    )
    jf_parser.add_argument(
        "--local-only",
        action="store_true",
        help="Include only standalone Local SDD recipes (omit Incubator recipes).",
    )
    jf_parser.add_argument(
        "--append",
        action="store_true",
        help="Non-destructively append or update the managed spechatch block in an existing justfile.",
    )
    jf_parser.add_argument(
        "--force",
        action="store_true",
        help="Overwrite an existing justfile completely.",
    )
    jf_parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Preview the rendered justfile without writing to disk.",
    )

    skills_parser = subparsers.add_parser(
        "skills",
        help="List or sync bundled SDD agent skills.",
    )
    _add_list_sync_subparsers(skills_parser, "skills")

    rules_parser = subparsers.add_parser(
        "rules",
        help="List or sync bundled rule packs, command entrypoints, and Cursor mirrors.",
    )
    _add_list_sync_subparsers(rules_parser, "rules")

    agents_parser = subparsers.add_parser(
        "agents",
        help="List, sync, or install skills and rules from public marketplaces.",
    )
    agents_sub = _add_list_sync_subparsers(agents_parser, "skills and rules")
    check_p = agents_sub.add_parser(
        "check",
        help="Verify compiled agent target files match canonical sources (exit 1 on drift).",
    )
    check_p.add_argument(
        "--targets",
        default=None,
        help="Optional comma-separated IDE target override (e.g. cursor,claude,windsurf).",
    )
    import_p = agents_sub.add_parser(
        "import",
        help="Import brownfield IDE rules and skills into agents.compiler.source_dir.",
    )
    import_p.add_argument(
        "--from",
        dest="from_source",
        default="auto",
        choices=("auto", *IMPORT_SOURCES),
        help="IDE source to import from (default: auto-detect all known IDEs).",
    )
    import_p.add_argument(
        "--dry-run",
        action="store_true",
        help="Preview planned canonical imports without writing any files.",
    )
    import_p.add_argument(
        "--force",
        action="store_true",
        help="Overwrite existing canonical files in agents.compiler.source_dir.",
    )
    push_p = agents_sub.add_parser(
        "push",
        help="Publish a versioned org agent pack to the Incubator registry (maintainer+).",
    )
    push_p.add_argument("name", help="Pack name (matches ^[a-z0-9][a-z0-9_-]*$).")
    push_p.add_argument(
        "--version",
        required=True,
        help="SemVer version for the published pack (e.g. 1.0.0).",
    )
    push_p.add_argument(
        "--dir",
        dest="pack_dir",
        default=None,
        help="Source directory to package (default: .spechatch/packs/<name>).",
    )
    push_p.add_argument(
        "--description",
        default="",
        help="Optional short description of the org pack.",
    )
    pull_p = agents_sub.add_parser(
        "pull",
        help="Pull a versioned org agent pack from the Incubator registry.",
    )
    pull_p.add_argument("name", help="Org pack name to pull.")
    pull_p.add_argument(
        "--version",
        default=None,
        help="Specific version to pull (default: latest published version).",
    )
    pull_p.add_argument(
        "--dest",
        default=None,
        help="Optional destination directory (default: .spechatch/packs/<name>).",
    )
    pull_p.add_argument(
        "--sync",
        action="store_true",
        help="Immediately compile/sync agent targets after pulling.",
    )
    reg_p = agents_sub.add_parser(
        "registry",
        help="List org agent packs published on the Incubator registry.",
    )
    reg_p.add_argument(
        "--all-versions",
        action="store_true",
        help="Show all published versions instead of only the latest version per pack.",
    )
    market_p = agents_sub.add_parser(
        "market",
        help="Discover, security-scan, install, and update skills from public GitHub repos or JSON indexes.",
    )
    market_sub = market_p.add_subparsers(dest="market_command")

    mk_list = market_sub.add_parser(
        "list",
        help="List skills available in a public GitHub repo ('owner/repo') or JSON index URL.",
    )
    mk_list.add_argument(
        "source", help="GitHub repo ('owner/repo' or 'owner/repo@ref') or JSON index URL."
    )
    mk_list.add_argument("--ref", default=None, help="Branch, tag, or commit SHA override.")
    mk_list.add_argument("--json", dest="as_json", action="store_true", help="Emit JSON output.")

    mk_search = market_sub.add_parser(
        "search",
        help="Search configured agents.marketplaces (or --source repos) by keyword.",
    )
    mk_search.add_argument("query", help="Keyword to search in skill names and descriptions.")
    mk_search.add_argument(
        "--source",
        dest="sources",
        action="append",
        default=[],
        metavar="SOURCE",
        help="Override or specify marketplace source(s) to search (repeatable).",
    )
    mk_search.add_argument("--json", dest="as_json", action="store_true", help="Emit JSON output.")

    mk_install = market_sub.add_parser(
        "install",
        help="Security-scan and install a skill into .spechatch/packs/skills/<name>/.",
    )
    mk_install.add_argument(
        "source", help="GitHub repo ('owner/repo' or 'owner/repo@ref') or JSON index URL."
    )
    mk_install.add_argument(
        "skill_name",
        nargs="?",
        default=None,
        help="Skill name to install (optional when repo contains a single skill).",
    )
    mk_install.add_argument("--ref", default=None, help="Branch, tag, or commit SHA override.")
    mk_install.add_argument(
        "--force",
        action="store_true",
        help="Override pre-install security scan blocks.",
    )
    mk_install.add_argument(
        "--sync",
        action="store_true",
        help="Immediately sync installed skill across configured IDE targets.",
    )
    mk_install.add_argument("--json", dest="as_json", action="store_true", help="Emit JSON output.")

    mk_update = market_sub.add_parser(
        "update",
        help="Re-fetch and re-scan installed marketplace skills from their recorded sources.",
    )
    mk_update.add_argument(
        "skill_name",
        nargs="?",
        default=None,
        help="Optional single installed skill name to update (updates all when omitted).",
    )
    mk_update.add_argument(
        "--force",
        action="store_true",
        help="Override pre-install security scan blocks.",
    )
    mk_update.add_argument(
        "--sync",
        action="store_true",
        help="Immediately re-sync updated skills across configured IDE targets.",
    )
    mk_update.add_argument("--json", dest="as_json", action="store_true", help="Emit JSON output.")

    new_parser = subparsers.add_parser(
        "new",
        help="Scaffold a new spec using configured counters and templates.",
    )
    new_parser.add_argument("kind", help="Spec kind (e.g. spec, epic, bugfix, hotfix, brainstorm).")
    new_parser.add_argument("title", help="Human-readable spec title.")
    new_parser.add_argument("--epic", default=None, help="Owning epic ID (e.g. E-0001).")
    new_parser.add_argument(
        "--depends-on",
        default=None,
        help="Comma-separated upstream spec IDs.",
    )
    new_parser.add_argument(
        "--version",
        dest="spec_version",
        default=None,
        help="Target or shipped SemVer version (e.g. 0.4.1).",
    )
    new_parser.add_argument(
        "--author",
        default=None,
        help="Author handle (defaults to SPECHATCH_AUTHOR if set).",
    )
    new_parser.add_argument(
        "--offline",
        action="store_true",
        help="Allocate a non-colliding DRAFT-YYYYMMDD-<slug> ID without advancing counters.",
    )
    new_sync_group = new_parser.add_mutually_exclusive_group()
    new_sync_group.add_argument(
        "--remote",
        action="store_true",
        help="Allocate the spec ID atomically from the configured incubator server.",
    )
    new_sync_group.add_argument(
        "--local",
        dest="local_only",
        action="store_true",
        help="Force local-only creation even when SPECHATCH_INCUBATOR_AUTO_SYNC=true.",
    )
    new_parser.add_argument("--id", default=None, help="Explicit spec ID override.")
    new_parser.add_argument(
        "--link",
        dest="links",
        action="append",
        default=[],
        metavar="URL_OR_REF",
        help="Attach an external tracker/PR/doc URL or configured shorthand (repeatable).",
    )
    new_parser.add_argument(
        "--no-hooks",
        action="store_true",
        help="Skip configured before-spec and after-spec hooks.",
    )

    link_parser = subparsers.add_parser(
        "link",
        help="Link specs to external trackers, PRs, GitHub Projects, or docs locally in frontmatter.",
    )
    link_sub = link_parser.add_subparsers(dest="link_command", metavar="<add|remove|list>")

    link_add_p = link_sub.add_parser(
        "add",
        help="Link one or more specs to an external URL or configured tracker shorthand.",
    )
    link_add_p.add_argument(
        "targets",
        nargs="+",
        metavar="SPEC_ID... URL_OR_REF",
        help="One or more spec IDs followed by the external URL or configured shorthand key.",
    )
    link_add_p.add_argument(
        "--provider",
        choices=sorted(VALID_LINK_PROVIDERS),
        default=None,
        help="Override detected external provider (e.g. jira, github, linear, custom).",
    )
    link_add_p.add_argument(
        "--kind",
        choices=sorted(VALID_LINK_KINDS),
        default=None,
        help="Override detected link kind (issue, pr, mr, project, doc, design, incident, custom).",
    )
    link_add_p.add_argument(
        "--relation",
        choices=sorted(VALID_LINK_RELATIONS),
        default=None,
        help="Semantic relation to the spec (default: tracks).",
    )
    link_add_p.add_argument(
        "--title",
        default=None,
        help="Optional human-readable title for the external reference.",
    )
    link_add_sync = link_add_p.add_mutually_exclusive_group()
    link_add_sync.add_argument(
        "--remote",
        action="store_true",
        help="Sync added link(s) to the configured Incubator server.",
    )
    link_add_sync.add_argument(
        "--local",
        dest="local_only",
        action="store_true",
        help="Force local-only update even when SPECHATCH_INCUBATOR_AUTO_SYNC=true.",
    )
    link_add_p.add_argument(
        "--json",
        dest="as_json",
        action="store_true",
        help="Emit machine-readable JSON output.",
    )

    link_rm_p = link_sub.add_parser(
        "remove",
        help="Remove a linked external reference (by ref or URL) from one or more specs.",
    )
    link_rm_p.add_argument(
        "targets",
        nargs="+",
        metavar="SPEC_ID... REF_OR_URL",
        help="One or more spec IDs followed by the external ref or URL to remove.",
    )
    link_rm_sync = link_rm_p.add_mutually_exclusive_group()
    link_rm_sync.add_argument(
        "--remote",
        action="store_true",
        help="Delete matching link(s) on the configured Incubator server.",
    )
    link_rm_sync.add_argument(
        "--local",
        dest="local_only",
        action="store_true",
        help="Force local-only removal even when SPECHATCH_INCUBATOR_AUTO_SYNC=true.",
    )
    link_rm_p.add_argument(
        "--json",
        dest="as_json",
        action="store_true",
        help="Emit machine-readable JSON output.",
    )

    link_ls_p = link_sub.add_parser(
        "list",
        help="List external links for a spec or reverse-lookup specs by external ref.",
    )
    link_ls_p.add_argument(
        "spec_id",
        nargs="?",
        default=None,
        help="Optional spec ID to filter by (omit to list/reverse-lookup across all specs).",
    )
    link_ls_p.add_argument(
        "--provider",
        choices=sorted(VALID_LINK_PROVIDERS),
        default=None,
        help="Filter links by provider.",
    )
    link_ls_p.add_argument(
        "--kind",
        choices=sorted(VALID_LINK_KINDS),
        default=None,
        help="Filter links by kind.",
    )
    link_ls_p.add_argument(
        "--ref",
        default=None,
        help="Reverse-lookup specs linked to a specific external ref (e.g. PROJ-123, #42).",
    )
    link_ls_sync = link_ls_p.add_mutually_exclusive_group()
    link_ls_sync.add_argument(
        "--remote",
        action="store_true",
        help="Query links across all branches via the configured Incubator server.",
    )
    link_ls_sync.add_argument(
        "--local",
        dest="local_only",
        action="store_true",
        help="Query local Git frontmatter only (default).",
    )
    link_ls_p.add_argument(
        "--json",
        dest="as_json",
        action="store_true",
        help="Emit machine-readable JSON output.",
    )

    promote_parser = subparsers.add_parser(
        "promote",
        help="Promote a brainstorm (BS-*) or nice-to-have (NTH-*) spec to a full spec or epic.",
    )
    promote_parser.add_argument(
        "spec_id",
        help="Source brainstorm or nice-to-have spec ID (e.g. BS-0001, NTH-0001).",
    )
    promote_parser.add_argument(
        "--to",
        dest="to_kind",
        choices=PROMOTE_TARGET_KINDS,
        default="spec",
        help="Target spec kind: spec (default) or epic.",
    )
    promote_parser.add_argument(
        "--title",
        default=None,
        help="Optional title override for the promoted spec (defaults to source title).",
    )
    promote_parser.add_argument("--epic", default=None, help="Owning epic ID (e.g. E-0001).")
    promote_parser.add_argument(
        "--depends-on",
        default=None,
        help="Comma-separated upstream spec IDs.",
    )
    promote_parser.add_argument(
        "--version",
        dest="spec_version",
        default=None,
        help="Target SemVer version (e.g. 0.27.0).",
    )
    promote_parser.add_argument(
        "--author",
        default=None,
        help="Author handle (defaults to SPECHATCH_AUTHOR or source authors).",
    )
    promote_sync_group = promote_parser.add_mutually_exclusive_group()
    promote_sync_group.add_argument(
        "--remote",
        action="store_true",
        help="Atomically allocate target ID from the incubator and upsert both specs.",
    )
    promote_sync_group.add_argument(
        "--local",
        dest="local_only",
        action="store_true",
        help="Force local-only promotion even when SPECHATCH_INCUBATOR_AUTO_SYNC=true.",
    )
    promote_parser.add_argument("--id", default=None, help="Explicit target spec ID override.")
    promote_parser.add_argument(
        "--force",
        action="store_true",
        help="Allow re-promoting a spec that already has promoted_to set.",
    )
    promote_parser.add_argument(
        "--no-hooks",
        action="store_true",
        help="Skip configured after-spec hooks.",
    )

    step_parser = subparsers.add_parser(
        "step",
        help="Report tasks.md progress for a spec and optionally sync to the incubator.",
    )
    step_parser.add_argument(
        "spec_id",
        nargs="+",
        metavar="SPEC_ID",
        help="One or more spec IDs to inspect/sync (space- or comma-separated).",
    )
    step_sync_group = step_parser.add_mutually_exclusive_group()
    step_sync_group.add_argument(
        "--remote",
        action="store_true",
        help="Upsert updated task counts to the incubator ledger.",
    )
    step_sync_group.add_argument(
        "--local",
        dest="local_only",
        action="store_true",
        help="Skip remote upsert even when SPECHATCH_INCUBATOR_AUTO_SYNC=true.",
    )

    transition_parser = subparsers.add_parser(
        "transition",
        help="Validate and transition a spec's lifecycle status, sync roadmap, and notify Incubator.",
    )
    transition_parser.add_argument(
        "spec_id",
        metavar="SPEC_ID",
        help="Spec ID to transition (e.g. 000124, E-0009, BUG-0017).",
    )
    transition_parser.add_argument(
        "status",
        metavar="STATUS",
        help="Target status declared in spechatch.project.yml (e.g. approved, in_progress, in_review, done).",
    )
    transition_parser.add_argument(
        "--version",
        default=None,
        help="Optional release version (e.g. 0.139.2) written atomically alongside status.",
    )
    transition_parser.add_argument(
        "--force",
        action="store_true",
        help="Override statuses.transitions or requires_no_ambiguity guards.",
    )
    transition_parser.add_argument(
        "--json",
        action="store_true",
        help="Emit machine-readable JSON output.",
    )
    transition_sync_group = transition_parser.add_mutually_exclusive_group()
    transition_sync_group.add_argument(
        "--remote",
        action="store_true",
        help="Upsert updated status to the Incubator ledger.",
    )
    transition_sync_group.add_argument(
        "--local",
        "--no-remote",
        dest="local_only",
        action="store_true",
        help="Skip remote upsert even when SPECHATCH_INCUBATOR_AUTO_SYNC=true.",
    )

    install_hooks_parser = subparsers.add_parser(
        "install-hooks",
        help="Install or uninstall the managed .git/hooks/pre-commit shim.",
    )
    install_hooks_parser.add_argument(
        "--force",
        action="store_true",
        help="Overwrite an existing unmanaged pre-commit hook.",
    )
    install_hooks_parser.add_argument(
        "--uninstall",
        action="store_true",
        help="Remove the managed pre-commit hook.",
    )

    verify_parser = subparsers.add_parser(
        "verify",
        help="Run pre-commit/CI spec validation, roadmap drift, and staged spec-drift checks.",
    )
    verify_parser.add_argument(
        "--staged",
        action="store_true",
        help="Inspect staged Git files for spec-to-implementation drift.",
    )
    verify_parser.add_argument(
        "--diff",
        dest="diff_base",
        default=None,
        metavar="BASE",
        help="Inspect files changed on HEAD relative to merge-base with BASE (e.g. origin/main).",
    )
    verify_parser.add_argument(
        "--spec",
        dest="spec_id",
        default=None,
        metavar="SPEC_ID",
        help="Evaluate scope-creep guard strictly against this spec ID (e.g. 000042).",
    )
    verify_parser.add_argument(
        "--strict-scope",
        dest="strict_scope",
        action="store_true",
        help="Elevate spec_scope_creep findings from warning to error.",
    )
    verify_parser.add_argument(
        "--lint-tests",
        dest="lint_tests",
        action="store_true",
        help=(
            "Run polyglot anti-fake-green static test linting (Python, JS/TS, Go, Rust, PHP) "
            "across linked tests.paths."
        ),
    )
    verify_parser.add_argument(
        "--coverage",
        dest="coverage",
        action="store_true",
        help="Detect orphan/unspecced source file edits across --staged or --diff changes (000159).",
    )
    verify_parser.add_argument(
        "--allow-orphan",
        dest="allow_orphan",
        action="store_true",
        help="Suppress unspecced_code_change findings for chore/Dependabot PRs while still reporting coverage.",
    )
    verify_parser.add_argument(
        "--run-linked",
        action="store_true",
        help="Execute linked test commands declared in spec frontmatter.",
    )
    verify_parser.add_argument(
        "--no-roadmap",
        action="store_true",
        help="Skip roadmap drift verification.",
    )
    verify_parser.add_argument(
        "--json",
        dest="as_json",
        action="store_true",
        help="Emit machine-readable JSON verification report.",
    )

    attest_parser = subparsers.add_parser(
        "attest",
        help="Generate or verify a deterministic SHA-256 Release Truth Bundle JSON manifest.",
    )
    attest_parser.add_argument(
        "-o",
        "--output",
        dest="output",
        default=None,
        metavar="PATH",
        help="Write the Truth Bundle JSON to PATH (default: print to stdout).",
    )
    attest_parser.add_argument(
        "--junit",
        dest="junit_paths",
        action="append",
        default=[],
        metavar="XML",
        help="Include JUnit XML test summary in the Truth Bundle (repeatable).",
    )
    attest_parser.add_argument(
        "--sarif",
        dest="sarif_paths",
        action="append",
        default=[],
        metavar="SARIF",
        help="Include SARIF 2.1.0 security scan summary in the Truth Bundle (repeatable).",
    )
    attest_parser.add_argument(
        "--lint-tests",
        dest="lint_tests",
        action="store_true",
        help="Include polyglot anti-fake-green test linting in the bundle verification section.",
    )
    attest_parser.add_argument(
        "--version",
        dest="version",
        default=None,
        metavar="VER",
        help="Override the recorded project version in the Truth Bundle.",
    )
    attest_parser.add_argument(
        "--verify",
        dest="verify_path",
        default=None,
        metavar="BUNDLE_JSON",
        help="Verify an existing Truth Bundle JSON for SHA-256 tampering and repo drift.",
    )
    attest_parser.add_argument(
        "--json",
        dest="as_json",
        action="store_true",
        help="Emit machine-readable JSON output when running --verify.",
    )

    changelog_parser = subparsers.add_parser(
        "changelog",
        help="Generate Keep a Changelog Markdown or JSON from completed specs.",
    )
    changelog_parser.add_argument(
        "--version",
        dest="version",
        default=None,
        metavar="VER",
        help="Render release notes for a single SemVer version (e.g. 0.39.0).",
    )
    changelog_parser.add_argument(
        "-o",
        "--output",
        dest="output",
        default=None,
        metavar="PATH",
        help="Write rendered Markdown to PATH instead of stdout (e.g. CHANGELOG.md).",
    )
    changelog_parser.add_argument(
        "--include-unreleased",
        action="store_true",
        help="Include active non-done specs under an [Unreleased] section.",
    )
    changelog_parser.add_argument(
        "--json",
        dest="as_json",
        action="store_true",
        help="Emit structured JSON instead of Markdown.",
    )

    retro_parser = subparsers.add_parser(
        "retro",
        help="Generate an offline-first, evidence-based sprint, release, or epic retrospective.",
    )
    retro_parser.add_argument(
        "--since",
        default=None,
        help="Relative lookback window (e.g. 7d, 2w, 1m). Mutually exclusive with --from.",
    )
    retro_parser.add_argument(
        "--from",
        dest="date_from",
        default=None,
        help="Start date (YYYY-MM-DD, inclusive).",
    )
    retro_parser.add_argument(
        "--to",
        dest="date_to",
        default=None,
        help="End date (YYYY-MM-DD, inclusive).",
    )
    retro_parser.add_argument(
        "--epic",
        default=None,
        help="Filter retrospective to a single epic ID (e.g. E-0009).",
    )
    retro_parser.add_argument(
        "--format",
        dest="output_format",
        choices=("markdown", "json", "text"),
        default="markdown",
        help="Output format: markdown (default), json, or text.",
    )
    retro_parser.add_argument(
        "-o",
        "--output",
        default=None,
        help="Write the retrospective report to a file instead of stdout.",
    )
    retro_parser.add_argument(
        "--config",
        default=None,
        help="Path to spechatch.project.yml (default: spechatch.project.yml).",
    )

    git_parser = subparsers.add_parser(
        "git",
        help="Offline-first Git workflow helpers grounded in SpecHatch metadata.",
    )
    git_sub = git_parser.add_subparsers(dest="git_action")

    git_pr_p = git_sub.add_parser(
        "pr",
        help="Generate a deterministic PR title and template-driven PR description from a Git branch range.",
    )
    git_pr_p.add_argument(
        "--title",
        action="store_true",
        help="Output only the suggested PR title (when omitted along with --description, outputs both).",
    )
    git_pr_p.add_argument(
        "--description",
        action="store_true",
        help="Output only the rendered PR description Markdown (when omitted along with --title, outputs both).",
    )
    git_pr_p.add_argument(
        "--from-branch",
        default=None,
        help="Source branch or Git ref (default: git.default_from_branch or current HEAD branch).",
    )
    git_pr_p.add_argument(
        "--to-branch",
        default=None,
        help="Target base branch or Git ref (default: git.default_merge_branch for feature branches, git.default_base_branch from merge branch, or auto-detected).",
    )
    git_pr_p.add_argument(
        "--template",
        default=None,
        help="Path to a PR description template file (overrides git.pr_template).",
    )
    git_pr_p.add_argument(
        "--no-auto-check",
        action="store_true",
        help="Keep template checklist items unchecked (- [ ]) instead of auto-checking (- [x]).",
    )
    git_pr_p.add_argument(
        "-o",
        "--output",
        default=None,
        help="Write the generated PR output to a UTF-8 file instead of stdout.",
    )
    git_pr_p.add_argument(
        "--json",
        dest="as_json",
        action="store_true",
        help="Emit structured JSON output instead of Markdown/text.",
    )
    git_pr_p.add_argument(
        "--lang",
        default=None,
        help="Locale override for the built-in fallback PR template (e.g. en-US, it-IT, es-ES, fr-FR, de-DE).",
    )
    git_pr_p.add_argument(
        "--config",
        default=None,
        help="Path to spechatch.project.yml (default: spechatch.project.yml).",
    )

    estimate_parser = subparsers.add_parser(
        "estimate",
        help="Set, roll up, clear, or calibrate Fibonacci complexity estimates (1, 2, 3, 5, 8, 13, 21).",
    )
    estimate_parser.add_argument(
        "target",
        help="Spec/epic ID (e.g. '000145'), 'calibrate', or 'clear'.",
    )
    estimate_parser.add_argument(
        "points",
        nargs="?",
        default=None,
        help="Fibonacci complexity card (1, 2, 3, 5, 8, 13, 21), or spec ID when target is 'clear'.",
    )
    estimate_parser.add_argument(
        "--from-tasks",
        action="store_true",
        help="Sum optional [N] Fibonacci task tags from tasks.md and round up to the nearest Fibonacci card.",
    )
    estimate_parser.add_argument(
        "--clear",
        action="store_true",
        help="Remove the estimate field from the target spec's frontmatter.",
    )
    estimate_parser.add_argument(
        "--no-sync",
        action="store_true",
        help="Skip automatic specs/ROADMAP.md regeneration after updating the estimate.",
    )
    estimate_parser.add_argument(
        "--json",
        dest="as_json",
        action="store_true",
        help="Emit structured JSON output.",
    )
    estimate_parser.add_argument(
        "--config",
        default=None,
        help="Path to spechatch.project.yml (default: spechatch.project.yml).",
    )
