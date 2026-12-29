"""Memory, security, setup & sandbox CLI subparsers (lessons through sandbox) (000151)."""

from __future__ import annotations

from typing import Any


def register_ops_parsers(subparsers: Any) -> None:
    lessons_parser = subparsers.add_parser(
        "lessons",
        help="Manage Git-first retrospective lessons learned (LL-*).",
    )
    lessons_sub = lessons_parser.add_subparsers(dest="subcommand")

    les_list = lessons_sub.add_parser(
        "list",
        help="List lessons learned (defaults to active only).",
    )
    les_list.add_argument(
        "--status",
        choices=("active", "promoted", "retired", "all"),
        default="active",
        help="Filter by lesson status (default: active).",
    )
    les_list.add_argument(
        "--severity",
        choices=("low", "medium", "high", "critical"),
        default=None,
        help="Filter by lesson severity.",
    )
    les_list.add_argument(
        "--tag",
        default=None,
        help="Filter by tag.",
    )
    les_list.add_argument(
        "--path",
        default=None,
        metavar="PATH",
        help="Show lessons whose scope matches PATH.",
    )
    les_list.add_argument(
        "--json",
        dest="as_json",
        action="store_true",
        help="Output matching lessons as JSON.",
    )

    les_show = lessons_sub.add_parser(
        "show",
        help="Display full details and body for a lesson learned.",
    )
    les_show.add_argument("lesson_id", metavar="LL_ID", help="Lesson ID (e.g. LL-0001).")
    les_show.add_argument(
        "--json",
        dest="as_json",
        action="store_true",
        help="Output lesson details as JSON.",
    )

    les_add = lessons_sub.add_parser(
        "add",
        help="Record a new retrospective lesson learned (LL-*).",
    )
    les_add.add_argument("--title", required=True, help="Concise lesson title.")
    les_add.add_argument(
        "--severity",
        choices=("low", "medium", "high", "critical"),
        default="medium",
        help="Lesson severity (default: medium).",
    )
    les_add.add_argument(
        "--source-spec",
        default=None,
        metavar="SPEC_ID",
        help="Originating spec, bugfix, or hotfix ID (e.g. HF-0027).",
    )
    les_add.add_argument(
        "--scope",
        action="append",
        default=None,
        metavar="GLOB",
        help="Repo-relative path or glob where this lesson applies (repeatable).",
    )
    les_add.add_argument(
        "--tag",
        action="append",
        default=None,
        metavar="TAG",
        help="Categorization tag (repeatable).",
    )
    les_add.add_argument(
        "--error-signature",
        default=None,
        help="Optional substring or 're:<pattern>' error signature for JUnit matching.",
    )
    les_add.add_argument("--what-happened", default="", help="Summary of the incident/gotcha.")
    les_add.add_argument("--root-cause", default="", help="Technical root cause.")
    les_add.add_argument("--prevention", default="", help="Concrete guardrail or pattern.")
    les_add.add_argument("--verification", default="", help="Test or check verifying the fix.")
    les_add.add_argument("--author", default=None, help="Author handle.")
    les_add.add_argument(
        "--json",
        dest="as_json",
        action="store_true",
        help="Output created lesson as JSON.",
    )

    les_retire = lessons_sub.add_parser(
        "retire",
        help="Retire an obsolete lesson learned.",
    )
    les_retire.add_argument("lesson_id", metavar="LL_ID", help="Lesson ID (e.g. LL-0001).")
    les_retire.add_argument("--reason", default=None, help="Optional retirement reason.")
    les_retire.add_argument(
        "--json",
        dest="as_json",
        action="store_true",
        help="Output retired lesson as JSON.",
    )

    les_promote = lessons_sub.add_parser(
        "promote",
        help="Promote a recurring lesson to an .agents/rules/ rule or DEC-* decision.",
    )
    les_promote.add_argument("lesson_id", metavar="LL_ID", help="Lesson ID (e.g. LL-0001).")
    les_promote.add_argument(
        "--to",
        choices=("rule", "decision"),
        required=True,
        help="Promotion target: 'rule' (.agents/rules/) or 'decision' (DEC-*).",
    )
    les_promote.add_argument(
        "--yes",
        action="store_true",
        help="Confirm writing the promoted rule or decision non-interactively.",
    )
    les_promote.add_argument(
        "--json",
        dest="as_json",
        action="store_true",
        help="Output promoted lesson metadata as JSON.",
    )

    for _les_sub in (les_add, les_retire, les_promote):
        _les_sync_grp = _les_sub.add_mutually_exclusive_group()
        _les_sync_grp.add_argument(
            "--remote",
            action="store_true",
            default=False,
            help="Sync lesson to the Incubator server.",
        )
        _les_sync_grp.add_argument(
            "--local",
            action="store_true",
            default=False,
            help="Keep lesson local only (skip Incubator auto-sync).",
        )

    decisions_parser = subparsers.add_parser(
        "decisions",
        help="Manage first-class architectural decision memory across specs.",
    )
    decisions_sub = decisions_parser.add_subparsers(dest="subcommand")

    dec_list = decisions_sub.add_parser(
        "list",
        help="List architectural decisions across specs (defaults to active only).",
    )
    dec_list.add_argument(
        "--status",
        choices=("active", "superseded", "deprecated", "all"),
        default="active",
        help="Filter by decision status (default: active).",
    )
    dec_list.add_argument(
        "--file",
        default=None,
        metavar="PATH",
        help="Show decisions whose scope matches PATH (including project-wide decisions).",
    )
    dec_list.add_argument(
        "--spec",
        default=None,
        metavar="SPEC_ID",
        help="Filter decisions belonging to a specific spec ID.",
    )
    dec_list.add_argument(
        "--json",
        dest="as_json",
        action="store_true",
        help="Output matching decisions as JSON.",
    )

    dec_show = decisions_sub.add_parser(
        "show",
        help="Display full details, rationale, and live matched repo files for a decision.",
    )
    dec_show.add_argument("decision_id", metavar="DEC_ID", help="Decision ID (e.g. DEC-0001).")
    dec_show.add_argument(
        "--json",
        dest="as_json",
        action="store_true",
        help="Output decision details and matched files as JSON.",
    )

    dec_add = decisions_sub.add_parser(
        "add",
        help="Record a new active architectural decision (standalone file by default, or --inline).",
    )
    dec_add.add_argument(
        "spec_id",
        nargs="?",
        default=None,
        metavar="SPEC_ID",
        help="Optional target spec ID (links to standalone decision, or writes inline with --inline).",
    )
    dec_add.add_argument(
        "-i",
        "--interactive",
        action="store_true",
        help="Launch interactive decision wizard with ?keyword scope file picker and live match preview.",
    )
    dec_add.add_argument("--choice", default=None, help="The architectural choice made.")
    dec_add.add_argument(
        "--reason", default=None, help="Why this choice was made over alternatives."
    )
    dec_add.add_argument(
        "--rejected",
        action="append",
        default=None,
        metavar="ALT",
        help="Rejected alternative (repeatable).",
    )
    dec_add.add_argument(
        "--scope",
        action="append",
        default=None,
        metavar="GLOB",
        help="Repo-relative path or glob governed by this decision (repeatable).",
    )
    dec_add.add_argument(
        "--specs",
        action="append",
        default=None,
        metavar="SPEC_IDS",
        help="Affected spec ID(s), comma-separated or repeatable (e.g. --specs 000070,000072).",
    )
    dec_add.add_argument(
        "--id",
        dest="decision_id",
        default=None,
        metavar="DEC_ID",
        help="Explicit decision ID matching counters.decision (auto-allocates DEC-0001 when omitted).",
    )
    dec_add.add_argument(
        "--inline",
        action="store_true",
        help="Write into the positional SPEC_ID's YAML frontmatter instead of a standalone file.",
    )
    dec_add.add_argument(
        "--version",
        default=None,
        metavar="VERSION",
        help="Override recorded project version (auto-detected when omitted).",
    )
    dec_add.add_argument(
        "--author",
        default=None,
        metavar="HANDLE",
        help="Override decision author handle.",
    )
    dec_add.add_argument(
        "--json",
        dest="as_json",
        action="store_true",
        help="Output created decision as JSON.",
    )
    dec_add.add_argument(
        "--remote",
        action="store_true",
        help="Allocate decision ID atomically and sync to the Incubator server.",
    )
    dec_add.add_argument(
        "--local",
        dest="local_only",
        action="store_true",
        help="Force strictly local mode even when SPECHATCH_INCUBATOR_AUTO_SYNC=true.",
    )

    dec_sup = decisions_sub.add_parser(
        "supersede",
        help="Mark an existing decision as superseded by a newer decision ID.",
    )
    dec_sup.add_argument("decision_id", metavar="DEC_ID", help="Decision ID to supersede.")
    dec_sup.add_argument(
        "--by",
        required=True,
        metavar="NEW_DEC_ID",
        help="Replacement decision ID.",
    )
    dec_sup.add_argument(
        "--json",
        dest="as_json",
        action="store_true",
        help="Output updated decision as JSON.",
    )
    dec_sup.add_argument(
        "--remote",
        action="store_true",
        help="Sync updated decision status to the Incubator server.",
    )
    dec_sup.add_argument(
        "--local",
        dest="local_only",
        action="store_true",
        help="Force strictly local mode even when SPECHATCH_INCUBATOR_AUTO_SYNC=true.",
    )

    dec_dep = decisions_sub.add_parser(
        "deprecate",
        help="Mark an existing decision as deprecated without a replacement decision.",
    )
    dec_dep.add_argument("decision_id", metavar="DEC_ID", help="Decision ID to deprecate.")
    dec_dep.add_argument(
        "--reason",
        default=None,
        help="Optional reason explaining why the decision is being deprecated.",
    )
    dec_dep.add_argument(
        "--json",
        dest="as_json",
        action="store_true",
        help="Output updated decision as JSON.",
    )
    dec_dep.add_argument(
        "--remote",
        action="store_true",
        help="Sync updated decision status to the Incubator server.",
    )
    dec_dep.add_argument(
        "--local",
        dest="local_only",
        action="store_true",
        help="Force strictly local mode even when SPECHATCH_INCUBATOR_AUTO_SYNC=true.",
    )

    roadmap_parser = subparsers.add_parser(
        "roadmap",
        help="Render or diff the deterministic roadmap file from specs on disk.",
    )
    roadmap_sub = roadmap_parser.add_subparsers(dest="subcommand")
    rm_sync = roadmap_sub.add_parser("sync", help="Write deterministic roadmap file.")
    rm_sync.add_argument(
        "--dry-run",
        action="store_true",
        help="Preview roadmap diff without writing to disk.",
    )
    rm_sync_group = rm_sync.add_mutually_exclusive_group()
    rm_sync_group.add_argument(
        "--remote",
        action="store_true",
        help="Also upsert all local specs to the incubator database ledger.",
    )
    rm_sync_group.add_argument(
        "--local",
        dest="local_only",
        action="store_true",
        help="Update local ROADMAP.md only, even when SPECHATCH_INCUBATOR_AUTO_SYNC=true.",
    )
    rm_sync.add_argument(
        "--prune",
        action="store_true",
        help="Prune orphaned Incubator spec rows and reconcile SpecCounters to match Git (requires --remote or auto-sync).",
    )
    rm_sync_cl = rm_sync.add_mutually_exclusive_group()
    rm_sync_cl.add_argument(
        "--changelog",
        dest="changelog",
        action="store_true",
        default=None,
        help="Also regenerate paths.changelog_file from completed specs (overrides changelog.auto_sync).",
    )
    rm_sync_cl.add_argument(
        "--no-changelog",
        dest="changelog",
        action="store_false",
        help="Skip automatic CHANGELOG.md regeneration even when changelog.auto_sync is true.",
    )
    roadmap_sub.add_parser("diff", help="Check for drift between disk specs and roadmap file.")
    rm_sum = roadmap_sub.add_parser(
        "summarize",
        help="Generate an audience-aware summary report of implemented and active specs.",
    )
    rm_sum.add_argument(
        "--audience",
        choices=("engineering", "stakeholders"),
        default="engineering",
        help="Target audience: 'engineering' (default) or 'stakeholders'.",
    )
    rm_sum.add_argument(
        "--format",
        dest="output_format",
        choices=("markdown", "html", "json", "text", "csv"),
        default="markdown",
        help="Output format: markdown (default), html, json, text, or csv.",
    )
    rm_sum.add_argument(
        "--from",
        dest="date_from",
        default=None,
        metavar="YYYY-MM-DD",
        help="Inclusive start date (YYYY-MM-DD) matched against spec updated/created date.",
    )
    rm_sum.add_argument(
        "--since",
        default=None,
        metavar="DURATION",
        help="Relative start window (e.g. 7d, 2w, 1m); mutually exclusive with --from.",
    )
    rm_sum.add_argument(
        "--to",
        dest="date_to",
        default=None,
        metavar="YYYY-MM-DD",
        help="Inclusive end date (YYYY-MM-DD) matched against spec updated/created date.",
    )
    rm_sum.add_argument(
        "--status",
        dest="statuses",
        action="append",
        default=None,
        metavar="STATUS",
        help="Filter by status (repeatable or comma-separated, e.g. --status done).",
    )
    rm_sum.add_argument(
        "--epic",
        default=None,
        metavar="EPIC_ID",
        help="Filter report to a specific epic and its child specs (e.g. E-0003).",
    )
    rm_sum.add_argument(
        "--sort",
        dest="sort_order",
        choices=("newest", "oldest"),
        default=None,
        help="Sort specs and webhook highlights by date/ID: 'newest' or 'oldest' (webhooks default to 'newest').",
    )
    rm_sum.add_argument(
        "--mode",
        dest="layout_mode",
        choices=("chronological", "grouped"),
        default="chronological",
        help="Webhook highlight layout: 'chronological' (default, single date-ordered list) or 'grouped' (Shipped Epics + Recent Highlights).",
    )
    rm_sum.add_argument(
        "-o",
        "--output",
        default=None,
        metavar="PATH",
        help="Write rendered summary report to PATH instead of stdout.",
    )
    rm_sum.add_argument(
        "--notify",
        action="store_true",
        help="Dispatch a roadmap.summarized event to matching Incubator webhooks.",
    )
    rm_sum.add_argument(
        "--webhook",
        dest="webhook_id",
        default=None,
        metavar="WEBHOOK_ID",
        help="Target a single registered Incubator webhook ID (requires --notify; bypasses '*' fan-out).",
    )
    rm_sum.add_argument(
        "--webhook-url",
        dest="webhook_url",
        default=None,
        metavar="URL",
        help="Standalone Git-only delivery: POST the summary directly to a webhook URL (no Incubator required).",
    )
    rm_sum.add_argument(
        "--webhook-format",
        dest="webhook_format",
        choices=("json", "slack", "discord", "teams"),
        default="json",
        help="Payload format for standalone --webhook-url delivery (default: json).",
    )
    rm_sum.add_argument(
        "--webhook-secret",
        dest="webhook_secret",
        default=None,
        metavar="SECRET",
        help="Optional HMAC-SHA256 signing secret (X-SpecHatch-Signature-256) for --webhook-url.",
    )

    secret_parser = subparsers.add_parser(
        "secret",
        help="Manage local (.spechatch/.env) and global (~/.config/spechatch/.env) secrets.",
    )
    secret_sub = secret_parser.add_subparsers(dest="subcommand")

    for sub_name, sub_help in (
        ("put", "Create or update a secret key (prompts securely if value omitted)."),
        ("edit", "Update an existing secret key (fails if missing)."),
    ):
        p = secret_sub.add_parser(sub_name, help=sub_help)
        p.add_argument("key", help="Secret key name (e.g. API_KEY or SPECHATCH_API_KEY).")
        p.add_argument("value", nargs="?", default=None, help="Secret value (omit to prompt).")
        p_scope = p.add_mutually_exclusive_group()
        p_scope.add_argument(
            "--local",
            action="store_true",
            help="Store in repo-local .spechatch/.env instead of ~/.config/spechatch/.env.",
        )
        p_scope.add_argument(
            "--global",
            dest="global_only",
            action="store_true",
            help="Store in user-global ~/.config/spechatch/.env (default).",
        )
        p.add_argument(
            "--shared",
            action="store_true",
            help="Store as unprefixed shared SPECHATCH_<KEY> instead of using secret_prefix.",
        )

    sec_del = secret_sub.add_parser("delete", help="Remove a secret key from the store.")
    sec_del.add_argument("key", help="Secret key name to delete.")
    sec_del_scope = sec_del.add_mutually_exclusive_group()
    sec_del_scope.add_argument(
        "--local",
        action="store_true",
        help="Delete from repo-local .spechatch/.env instead of ~/.config/spechatch/.env.",
    )
    sec_del_scope.add_argument(
        "--global",
        dest="global_only",
        action="store_true",
        help="Delete from user-global ~/.config/spechatch/.env (default).",
    )
    sec_del.add_argument(
        "--shared",
        action="store_true",
        help="Delete unprefixed shared SPECHATCH_<KEY> instead of using secret_prefix.",
    )

    sec_get = secret_sub.add_parser("get", help="Display a stored secret (masked by default).")
    sec_get.add_argument("key", help="Secret key name.")
    sec_get_scope = sec_get.add_mutually_exclusive_group()
    sec_get_scope.add_argument("--local", action="store_true", help="Read repo-local store only.")
    sec_get_scope.add_argument(
        "--global",
        dest="global_only",
        action="store_true",
        help="Read user-global store only.",
    )
    sec_get.add_argument(
        "--shared",
        action="store_true",
        help="Read unprefixed shared SPECHATCH_<KEY> instead of using secret_prefix.",
    )
    sec_get.add_argument("--reveal", action="store_true", help="Print plaintext value.")

    sec_list = secret_sub.add_parser("list", help="List stored secrets (masked by default).")
    sec_list_scope = sec_list.add_mutually_exclusive_group()
    sec_list_scope.add_argument("--local", action="store_true", help="List repo-local store only.")
    sec_list_scope.add_argument(
        "--global",
        dest="global_only",
        action="store_true",
        help="List user-global store only.",
    )
    sec_list.add_argument("--reveal", action="store_true", help="Print plaintext values.")

    security_parser = subparsers.add_parser(
        "security",
        help="Run deterministic SDD and AI-agent security audits on the workspace.",
    )
    security_sub = security_parser.add_subparsers(dest="security_command")
    sec_audit = security_sub.add_parser(
        "audit",
        help="Scan specs, AI rules, workspace config, and CI workflows for security risks.",
    )
    sec_audit.add_argument(
        "--category",
        choices=["all", "secrets", "ai-rules", "workspace", "ci"],
        default="all",
        help="Audit category to run (default: all).",
    )
    sec_audit.add_argument(
        "--fail-on",
        dest="fail_on",
        choices=["critical", "high", "medium", "low"],
        default="high",
        help="Minimum severity that causes a non-zero exit code (default: high).",
    )
    sec_audit_fmt = sec_audit.add_mutually_exclusive_group()
    sec_audit_fmt.add_argument(
        "--json",
        dest="as_json",
        action="store_true",
        help="Emit machine-readable JSON security audit report.",
    )
    sec_audit_fmt.add_argument(
        "--sarif",
        dest="as_sarif",
        action="store_true",
        help="Emit SARIF 2.1.0 report for GitHub Code Scanning.",
    )
    sec_audit.add_argument(
        "-o",
        "--output",
        dest="output",
        default=None,
        metavar="PATH",
        help="Write JSON or SARIF output to PATH instead of stdout.",
    )

    sec_scan = security_sub.add_parser(
        "scan",
        help="Run configured external security scanners from spechatch.project.yml.",
    )
    sec_scan.add_argument(
        "--scanner",
        dest="scanners",
        action="append",
        default=[],
        metavar="NAME",
        help="Run only the named configured scanner(s) (repeatable).",
    )
    sec_scan.add_argument(
        "--include-audit",
        dest="include_audit",
        action="store_true",
        help="Merge built-in Layer 1 `security audit` findings into the scan report.",
    )
    sec_scan.add_argument(
        "--fail-on",
        dest="fail_on",
        choices=["critical", "high", "medium", "low"],
        default=None,
        help="Override `security.fail_on` severity threshold (default: config value or high).",
    )
    sec_scan.add_argument(
        "--allow-missing",
        dest="allow_missing",
        action="store_true",
        help="Do not fail the run when a configured scanner binary is not installed.",
    )
    sec_scan_fmt = sec_scan.add_mutually_exclusive_group()
    sec_scan_fmt.add_argument(
        "--json",
        dest="as_json",
        action="store_true",
        help="Emit machine-readable JSON security scan report.",
    )
    sec_scan_fmt.add_argument(
        "--sarif",
        dest="as_sarif",
        action="store_true",
        help="Emit SARIF 2.1.0 report for GitHub Code Scanning.",
    )
    sec_scan.add_argument(
        "-o",
        "--output",
        dest="output",
        default=None,
        metavar="PATH",
        help="Write JSON or SARIF output to PATH instead of stdout.",
    )

    hatch_parser = subparsers.add_parser(
        "hatch",
        help="Discover brownfield code surfaces and scaffold starter draft specs.",
    )
    hatch_parser.add_argument(
        "paths",
        nargs="*",
        help="Optional file or directory paths within the repository to inspect.",
    )
    hatch_parser.add_argument(
        "--write",
        dest="write",
        action="store_true",
        help="Scaffold draft specs on disk for discovered candidates.",
    )
    hatch_parser.add_argument(
        "--all",
        dest="hatch_all",
        action="store_true",
        help="Scaffold draft specs for all discovered candidates (respects --limit and --dry-run).",
    )
    hatch_parser.add_argument(
        "-i",
        "--interactive",
        dest="interactive",
        action="store_true",
        help="Interactively choose which discovered candidates to hatch into draft specs.",
    )
    hatch_parser.add_argument(
        "--dry-run",
        dest="dry_run",
        action="store_true",
        help="Preview discovered candidates or planned spec creations without writing files.",
    )
    hatch_parser.add_argument(
        "--force",
        dest="force",
        action="store_true",
        help="Re-hatch candidates even if an existing spec already records them in hatched_from.",
    )
    hatch_parser.add_argument(
        "--epic",
        dest="epic_id",
        default=None,
        help="Optional parent epic ID (e.g. E-0001) to attach hatched specs under.",
    )
    hatch_parser.add_argument(
        "--lang",
        dest="lang",
        default=None,
        help="Optional BCP 47 locale override for hatched specs.",
    )
    hatch_parser.add_argument(
        "--json",
        dest="as_json",
        action="store_true",
        help="Emit machine-readable JSON discovery or hatch summary report.",
    )
    hatch_parser.add_argument(
        "--limit",
        type=int,
        default=None,
        help="Maximum number of ranked candidates to return or hatch.",
    )
    hatch_parser.add_argument(
        "--lang-filter",
        dest="lang_filter",
        default=None,
        help="Filter discovery to a single language (python, typescript, go, rust, php).",
    )

    search_parser = subparsers.add_parser(
        "search",
        help="Search local specs and DEC-* architectural decisions deterministically.",
    )
    search_parser.add_argument(
        "query",
        nargs="+",
        help="Keywords, phrases, or IDs to search across local specs and decisions.",
    )
    search_parser.add_argument(
        "--kind",
        action="append",
        default=None,
        help="Filter by kind (repeatable or comma-separated, e.g. spec,decision,bugfix).",
    )
    search_parser.add_argument(
        "--status",
        action="append",
        default=None,
        help="Filter by status (repeatable or comma-separated, e.g. draft,done,active).",
    )
    search_parser.add_argument(
        "--epic",
        default=None,
        help="Filter results to a specific parent epic ID (e.g. E-0004).",
    )
    search_parser.add_argument(
        "--section",
        default=None,
        help="Filter matches to headings containing this text (e.g. 'Acceptance Criteria').",
    )
    search_parser.add_argument(
        "--limit",
        type=int,
        default=10,
        help="Maximum number of ranked matches to return (1-50, default: 10).",
    )
    search_parser.add_argument(
        "--json",
        action="store_true",
        help="Emit machine-readable JSON output.",
    )

    ask_parser = subparsers.add_parser(
        "ask",
        help="Search spechatch.dev/guides deterministically and return grounded answers with links.",
    )
    ask_parser.add_argument(
        "question",
        nargs="+",
        help="Question or keywords to search across spechatch.dev/guides.",
    )
    ask_parser.add_argument(
        "--locale",
        default=None,
        help="Target locale for the answer (default: en-US; supports en-US, it-IT, es-ES, fr-FR).",
    )
    ask_parser.add_argument(
        "--limit",
        type=int,
        default=5,
        help="Maximum number of ranked sections to return (1-20, default: 5).",
    )
    ask_parser.add_argument(
        "--json",
        action="store_true",
        help="Emit machine-readable JSON output.",
    )
    ask_parser.add_argument(
        "--offline",
        action="store_true",
        help="Skip network requests and search local cache or built-in manpage reference.",
    )
    ask_parser.add_argument(
        "--no-cache",
        dest="no_cache",
        action="store_true",
        help="Bypass the local guides index cache and fetch fresh from spechatch.dev.",
    )

    understand_parser = subparsers.add_parser(
        "understand",
        help="Explain what was implemented for a spec, epic, bugfix, or hotfix.",
    )
    understand_parser.add_argument(
        "spec_id",
        help="Spec, epic, bugfix, or hotfix ID to explain (e.g. 000090, E-0006, BUG-0015).",
    )
    understand_parser.add_argument(
        "--audience",
        choices=["technical", "non-technical"],
        default="technical",
        help="Target audience for the explanation (default: technical).",
    )
    understand_parser.add_argument(
        "--format",
        choices=["text", "markdown", "json"],
        default="text",
        help="Output format (default: text).",
    )
    understand_parser.add_argument(
        "--no-git",
        dest="no_git",
        action="store_true",
        help="Skip Git commit history inspection.",
    )
    understand_parser.add_argument(
        "--review-package",
        dest="review_package",
        action="store_true",
        help="Generate a deterministic Human Review Package for an in_review checkpoint.",
    )
    understand_parser.add_argument(
        "--json",
        dest="as_json",
        action="store_true",
        help="Output JSON (shortcut for --format json when using --review-package).",
    )
    understand_parser.add_argument(
        "-o",
        "--output",
        default=None,
        metavar="FILE",
        help="Write the Human Review Package to FILE instead of stdout.",
    )

    setup_parser = subparsers.add_parser(
        "setup",
        help="Guided 0-to-hero setup wizard for onboarding a repository to SpecHatch.",
    )
    setup_parser.add_argument(
        "-y",
        "--yes",
        "--defaults",
        dest="yes",
        action="store_true",
        help="Run non-interactively using detected repository defaults.",
    )
    setup_parser.add_argument(
        "--dry-run",
        dest="dry_run",
        action="store_true",
        help="Preview planned setup actions without creating or modifying any files.",
    )
    setup_sub = setup_parser.add_subparsers(dest="setup_command")
    setup_wizard = setup_sub.add_parser(
        "wizard",
        help="Run the interactive 7-step setup wizard (default when running 'spechatch setup').",
    )
    setup_wizard.add_argument(
        "-y",
        "--yes",
        "--defaults",
        dest="yes",
        action="store_true",
        help="Run non-interactively using detected repository defaults.",
    )
    setup_wizard.add_argument(
        "--dry-run",
        dest="dry_run",
        action="store_true",
        help="Preview planned setup actions without creating or modifying any files.",
    )
    setup_summarize = setup_sub.add_parser(
        "summarize",
        help="Print a read-only, secret-free onboarding summary of the repository's SpecHatch setup.",
    )
    setup_summarize.add_argument(
        "--format",
        choices=("text", "markdown", "json"),
        default="text",
        help="Output format (default: text).",
    )
    setup_summarize.add_argument(
        "-o",
        "--output",
        dest="output",
        default=None,
        metavar="PATH",
        help="Write the rendered summary to PATH instead of stdout.",
    )
    setup_summarize.add_argument(
        "--profile",
        choices=("full", "core"),
        default="full",
        help="MCP tool profile to show in the embedded config snippet (default: full).",
    )
    setup_self_update = setup_sub.add_parser(
        "self-update",
        help="Check PyPI for a newer spechatch release and safely upgrade the installed CLI.",
    )
    setup_self_update.add_argument(
        "--dry-run",
        dest="dry_run",
        action="store_true",
        help="Show detected install method and upgrade command without executing it.",
    )
    setup_self_update.add_argument(
        "-y",
        "--yes",
        dest="yes",
        action="store_true",
        help="Execute the upgrade command without prompting for confirmation.",
    )
    setup_self_update.add_argument(
        "--check",
        dest="check",
        action="store_true",
        help="Check if a newer release is available (exit 0 if up to date, 2 if update available).",
    )
    setup_self_update.add_argument(
        "--json",
        dest="as_json",
        action="store_true",
        help="Emit machine-readable JSON output.",
    )

    sandbox_parser = subparsers.add_parser(
        "sandbox",
        help="Compile canonical `sandbox:` policies into IDE-native sandbox/ignore configs.",
    )
    sandbox_sub = sandbox_parser.add_subparsers(dest="sandbox_subcommand")

    for sub_name, sub_help in (
        ("compile", "Compile `sandbox:` policy from spechatch.project.yml to IDE configs."),
        ("sync", "Alias for `sandbox compile`."),
    ):
        sb_cmd = sandbox_sub.add_parser(sub_name, help=sub_help)
        sb_cmd.add_argument(
            "--target",
            action="append",
            default=None,
            help="Target IDE(s) to compile (repeatable: claude-code, cursor, codex, jetbrains, vscode).",
        )
        sb_cmd.add_argument(
            "--dry-run",
            action="store_true",
            help="Preview unified diffs without writing any files.",
        )
        sb_cmd.add_argument(
            "--check",
            action="store_true",
            help="Exit 1 if any compiled sandbox file has drifted (no writes).",
        )
        sb_cmd.add_argument(
            "--global",
            dest="include_global",
            action="store_true",
            help="Also merge opt-in user-global files (e.g. ~/.junie/allowlist.json for jetbrains).",
        )
        sb_cmd.add_argument(
            "--json",
            dest="as_json",
            action="store_true",
            help="Emit machine-readable JSON output.",
        )

    sb_targets = sandbox_sub.add_parser(
        "targets",
        help="List supported IDE sandbox targets and capability support.",
    )
    sb_targets.add_argument(
        "--json",
        dest="as_json",
        action="store_true",
        help="Emit machine-readable JSON output.",
    )
