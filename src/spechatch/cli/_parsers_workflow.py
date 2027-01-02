"""Workflow & Incubator CLI subparsers (ci through revalidate) (000151)."""

from __future__ import annotations

from typing import Any


def register_workflow_parsers(subparsers: Any) -> None:
    ci_parser = subparsers.add_parser(
        "ci",
        help="Scaffold GitHub Actions verification workflows and generate PR spec summaries.",
    )
    ci_sub = ci_parser.add_subparsers(dest="ci_action")

    ci_init_p = ci_sub.add_parser(
        "init",
        help="Scaffold .github/workflows/spechatch-verify.yml for PR verification and commenting.",
    )
    ci_init_p.add_argument(
        "--provider",
        choices=["github"],
        default="github",
        help="CI provider template (default: github).",
    )
    ci_init_p.add_argument(
        "--path",
        default=None,
        metavar="PATH",
        help="Output workflow path (default: .github/workflows/spechatch-verify.yml).",
    )
    ci_init_p.add_argument(
        "--branches",
        default="main,develop",
        metavar="CSV",
        help="Comma-separated trigger branches (default: main,develop).",
    )
    ci_init_p.add_argument(
        "--python-version",
        default="3.11",
        metavar="VER",
        help="Python version for setup-uv (default: 3.11).",
    )
    ci_init_p.add_argument(
        "--no-remote",
        action="store_true",
        help="Omit optional Incubator --remote test-health upload wiring.",
    )
    ci_init_p.add_argument(
        "--no-pr-comment",
        action="store_true",
        help="Omit the idempotent PR summary comment step and pull-requests: write permission.",
    )
    ci_init_p.add_argument(
        "--force",
        action="store_true",
        help="Overwrite an existing workflow file.",
    )
    ci_init_p.add_argument(
        "--dry-run",
        action="store_true",
        help="Print the rendered workflow to stdout without writing to disk.",
    )

    ci_summary_p = ci_sub.add_parser(
        "summary",
        help="Verify specs and emit a Markdown or JSON PR summary (touched specs, AC progress, findings).",
    )
    ci_summary_p.add_argument(
        "--base",
        dest="base_ref",
        default=None,
        metavar="REF",
        help="Git base ref to diff changed files against (e.g. origin/main).",
    )
    ci_summary_p.add_argument(
        "--no-roadmap",
        action="store_true",
        help="Skip specs/ROADMAP.md drift verification.",
    )
    ci_fmt_group = ci_summary_p.add_mutually_exclusive_group()
    ci_fmt_group.add_argument(
        "--markdown",
        action="store_true",
        help="Emit GitHub-Flavored Markdown with idempotent PR comment marker (default).",
    )
    ci_fmt_group.add_argument(
        "--json",
        dest="as_json",
        action="store_true",
        help="Emit structured JSON instead of Markdown.",
    )
    ci_summary_p.add_argument(
        "-o",
        "--output",
        dest="output",
        default=None,
        metavar="PATH",
        help="Write rendered summary to PATH in addition to/instead of stdout.",
    )

    ci_pr_comment_p = ci_sub.add_parser(
        "pr-comment",
        help="Render a deterministic, sticky Markdown or JSON PR review comment (000156).",
    )
    ci_pr_comment_p.add_argument(
        "--diff",
        "--base",
        dest="diff_base",
        default=None,
        metavar="REF",
        help="Git base ref for merge-base diff (e.g. origin/main).",
    )
    ci_pr_comment_p.add_argument(
        "--lint-tests",
        action="store_true",
        help="Run test-file linting checks during verification.",
    )
    ci_pr_comment_p.add_argument(
        "--coverage",
        action="store_true",
        help="Include orphan/unspecced source file coverage detection in the PR comment (000159).",
    )
    ci_pr_comment_p.add_argument(
        "--allow-orphan",
        dest="allow_orphan",
        action="store_true",
        help="Suppress unspecced_code_change findings while still reporting spec coverage.",
    )
    ci_pr_comment_p.add_argument(
        "--include-security",
        action="store_true",
        help="Include offline security audit summary and findings.",
    )
    ci_pr_comment_p.add_argument(
        "--no-roadmap",
        action="store_true",
        help="Skip specs/ROADMAP.md drift verification.",
    )
    ci_pr_comment_p.add_argument(
        "--no-footer",
        action="store_true",
        help="Suppress the SpecHatch attribution footer in Markdown output.",
    )
    ci_pr_fmt_group = ci_pr_comment_p.add_mutually_exclusive_group()
    ci_pr_fmt_group.add_argument(
        "--markdown",
        action="store_true",
        help="Emit sticky GitHub-Flavored Markdown PR comment (default).",
    )
    ci_pr_fmt_group.add_argument(
        "--json",
        dest="as_json",
        action="store_true",
        help="Emit structured PRCommentReport JSON instead of Markdown.",
    )
    ci_pr_comment_p.add_argument(
        "-o",
        "--output",
        dest="output",
        default=None,
        metavar="PATH",
        help="Write rendered PR comment to PATH instead of stdout.",
    )

    clarify_parser = subparsers.add_parser(
        "clarify",
        help="Audit spec ambiguities, resolve [NEEDS CLARIFICATION] markers, and promote to clarified.",
    )
    clarify_parser.add_argument(
        "spec_id",
        nargs="+",
        metavar="SPEC_ID",
        help="One or more target specification IDs (space- or comma-separated, e.g. 000052 BUG-0001).",
    )
    clarify_parser.add_argument(
        "--interactive",
        action="store_true",
        help="Prompt interactively to resolve each [NEEDS CLARIFICATION] marker.",
    )
    clarify_parser.add_argument(
        "--answer",
        dest="answers",
        action="append",
        default=[],
        metavar="N=TEXT",
        help="Resolve marker #N non-interactively (repeatable, e.g. --answer 1='30m TTL').",
    )
    clarify_parser.add_argument(
        "--mark-clarified",
        action="store_true",
        help="Transition frontmatter status to 'clarified' and sync ROADMAP.md once 0 blocking ambiguities remain.",
    )
    clarify_sync = clarify_parser.add_mutually_exclusive_group()
    clarify_sync.add_argument(
        "--remote",
        action="store_true",
        help="Upsert the clarified spec to the Incubator ledger.",
    )
    clarify_sync.add_argument(
        "--local",
        action="store_true",
        help="Keep status transition local even when SPECHATCH_INCUBATOR_AUTO_SYNC=true.",
    )
    clarify_parser.add_argument(
        "--json",
        dest="as_json",
        action="store_true",
        help="Emit machine-readable JSON clarify report.",
    )

    inspect_parser = subparsers.add_parser(
        "inspect",
        help="Inspect specs for structural conformance against configured templates.",
    )
    inspect_parser.add_argument(
        "spec_id",
        nargs="*",
        default=[],
        metavar="SPEC_ID",
        help="Optional spec ID(s) to inspect (space- or comma-separated). Inspects all when omitted.",
    )
    inspect_parser.add_argument(
        "--kind",
        default=None,
        help="Filter inspection to a specific spec kind (e.g. spec, bugfix, hotfix, epic).",
    )
    inspect_parser.add_argument(
        "--active-only",
        dest="active_only",
        action="store_true",
        help="Skip terminal/closed specs (done, archived, rejected, deprecated).",
    )
    inspect_parser.add_argument(
        "--strict",
        action="store_true",
        help="Treat warnings (such as unfilled template placeholders) as failures.",
    )
    inspect_parser.add_argument(
        "--lang",
        default=None,
        help="Override template locale for inspection (e.g. en-US, it-IT, es-ES, fr-FR, de-DE).",
    )
    inspect_parser.add_argument(
        "--json",
        dest="as_json",
        action="store_true",
        help="Emit machine-readable JSON template conformance report.",
    )

    resolve_parser = subparsers.add_parser(
        "resolve",
        help="Deterministically resolve duplicate spec IDs and conflicted ROADMAP.md after merges.",
    )
    resolve_parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Preview planned renumbering and roadmap regeneration without writing files.",
    )
    resolve_parser.add_argument(
        "--keep",
        action="append",
        default=None,
        metavar="PATH",
        help="Spec path that should retain its original ID when resolving a duplicate (repeatable).",
    )
    resolve_parser.add_argument(
        "--json",
        dest="as_json",
        action="store_true",
        help="Emit machine-readable JSON resolution report.",
    )

    version_parser = subparsers.add_parser(
        "version",
        help="Inspect or bump the project version across manifests (SemVer & CalVer).",
    )
    version_parser.add_argument(
        "--file",
        dest="files",
        action="append",
        default=None,
        metavar="PATH",
        help="Explicit manifest path to inspect/update (repeatable; overrides auto-discovery).",
    )
    version_parser.add_argument(
        "--remote",
        action="store_true",
        help="Query or atomically allocate the project version on the Incubator server.",
    )
    version_parser.add_argument(
        "--local",
        action="store_true",
        help="Force local-only operation even when SPECHATCH_INCUBATOR_AUTO_SYNC=true.",
    )
    version_parser.add_argument(
        "--json",
        dest="as_json",
        action="store_true",
        help="Emit machine-readable JSON output.",
    )
    version_sub = version_parser.add_subparsers(dest="version_command")

    ver_show = version_sub.add_parser("show", help="Print the current project version.")
    ver_show.add_argument(
        "--file",
        dest="files",
        action="append",
        default=None,
        metavar="PATH",
        help="Explicit manifest path to inspect (repeatable).",
    )
    ver_show.add_argument(
        "--remote",
        action="store_true",
        help="Also fetch the Incubator's tracked version and flag local drift.",
    )
    ver_show.add_argument(
        "--local",
        action="store_true",
        help="Skip Incubator lookup even when SPECHATCH_INCUBATOR_AUTO_SYNC=true.",
    )
    ver_show.add_argument(
        "--json",
        dest="as_json",
        action="store_true",
        help="Emit machine-readable JSON output.",
    )

    ver_bump = version_sub.add_parser(
        "bump",
        help="Bump and synchronize version across project manifests (pyproject.toml, package.json, Cargo.toml, VERSION, README.md).",
    )
    ver_bump.add_argument(
        "target",
        nargs="?",
        default=None,
        help="SemVer part ('patch', 'minor', 'major') or explicit version (e.g. '1.2.3'). Defaults to 'patch'.",
    )
    scheme_group = ver_bump.add_mutually_exclusive_group()
    scheme_group.add_argument(
        "--semver",
        action="store_true",
        help="Use Semantic Versioning (X.Y.Z; default).",
    )
    scheme_group.add_argument(
        "--calver",
        action="store_true",
        help="Use Calendar Versioning (YYYY.MM.MICRO).",
    )
    ver_bump.add_argument(
        "--pre",
        default=None,
        metavar="LABEL",
        help="Create or increment a SemVer pre-release tag (e.g. 'rc', 'alpha', 'beta').",
    )
    ver_bump.add_argument(
        "--file",
        dest="files",
        action="append",
        default=None,
        metavar="PATH",
        help="Explicit manifest path to update (repeatable; overrides auto-discovery).",
    )
    ver_bump.add_argument(
        "--remote",
        action="store_true",
        help="Atomically allocate the next monotonic version on the Incubator before updating local manifests.",
    )
    ver_bump.add_argument(
        "--local",
        action="store_true",
        help="Bump locally only even when SPECHATCH_INCUBATOR_AUTO_SYNC=true.",
    )
    ver_bump.add_argument(
        "--dry-run",
        action="store_true",
        help="Preview version bump and affected files without modifying disk.",
    )
    ver_bump.add_argument(
        "--no-lock",
        action="store_true",
        help="Skip refreshing uv.lock after updating pyproject.toml.",
    )
    ver_bump_cl = ver_bump.add_mutually_exclusive_group()
    ver_bump_cl.add_argument(
        "--changelog",
        dest="changelog",
        action="store_true",
        default=None,
        help="Also regenerate paths.changelog_file from completed specs (overrides changelog.auto_sync).",
    )
    ver_bump_cl.add_argument(
        "--no-changelog",
        dest="changelog",
        action="store_false",
        help="Skip automatic CHANGELOG.md regeneration even when changelog.auto_sync is true.",
    )
    ver_bump.add_argument(
        "--json",
        dest="as_json",
        action="store_true",
        help="Emit machine-readable JSON bump report.",
    )

    incubator_parser = subparsers.add_parser(
        "incubator",
        help="Scaffold Docker files and manage Incubator users, API keys, projects, members, and audit logs.",
    )
    incubator_sub = incubator_parser.add_subparsers(dest="incubator_command")
    inc_init = incubator_sub.add_parser(
        "init",
        help="Generate a PyPI-based Dockerfile and .dockerignore for self-hosting the Incubator.",
    )
    inc_init.add_argument(
        "--path",
        dest="path",
        default=None,
        metavar="DIR",
        help="Target directory for generated Docker files (defaults to current working directory).",
    )
    inc_init.add_argument(
        "--filename",
        dest="filename",
        default="Dockerfile",
        metavar="NAME",
        help="Dockerfile name to create (default: Dockerfile; e.g. Dockerfile.spechatch).",
    )
    inc_init.add_argument(
        "--version",
        dest="version",
        default=None,
        metavar="VER",
        help="Pin spechatch PyPI version in the Dockerfile (default: installed version; or 'latest').",
    )
    inc_init.add_argument(
        "--force",
        action="store_true",
        help="Overwrite existing Dockerfile and .dockerignore if present.",
    )

    inc_user = incubator_sub.add_parser("user", help="Manage Incubator user accounts (superuser).")
    inc_user_sub = inc_user.add_subparsers(dest="user_command")
    iu_list = inc_user_sub.add_parser("list", help="List all user accounts.")
    iu_list.add_argument("--json", dest="as_json", action="store_true", help="Emit JSON output.")

    iu_create = inc_user_sub.add_parser("create", help="Create a new user account.")
    iu_create.add_argument("username", help="Unique username.")
    iu_create.add_argument("--full-name", default=None, help="Optional display name.")
    iu_create.add_argument(
        "--role",
        choices=("member", "superuser"),
        default="member",
        help="Global user role (default: member).",
    )
    iu_create.add_argument(
        "--password",
        default=None,
        help="Initial password (prompted securely via getpass if omitted).",
    )
    iu_create.add_argument("--json", dest="as_json", action="store_true", help="Emit JSON output.")

    iu_update = inc_user_sub.add_parser("update", help="Update a user's profile, role, or status.")
    iu_update.add_argument("user", help="User ID (usr_*) or username.")
    iu_update.add_argument("--full-name", default=None, help="Updated display name.")
    iu_update.add_argument(
        "--role", choices=("member", "superuser"), default=None, help="Updated global role."
    )
    iu_act = iu_update.add_mutually_exclusive_group()
    iu_act.add_argument("--active", action="store_true", help="Mark user active.")
    iu_act.add_argument("--inactive", action="store_true", help="Mark user inactive.")
    iu_update.add_argument("--json", dest="as_json", action="store_true", help="Emit JSON output.")

    for action_name, action_help in (
        ("activate", "Activate a deactivated user account."),
        ("deactivate", "Deactivate a user account (blocks last active superuser)."),
    ):
        p_act = inc_user_sub.add_parser(action_name, help=action_help)
        p_act.add_argument("user", help="User ID (usr_*) or username.")
        p_act.add_argument("--json", dest="as_json", action="store_true", help="Emit JSON output.")

    inc_key = incubator_sub.add_parser("key", help="Manage Incubator API keys (shk_*).")
    inc_key_sub = inc_key.add_subparsers(dest="key_command")
    ik_list = inc_key_sub.add_parser("list", help="List API keys for a user.")
    ik_list.add_argument("user", help="User ID (usr_*) or username.")
    ik_list.add_argument("--json", dest="as_json", action="store_true", help="Emit JSON output.")

    ik_create = inc_key_sub.add_parser("create", help="Mint a new API key (shown once).")
    ik_create.add_argument("user", help="User ID (usr_*) or username.")
    ik_create.add_argument("--name", required=True, help="Descriptive label for the API key.")
    ik_create.add_argument(
        "--actor-type",
        choices=("human", "agent", "ci"),
        default="human",
        help="Actor type (default: human; approvals require human).",
    )
    ik_create.add_argument(
        "--scopes",
        default=None,
        help="Optional comma-separated scope subset (e.g. projects:create).",
    )
    ik_create.add_argument(
        "--expires-days",
        type=int,
        default=None,
        help="Optional key expiration in days (1-365).",
    )
    ik_create.add_argument("--json", dest="as_json", action="store_true", help="Emit JSON output.")

    ik_revoke = inc_key_sub.add_parser("revoke", help="Revoke an API key immediately.")
    ik_revoke.add_argument("key_id", help="API key ID (key_*).")

    inc_proj = incubator_sub.add_parser("project", help="Manage Incubator projects.")
    inc_proj_sub = inc_proj.add_subparsers(dest="project_command")
    ip_list = inc_proj_sub.add_parser("list", help="List accessible projects.")
    ip_list.add_argument("--json", dest="as_json", action="store_true", help="Emit JSON output.")

    ip_show = inc_proj_sub.add_parser("show", help="Show details for a project.")
    ip_show.add_argument("slug", help="Project slug.")
    ip_show.add_argument("--json", dest="as_json", action="store_true", help="Emit JSON output.")

    ip_create = inc_proj_sub.add_parser("create", help="Create a new project (superuser).")
    ip_create.add_argument("slug", help="Unique lowercase project slug (e.g. my-app).")
    ip_create.add_argument("--name", default=None, help="Display name (defaults to slug).")
    ip_create.add_argument("--description", default=None, help="Optional project description.")
    ip_create.add_argument("--json", dest="as_json", action="store_true", help="Emit JSON output.")

    ip_update = inc_proj_sub.add_parser(
        "update", help="Update a project's name, description, or status (owner/superuser)."
    )
    ip_update.add_argument("slug", help="Project slug.")
    ip_update.add_argument("--name", default=None, help="Updated display name.")
    ip_update.add_argument("--description", default=None, help="Updated description.")
    ip_act = ip_update.add_mutually_exclusive_group()
    ip_act.add_argument("--active", action="store_true", help="Mark project active.")
    ip_act.add_argument("--inactive", action="store_true", help="Mark project inactive.")
    ip_update.add_argument("--json", dest="as_json", action="store_true", help="Emit JSON output.")

    for action_name, action_help in (
        ("activate", "Reactivate an archived project (owner/superuser)."),
        ("deactivate", "Deactivate/archive a project (owner/superuser)."),
    ):
        p_act = inc_proj_sub.add_parser(action_name, help=action_help)
        p_act.add_argument("slug", help="Project slug.")
        p_act.add_argument("--json", dest="as_json", action="store_true", help="Emit JSON output.")

    inc_mem = incubator_sub.add_parser(
        "member", help="Manage per-project RBAC memberships (maintainer+/owner/superuser)."
    )
    inc_mem_sub = inc_mem.add_subparsers(dest="member_command")
    im_list = inc_mem_sub.add_parser("list", help="List members of a project.")
    im_list.add_argument("project", help="Project slug.")
    im_list.add_argument("--json", dest="as_json", action="store_true", help="Emit JSON output.")

    im_add = inc_mem_sub.add_parser("add", help="Assign or update a user's role on a project.")
    im_add.add_argument("project", help="Project slug.")
    im_add.add_argument("user", help="User ID (usr_*) or username.")
    im_add.add_argument(
        "--role",
        choices=("owner", "maintainer", "developer", "viewer"),
        required=True,
        help="Project-scoped role to grant.",
    )
    im_add.add_argument("--json", dest="as_json", action="store_true", help="Emit JSON output.")

    im_rm = inc_mem_sub.add_parser("remove", help="Remove a user from a project.")
    im_rm.add_argument("project", help="Project slug.")
    im_rm.add_argument("user", help="User ID (usr_*) or username.")

    inc_audit = incubator_sub.add_parser(
        "audit", help="View recent Incubator auth & admin audit events (superuser)."
    )
    inc_audit.add_argument(
        "--limit", type=int, default=50, help="Maximum audit events to fetch (default: 50)."
    )
    inc_audit.add_argument("--json", dest="as_json", action="store_true", help="Emit JSON output.")

    webhook_parser = subparsers.add_parser(
        "webhook",
        help="Manage project-scoped actionable webhooks on the Incubator server.",
    )
    webhook_sub = webhook_parser.add_subparsers(dest="webhook_command")

    wh_add = webhook_sub.add_parser("add", help="Register a new project webhook.")
    wh_add.add_argument("url", help="Target HTTP(S) webhook URL.")
    wh_add.add_argument(
        "--events",
        default=None,
        help="Comma-separated event filter (e.g. spec.regressed,spec.approved; empty = all).",
    )
    wh_add.add_argument(
        "--format",
        choices=("json", "slack", "discord", "teams"),
        default="json",
        help="Payload format preset (default: json).",
    )
    wh_add.add_argument(
        "--template",
        default=None,
        metavar="PATH",
        help="Optional local JSON or text/Markdown payload template file ({{token}} placeholders).",
    )
    wh_add.add_argument("--secret", default=None, help="Optional HMAC-SHA256 signing secret.")
    wh_add.add_argument("--project", default=None, help="Override project slug.")

    wh_del = webhook_sub.add_parser("delete", help="Delete a registered webhook.")
    wh_del.add_argument("webhook_id", help="Webhook ID (e.g. whk_...).")
    wh_del.add_argument("--project", default=None, help="Override project slug.")

    wh_dlv = webhook_sub.add_parser("deliveries", help="List recent webhook delivery logs.")
    wh_dlv.add_argument("webhook_id", help="Webhook ID (e.g. whk_...).")
    wh_dlv.add_argument("--limit", type=int, default=20, help="Max deliveries to show (1-50).")
    wh_dlv.add_argument("--project", default=None, help="Override project slug.")
    wh_dlv.add_argument("--json", dest="as_json", action="store_true", help="Emit JSON output.")

    wh_list = webhook_sub.add_parser("list", help="List webhooks registered for the project.")
    wh_list.add_argument("--project", default=None, help="Override project slug.")
    wh_list.add_argument("--json", dest="as_json", action="store_true", help="Emit JSON output.")

    wh_test = webhook_sub.add_parser("test", help="Send a signed webhook.ping test delivery.")
    wh_test.add_argument("webhook_id", help="Webhook ID (e.g. whk_...).")
    wh_test.add_argument("--project", default=None, help="Override project slug.")

    wh_toggle = webhook_sub.add_parser("toggle", help="Enable or disable a webhook.")
    wh_toggle.add_argument("webhook_id", help="Webhook ID (e.g. whk_...).")
    wh_toggle_grp = wh_toggle.add_mutually_exclusive_group(required=True)
    wh_toggle_grp.add_argument("--enable", action="store_true", help="Enable the webhook.")
    wh_toggle_grp.add_argument("--disable", action="store_true", help="Disable the webhook.")
    wh_toggle.add_argument("--project", default=None, help="Override project slug.")

    wh_upd = webhook_sub.add_parser(
        "update",
        help="Update a webhook's events, format, or custom payload template.",
    )
    wh_upd.add_argument("webhook_id", help="Webhook ID (e.g. whk_...).")
    wh_upd.add_argument(
        "--events",
        default=None,
        help="Comma-separated event filter (empty string clears filter to all events).",
    )
    wh_upd.add_argument(
        "--format",
        choices=("json", "slack", "discord", "teams"),
        default=None,
        help="Change payload format preset.",
    )
    wh_upd.add_argument(
        "--template",
        default=None,
        metavar="PATH",
        help="Upload a local JSON or text/Markdown payload template file.",
    )
    wh_upd.add_argument(
        "--clear-template",
        action="store_true",
        help="Remove the custom template and revert to the built-in format preset.",
    )
    wh_upd.add_argument("--project", default=None, help="Override project slug.")

    board_parser = subparsers.add_parser(
        "board",
        help="Open the live interactive Spec Board & Dependency Graph in your browser.",
    )
    board_parser.add_argument(
        "--view",
        choices=("board", "graph"),
        default="board",
        help="Initial view to open (default: board).",
    )
    board_parser.add_argument(
        "--no-open",
        dest="no_open",
        action="store_true",
        help="Print the launch URL without automatically opening a browser.",
    )
    board_parser.add_argument(
        "--ttl",
        type=int,
        default=7200,
        help="Browser session duration in seconds (300..86400, default: 7200).",
    )
    board_parser.add_argument(
        "--local",
        dest="local",
        action="store_true",
        help="Serve the Spec Board locally on 127.0.0.1 with zero Incubator server required.",
    )
    board_parser.add_argument(
        "--port",
        type=int,
        default=0,
        help="TCP port for --local mode (default: 0 for an automatic free port).",
    )
    board_parser.add_argument(
        "--project",
        default=None,
        help="Override target Incubator project slug.",
    )
    board_parser.add_argument(
        "--json",
        dest="json_output",
        action="store_true",
        help="Emit machine-readable JSON output.",
    )

    subparsers.add_parser(
        "bootstrap",
        help="Seed incubator counters and ledger rows from existing specs on disk.",
    )

    config_parser = subparsers.add_parser(
        "config",
        help="Inspect, validate, and edit spechatch.project.yml safely from the CLI.",
    )
    config_sub = config_parser.add_subparsers(dest="config_command")

    cfg_show = config_sub.add_parser(
        "show",
        help="Display the validated spechatch.project.yml configuration (or a subtree).",
    )
    cfg_show.add_argument(
        "--section",
        default=None,
        metavar="PATH",
        help="Optional dot-path subtree to display (e.g. agents.compiler, tests).",
    )
    cfg_show.add_argument("--json", action="store_true", help="Emit JSON output.")

    cfg_get = config_sub.add_parser(
        "get",
        help="Read a single dot-path value from spechatch.project.yml.",
    )
    cfg_get.add_argument("key", help="Dot-path key (e.g. locale, agents.compiler.enabled).")
    cfg_get.add_argument("--json", action="store_true", help="Emit JSON output.")

    cfg_set = config_sub.add_parser(
        "set",
        help="Validate and set a dot-path key in spechatch.project.yml.",
    )
    cfg_set.add_argument("key", help="Dot-path key (e.g. agents.compiler.enabled, mode).")
    cfg_set.add_argument("value", help="New value (YAML/JSON coercion applied by schema type).")
    cfg_set.add_argument("--dry-run", action="store_true", help="Validate without writing to disk.")
    cfg_set.add_argument("--json", action="store_true", help="Emit JSON output.")

    cfg_add = config_sub.add_parser(
        "add",
        help="Idempotently append unique values to a list-typed key in spechatch.project.yml.",
    )
    cfg_add.add_argument("key", help="List-typed dot-path key (e.g. agents.targets).")
    cfg_add.add_argument("values", nargs="+", help="One or more values to append.")
    cfg_add.add_argument("--dry-run", action="store_true", help="Validate without writing to disk.")
    cfg_add.add_argument("--json", action="store_true", help="Emit JSON output.")

    cfg_remove = config_sub.add_parser(
        "remove",
        help="Remove values from a list-typed key in spechatch.project.yml.",
    )
    cfg_remove.add_argument("key", help="List-typed dot-path key (e.g. agents.targets).")
    cfg_remove.add_argument("values", nargs="+", help="One or more values to remove.")
    cfg_remove.add_argument(
        "--dry-run", action="store_true", help="Validate without writing to disk."
    )
    cfg_remove.add_argument("--json", action="store_true", help="Emit JSON output.")

    cfg_unset = config_sub.add_parser(
        "unset",
        help="Remove a dynamic map entry or reset an optional field to its schema default.",
    )
    cfg_unset.add_argument(
        "key",
        help="Dot-path key (e.g. tests.runners.pytest, secret_prefix).",
    )
    cfg_unset.add_argument(
        "--dry-run", action="store_true", help="Validate without writing to disk."
    )
    cfg_unset.add_argument("--json", action="store_true", help="Emit JSON output.")

    cfg_validate = config_sub.add_parser(
        "validate",
        help="Validate spechatch.project.yml against the ProjectConfig schema and flag unknown keys.",
    )
    cfg_validate.add_argument("--json", action="store_true", help="Emit JSON output.")

    config_sub.add_parser(
        "path",
        help="Print the resolved path to spechatch.project.yml.",
    )

    serve_parser = subparsers.add_parser(
        "serve",
        help="Start the FastAPI spechatch incubator server.",
    )
    serve_parser.add_argument("--host", default="127.0.0.1", help="Bind host (default 127.0.0.1).")
    serve_parser.add_argument("--port", type=int, default=8787, help="Bind port (default 8787).")
    serve_parser.add_argument("--reload", action="store_true", help="Enable auto-reload for dev.")
    serve_parser.add_argument(
        "--auth",
        action="store_true",
        help="Enforce Bearer API-key authentication and RBAC (default; overrides SPECHATCH_AUTH_ENABLED=false).",
    )
    serve_parser.add_argument(
        "--allow-insecure-open-mode",
        action="store_true",
        help="Start in unauthenticated superuser open mode (sets SPECHATCH_AUTH_ENABLED=false; local dev only).",
    )

    admin_parser = subparsers.add_parser(
        "admin",
        help="Incubator database administration commands (initial superuser setup).",
    )
    admin_sub = admin_parser.add_subparsers(dest="subcommand")
    admin_init = admin_sub.add_parser(
        "init",
        help="One-time interactive creation of the initial superuser and human API key.",
    )
    admin_init.add_argument("--username", default=None, help="Superuser username (default prompt).")
    admin_init.add_argument("--full-name", default=None, help="Superuser full name.")
    admin_init.add_argument(
        "--key-name",
        default="initial-admin-key",
        help="Label for the initial human API key.",
    )
    admin_reset = admin_sub.add_parser(
        "reset-password",
        help="Reset a user's password directly in the DB and optionally rotate their API keys.",
    )
    admin_reset.add_argument("username", help="Username to reset.")
    admin_reset.add_argument(
        "--rotate-key",
        action="store_true",
        help="Revoke all existing API keys for this user and mint a fresh one-time key.",
    )
    admin_reset.add_argument(
        "--key-name",
        default="rotated-admin-key",
        help="Label for the newly rotated API key.",
    )
    admin_transfer = admin_sub.add_parser(
        "transfer-superuser",
        help="Deactivate a departing superuser (revoking all keys) and promote/create a replacement.",
    )
    admin_transfer.add_argument(
        "--from", dest="from_user", required=True, help="Departing superuser username."
    )
    admin_transfer.add_argument(
        "--to", dest="to_user", required=True, help="Replacement superuser username."
    )
    admin_transfer.add_argument(
        "--full-name", default=None, help="Full name if creating a brand-new replacement user."
    )
    admin_transfer.add_argument(
        "--key-name",
        default="transferred-admin-key",
        help="Label for the replacement superuser's new API key.",
    )

    approve_parser = subparsers.add_parser(
        "approve",
        help="Record a human checkpoint approval for a spec phase on the incubator.",
    )
    approve_parser.add_argument(
        "spec_id",
        nargs="+",
        metavar="SPEC_ID",
        help="One or more spec IDs to approve (space- or comma-separated).",
    )
    approve_parser.add_argument(
        "--phase",
        required=True,
        choices=["specify", "clarify", "plan", "tasks", "implement"],
        help="SDD lifecycle phase being approved.",
    )
    approve_parser.add_argument("--comment", default=None, help="Optional reviewer note.")

    revise_parser = subparsers.add_parser(
        "revise",
        help="Open a new living revision with a Change Delta for an existing spec.",
    )
    revise_parser.add_argument("spec_id", help="Spec ID to revise.")
    revise_parser.add_argument("--summary", required=True, help="Revision summary.")
    revise_parser.add_argument("--added", action="append", default=None, help="Added requirement.")
    revise_parser.add_argument(
        "--modified", action="append", default=None, help="Modified requirement."
    )
    revise_parser.add_argument(
        "--removed", action="append", default=None, help="Removed requirement."
    )
    revise_parser.add_argument(
        "--no-local-delta",
        action="store_true",
        help="Do not append the Change Delta section to the local markdown file.",
    )

    claim_parser = subparsers.add_parser(
        "claim",
        help="Acquire, renew, or release a soft advisory TTL lease on a spec.",
    )
    claim_parser.add_argument(
        "spec_id",
        nargs="+",
        metavar="SPEC_ID",
        help="One or more spec IDs to claim or release (space- or comma-separated).",
    )
    claim_parser.add_argument(
        "--ttl", type=int, default=1800, help="Lease TTL in seconds (default 1800)."
    )
    claim_parser.add_argument(
        "--force", action="store_true", help="Override an existing active lease."
    )
    claim_parser.add_argument(
        "--release", action="store_true", help="Release the active lease on this spec."
    )

    epic_parser = subparsers.add_parser(
        "epic",
        help="Inspect epic roll-up progress and unblocked child specs.",
    )
    epic_sub = epic_parser.add_subparsers(dest="subcommand")
    epic_st = epic_sub.add_parser("status", help="Show dynamic progress roll-up for an epic.")
    epic_st.add_argument("epic_id", help="Epic ID (e.g. E-0001).")
    epic_st_sync = epic_st.add_mutually_exclusive_group()
    epic_st_sync.add_argument(
        "--remote",
        action="store_true",
        help="Query live epic progress from the Incubator server.",
    )
    epic_st_sync.add_argument(
        "--local",
        dest="local_only",
        action="store_true",
        help="Compute epic progress locally even when SPECHATCH_INCUBATOR_AUTO_SYNC=true.",
    )
    epic_nx = epic_sub.add_parser("next", help="List unblocked child specs ready next.")
    epic_nx.add_argument("epic_id", help="Epic ID (e.g. E-0001).")
    epic_nx_sync = epic_nx.add_mutually_exclusive_group()
    epic_nx_sync.add_argument(
        "--remote",
        action="store_true",
        help="Query unblocked, unleased child specs from the Incubator server.",
    )
    epic_nx_sync.add_argument(
        "--local",
        dest="local_only",
        action="store_true",
        help="Compute ready child specs locally even when SPECHATCH_INCUBATOR_AUTO_SYNC=true.",
    )

    ctx_parser = subparsers.add_parser(
        "context",
        help="Fetch project orientation context (active specs, leases, epic/upstream deps).",
    )
    ctx_parser.add_argument("--spec", dest="spec_id", default=None, help="Optional focus spec ID.")
    ctx_parser.add_argument("--json", dest="as_json", action="store_true", help="Emit JSON output.")

    subparsers.add_parser(
        "sync",
        help="Reconcile offline DRAFT-* specs with the incubator and allocate sequential IDs.",
    )

    test_parser = subparsers.add_parser(
        "test",
        help="Validate spec frontmatter, artifacts, Clarify markers, and linked tests.",
    )
    test_parser.add_argument(
        "spec_id",
        nargs="?",
        default=None,
        help="Optional spec ID to validate (defaults to all specs).",
    )
    test_parser.add_argument(
        "--run-linked",
        action="store_true",
        help="Also execute linked test commands declared in spec frontmatter.",
    )
    test_parser.add_argument(
        "--junit",
        action="append",
        default=None,
        help="JUnit XML file path or glob to ingest (use with 'spechatch test ingest').",
    )
    test_parser.add_argument("--commit", default=None, help="Git commit SHA for JUnit ingest.")
    test_parser.add_argument("--branch", default=None, help="Git branch name for JUnit ingest.")
    test_parser.add_argument(
        "--runner",
        default=None,
        help="Optional configured test runner name to execute (use with 'spechatch test run').",
    )
    test_sync_group = test_parser.add_mutually_exclusive_group()
    test_sync_group.add_argument(
        "--remote",
        action="store_true",
        help="Push JUnit attribution results to the incubator server.",
    )
    test_sync_group.add_argument(
        "--local",
        dest="local_only",
        action="store_true",
        help="Skip remote test ingest even when SPECHATCH_INCUBATOR_AUTO_SYNC=true.",
    )
    test_parser.add_argument(
        "--timeout",
        dest="test_timeout",
        type=float,
        default=None,
        metavar="SECONDS",
        help="HTTP timeout in seconds for remote test ingest (overrides SPECHATCH_TIMEOUT; default: 30).",
    )

    status_parser = subparsers.add_parser(
        "status",
        help="Show a morning status cockpit, Kanban board (--board), or dependency graph (--graph).",
    )
    status_view_group = status_parser.add_mutually_exclusive_group()
    status_view_group.add_argument(
        "--board",
        action="store_true",
        help="Render a 3-column terminal Kanban board (OPEN | IN PROGRESS | DONE).",
    )
    status_view_group.add_argument(
        "--graph",
        action="store_true",
        help="Render an epic and depends_on dependency tree with ready/blocked badges.",
    )
    status_parser.add_argument(
        "--epic",
        default=None,
        metavar="EPIC_ID",
        help="Filter status view to a single epic and its child specs.",
    )
    status_parser.add_argument(
        "--recent",
        type=int,
        default=5,
        metavar="N",
        help="Number of recently shipped specs to display (default: 5).",
    )
    status_remote_group = status_parser.add_mutually_exclusive_group()
    status_remote_group.add_argument(
        "--remote",
        action="store_true",
        help="Enrich status with live Incubator claims and regression health.",
    )
    status_remote_group.add_argument(
        "--local",
        dest="local_only",
        action="store_true",
        help="Use local Git state only, even when SPECHATCH_INCUBATOR_AUTO_SYNC=true.",
    )
    status_parser.add_argument(
        "--no-color",
        action="store_true",
        help="Disable ANSI colors (also disabled automatically when stdout is not a TTY or NO_COLOR is set).",
    )
    status_parser.add_argument(
        "--json",
        dest="as_json",
        action="store_true",
        help="Output the structured StatusSnapshot as JSON.",
    )

    revalidate_parser = subparsers.add_parser(
        "revalidate",
        help="Refresh upstream_hashes on downstream specs after reviewing upstream changes.",
    )
    revalidate_parser.add_argument(
        "spec_ids",
        nargs="*",
        metavar="SPEC_ID",
        help="Spec ID(s) to revalidate (e.g. 000042).",
    )
    revalidate_parser.add_argument(
        "--all-stale",
        action="store_true",
        help="Revalidate all specs currently flagged as needing revalidation.",
    )
    revalidate_parser.add_argument(
        "--json",
        dest="as_json",
        action="store_true",
        help="Output revalidated spec IDs and refreshed hashes as JSON.",
    )
