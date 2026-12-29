"""Command-line interface for spechatch."""

from __future__ import annotations

import argparse
import getpass
import glob
import json
import os
import sys
from collections.abc import Sequence
from importlib.metadata import PackageNotFoundError, version
from pathlib import Path
from typing import Any, Literal

from spechatch.agent_compiler import (
    IMPORT_SOURCES,
    check_agent_compiler_drift,
    collect_pack_files_for_push,
    compile_and_sync_agents,
    import_agent_sources,
    install_org_pack_locally,
)
from spechatch.agents import (
    AVAILABLE_RULE_PACKS,
    AVAILABLE_SKILLS,
    AgentAssetStatus,
    AgentSyncError,
    SyncReport,
    add_agent_packs,
    list_catalog,
    list_rules,
    list_skills,
    remove_agent_packs,
    sync_rules,
    sync_skills,
)
from spechatch.attest import AttestError, build_truth_bundle, verify_truth_bundle
from spechatch.blueprint import BlueprintError, create_blueprint
from spechatch.changelog import (
    ChangelogError,
    build_changelog,
    render_changelog_markdown,
    sync_changelog,
    write_changelog,
)
from spechatch.client import (
    IncubatorClient,
    IncubatorClientError,
    make_idempotency_key,
    override_client_timeout,
)
from spechatch.completion import (
    SUPPORTED_SHELLS,
    CompletionError,
    completion_install_tip,
    install_completion,
    render_completion_script,
)
from spechatch.config import (
    ConfigError,
    ProjectConfig,
    default_project_config,
    load_project_config,
    render_project_config_yaml,
)
from spechatch.config_ops import (
    ConfigMutationResult,
    add_config_list_values,
    get_config_value,
    remove_config_list_values,
    set_config_value,
    unset_config_value,
    validate_config_file,
)
from spechatch.constitution import ConstitutionError, render_constitution_markdown
from spechatch.decisions import (
    DecisionError,
    add_decision_to_spec,
    add_standalone_decision,
    collect_decisions,
    deprecate_decision,
    find_matching_repo_files,
    get_decision_by_id,
    supersede_decision_in_specs,
)
from spechatch.decisions_wizard import run_decision_wizard
from spechatch.doctor import run_doctor
from spechatch.epic_local import (
    LocalEpicError,
    compute_local_epic_next,
    compute_local_epic_progress,
)
from spechatch.hooks import (
    HookError,
    HookPayload,
    install_git_hooks,
    run_hooks,
    uninstall_git_hooks,
)
from spechatch.i18n import SUPPORTED_LOCALES, LocaleError, resolve_locale
from spechatch.incubator_init import IncubatorInitError, init_incubator_docker
from spechatch.junit import (
    JUnitParseError,
    LessonMatch,
    attribute_cases_to_specs,
    detect_git_commit_and_branch,
    match_failed_cases_to_lessons,
    parse_junit_files,
    run_configured_runners,
)
from spechatch.justfile_gen import JustfileGenError, create_justfile
from spechatch.lessons import (
    LessonEntry,
    LessonError,
    collect_lessons,
    create_lesson,
    get_lesson,
    promote_lesson,
    retire_lesson,
)
from spechatch.links import (
    VALID_LINK_KINDS,
    VALID_LINK_PROVIDERS,
    VALID_LINK_RELATIONS,
    LinkError,
    add_link_to_spec_file,
    parse_external_link,
    query_local_links,
    remove_link_from_spec_file,
)
from spechatch.makefile_gen import MakefileGenError, create_makefile
from spechatch.manpage import (
    COMMAND_DOCS,
    ManPageError,
    install_manpages,
    render_command_manpage,
    render_markdown_reference,
    render_root_manpage,
    view_manpage,
)
from spechatch.mcp_server import MCPServerError, run_mcp_server
from spechatch.resolve import resolve_conflicts
from spechatch.roadmap import diff_roadmap, sync_roadmap
from spechatch.runner import validate_specs
from spechatch.sandbox import (
    SandboxError,
    compile_sandbox_policies,
    list_sandbox_targets,
)
from spechatch.scanner import build_config_from_scan, recommended_rule_packs, scan_repository
from spechatch.secrets import (
    SecretError,
    SecretScope,
    delete_secret,
    edit_secret,
    ensure_local_env_gitignored,
    get_secret,
    global_secrets_path,
    list_secrets,
    local_secrets_path,
    mask_secret,
    normalize_secret_key,
    put_secret,
)
from spechatch.settings import SpechatchSettings, get_settings, load_settings
from spechatch.specs import (
    PROMOTE_TARGET_KINDS,
    SpecError,
    SpecRecord,
    _resolve_effective_counter,
    append_revision_delta,
    compute_constitution_hash,
    compute_upstream_invalidation,
    create_spec,
    discover_specs,
    next_local_counter_value,
    promote_spec,
    revalidate_spec,
    rewrite_spec_id_on_disk,
    slugify,
    transition_spec_status,
)
from spechatch.spinner import cli_spinner
from spechatch.status_view import (
    build_status_snapshot,
    render_status_board,
    render_status_cockpit,
    render_status_graph,
    should_use_color,
    should_use_unicode,
)
from spechatch.verify import VerifyError, verify_repository
from spechatch.versioning import VersionError, bump_project_version, detect_project_version


def _get_version() -> str:
    try:
        return version("spechatch")
    except PackageNotFoundError:
        return "0.1.0"


def _resolve_config_path(cli_config: str | None, cwd: Path) -> Path:
    raw = Path(cli_config) if cli_config else get_settings().config
    return raw if raw.is_absolute() else cwd / raw


def _resolve_active_locale(
    args: argparse.Namespace,
    cwd: Path,
    *,
    project_locale: str | None = None,
    global_env: Path | None = None,
) -> str:
    cli_lang = getattr(args, "init_lang", None) or getattr(args, "lang", None)
    env_locale = load_settings(cwd=cwd, global_env=global_env).locale
    return resolve_locale(
        cli_lang=cli_lang,
        env_locale=env_locale,
        project_locale=project_locale,
    )


def _resolve_cli_remote(
    args: argparse.Namespace,
    settings: SpechatchSettings,
) -> tuple[bool, bool]:
    """Resolve `(use_remote, is_auto)` from `--remote`, `--local`, and `SPECHATCH_INCUBATOR_AUTO_SYNC`."""
    if getattr(args, "local_only", False):
        return False, False
    if getattr(args, "remote", False):
        return True, False
    if settings.incubator_auto_sync:
        return True, True
    return False, False


def _print_sync_report(report: SyncReport, cwd: Path, *, dry_run: bool) -> None:
    prefix = "[dry-run] " if dry_run else ""
    if not report.items:
        print(f"{prefix}No files targeted.")
        return
    for item in report.items:
        try:
            rel = item.path.relative_to(cwd)
        except ValueError:
            rel = item.path
        print(f"{prefix}{item.action:18s} {rel}")
        if item.diff:
            print(item.diff, end="" if item.diff.endswith("\n") else "\n")


def _print_asset_statuses(statuses: list[AgentAssetStatus], cwd: Path) -> None:
    if not statuses:
        print("No configured items.")
        return
    for item in statuses:
        try:
            rel = item.path.relative_to(cwd)
        except ValueError:
            rel = item.path
        print(f"[{item.kind:5s}] {item.status:10s} {item.name} ({rel})")


def _cmd_init(args: argparse.Namespace, cwd: Path, *, global_env: Path | None = None) -> int:
    config_path = _resolve_config_path(args.config, cwd)
    if config_path.exists() and not args.force:
        print(
            f"Error: {config_path} already exists. Pass --force to overwrite.",
            file=sys.stderr,
        )
        return 1

    try:
        active_locale = _resolve_active_locale(args, cwd, global_env=global_env)
    except LocaleError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1

    suggested_packs: list[str] = []
    if args.scan:
        scan = scan_repository(cwd)
        auto_packs = bool(getattr(args, "auto_packs", False))
        config = build_config_from_scan(
            scan,
            project_override=args.project,
            auto_packs=auto_packs,
        )
        config.locale = active_locale
        if not auto_packs:
            suggested_packs = recommended_rule_packs(scan)
    else:
        project_name = args.project.strip() if args.project else (cwd.resolve().name or "project")
        config = default_project_config(project=project_name, locale=active_locale)

    raw_packs = getattr(args, "packs", None)
    if raw_packs:
        requested = [p.strip() for p in raw_packs.split(",") if p.strip()]
        for item in requested:
            if item in AVAILABLE_SKILLS:
                if item not in config.agents.skills:
                    config.agents.skills.append(item)
            elif item in AVAILABLE_RULE_PACKS:
                if item not in config.agents.rule_packs:
                    config.agents.rule_packs.append(item)
            else:
                print(
                    f"Error: Unknown skill or rule pack '{item}'. "
                    "Run 'spechatch agents catalog' to see available packs.",
                    file=sys.stderr,
                )
                return 1
        suggested_packs = [p for p in suggested_packs if p not in config.agents.rule_packs]

    config_path.parent.mkdir(parents=True, exist_ok=True)
    config_path.write_text(render_project_config_yaml(config), encoding="utf-8")

    print(f"Created {config_path}")
    if suggested_packs:
        joined = " ".join(suggested_packs)
        print(
            f"Suggested stack rule pack(s): {', '.join(suggested_packs)} "
            f"(enable with 'spechatch agents add {joined} --sync' or re-run with '--auto-packs')"
        )
    print("Next steps:")
    print(f"  1. Review and customize {config_path}")
    print(
        "  2. Run 'spechatch constitute' (or 'spechatch constitute --scan') to create your constitution"
    )
    return 0


def _cmd_constitute(args: argparse.Namespace, cwd: Path, *, global_env: Path | None = None) -> int:
    config_path = _resolve_config_path(args.config, cwd)
    try:
        config = load_project_config(config_path)
    except ConfigError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1

    try:
        active_locale = _resolve_active_locale(
            args, cwd, project_locale=config.locale, global_env=global_env
        )
    except LocaleError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1

    raw_const_path = Path(config.paths.constitution_file)
    const_path = raw_const_path if raw_const_path.is_absolute() else cwd / raw_const_path

    if const_path.exists() and not args.force:
        print(
            f"Error: {const_path} already exists. Pass --force to overwrite.",
            file=sys.stderr,
        )
        return 1

    scan = scan_repository(cwd) if args.scan else None
    try:
        content = render_constitution_markdown(
            config,
            scan=scan,
            cwd=cwd,
            template_path=getattr(args, "template", None),
            locale=active_locale,
        )
    except ConstitutionError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1

    const_path.parent.mkdir(parents=True, exist_ok=True)
    const_path.write_text(content, encoding="utf-8")
    print(f"Created {const_path}")
    return 0


def _print_market_entries(entries: list[Any], *, heading: str) -> None:
    import textwrap

    is_tty = sys.stdout.isatty()
    bold_cyan = "\033[1;36m" if is_tty else ""
    dim = "\033[2m" if is_tty else ""
    reset = "\033[0m" if is_tty else ""

    print(f"{heading} ({len(entries)}):")
    for e in entries:
        print(f"\n  {bold_cyan}{e.name}{reset}  {dim}({e.source}@{e.ref}){reset}")
        if e.description:
            desc_clean = " ".join(e.description.split())
            print(
                textwrap.fill(
                    desc_clean,
                    width=88,
                    initial_indent="    ",
                    subsequent_indent="    ",
                )
            )
        print(
            f"    {dim}Install: spechatch agents market install {e.source} {e.name} --sync{reset}"
        )


def _cmd_agents_market(args: argparse.Namespace, cwd: Path) -> int:
    from spechatch.agents_market import (
        MarketError,
        install_market_skill,
        list_market_skills,
        search_market_skills,
        update_market_skills,
    )

    action = getattr(args, "market_command", None)
    if action not in ("list", "search", "install", "update"):
        print(
            "Usage: spechatch agents market {list|search|install|update} [options]",
            file=sys.stderr,
        )
        return 1

    as_json = bool(getattr(args, "as_json", False))

    if action == "list":
        try:
            with cli_spinner(f"Listing skills in {args.source}...", cwd=cwd):
                entries = list_market_skills(args.source, ref=getattr(args, "ref", None))
        except MarketError as exc:
            print(f"Error: {exc}", file=sys.stderr)
            return 1
        if as_json:
            print(json.dumps([e.model_dump(mode="json") for e in entries], indent=2))
            return 0
        if not entries:
            print(f"No skills found in {args.source}.")
            return 0
        _print_market_entries(entries, heading=f"Skills in {args.source}")
        return 0

    config_path = _resolve_config_path(args.config, cwd)
    try:
        config = load_project_config(config_path)
    except ConfigError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1

    if action == "search":
        sources = getattr(args, "sources", None) or None
        source_label = ", ".join(sources) if sources else "configured marketplaces"
        try:
            with cli_spinner(f"Searching {source_label} for '{args.query}'...", cwd=cwd):
                matches = search_market_skills(config, args.query, sources=sources)
        except MarketError as exc:
            print(f"Error: {exc}", file=sys.stderr)
            return 1
        if as_json:
            print(json.dumps([e.model_dump(mode="json") for e in matches], indent=2))
            return 0
        if not matches:
            print(f"No skills matched '{args.query}'.")
            return 0
        _print_market_entries(matches, heading=f"Skills matching '{args.query}'")
        return 0

    if action == "install":
        skill_label = getattr(args, "skill_name", None) or args.source
        try:
            with cli_spinner(f"Installing skill '{skill_label}' from {args.source}...", cwd=cwd):
                res = install_market_skill(
                    config,
                    cwd,
                    args.source,
                    skill_name=getattr(args, "skill_name", None),
                    ref=getattr(args, "ref", None),
                    force=bool(getattr(args, "force", False)),
                    sync=bool(getattr(args, "sync", False)),
                    config_path=config_path,
                )
        except MarketError as exc:
            print(f"Error: {exc}", file=sys.stderr)
            return 1
        if as_json:
            print(json.dumps(res.model_dump(mode="json"), indent=2))
            return 0 if (res.security_passed or res.files_installed > 0) else 1
        if not res.security_passed and res.files_installed == 0:
            print(
                f"[BLOCKED] Pre-install security scan rejected skill '{res.name}' "
                f"from {res.source}@{res.ref} ({len(res.security_findings)} finding(s)):",
                file=sys.stderr,
            )
            for f in res.security_findings:
                loc = f"{f.file}:{f.line}" if f.line is not None else f.file
                print(f"  [{f.severity.upper()}] {f.code} ({loc}): {f.message}", file=sys.stderr)
            print("Pass --force only if you have audited and trust this skill.", file=sys.stderr)
            return 1
        print(
            f"Installed skill '{res.name}' ({res.files_installed} file(s)) from "
            f"{res.source}@{res.ref} -> {res.dest_dir}"
        )
        if res.added_to_config:
            print(f"Enabled '{res.name}' in spechatch.project.yml.")
        if res.synced:
            print("Synced agent assets across configured IDE targets.")
        return 0

    # action == "update"
    try:
        with cli_spinner("Updating installed marketplace skills...", cwd=cwd):
            results = update_market_skills(
                config,
                cwd,
                skill_name=getattr(args, "skill_name", None),
                force=bool(getattr(args, "force", False)),
                sync=bool(getattr(args, "sync", False)),
                config_path=config_path,
            )
    except MarketError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1
    any_blocked = any(not r.security_passed and r.files_installed == 0 for r in results)
    if as_json:
        print(json.dumps([r.model_dump(mode="json") for r in results], indent=2))
        return 1 if any_blocked else 0
    if not results:
        print("No installed marketplace skills found to update.")
        return 0
    for r in results:
        if not r.security_passed and r.files_installed == 0:
            print(f"[BLOCKED] {r.name} ({r.source}@{r.ref}) failed security scan.", file=sys.stderr)
        else:
            print(f"[UPDATED] {r.name} ({r.files_installed} file(s)) from {r.source}@{r.ref}")
    return 1 if any_blocked else 0


def _cmd_agent_group(
    group: str,
    args: argparse.Namespace,
    cwd: Path,
) -> int:
    config_path = _resolve_config_path(args.config, cwd)
    action = args.subcommand
    if action == "market":
        return _cmd_agents_market(args, cwd)
    kind_filter: Literal["all", "skill", "rule_pack"] = (
        "skill" if group == "skills" else ("rule_pack" if group == "rules" else "all")
    )

    if action == "catalog":
        enabled_skills: set[str] = set()
        enabled_packs: set[str] = set()
        cfg_for_cat = None
        if config_path.is_file():
            try:
                cfg_for_cat = load_project_config(config_path)
                enabled_skills = set(cfg_for_cat.agents.skills)
                enabled_packs = set(cfg_for_cat.agents.rule_packs)
            except ConfigError:
                pass
        entries = list_catalog(
            kind_filter=kind_filter,
            tier_filter=args.tier,
            config=cfg_for_cat,
            cwd=cwd,
        )
        if not entries:
            print("No matching catalog entries.")
            return 0
        for entry in entries:
            is_enabled = (
                entry.name in enabled_skills
                if entry.kind == "skill"
                else entry.name in enabled_packs
            )
            state_label = "enabled" if is_enabled else "available"
            kind_label = "skill" if entry.kind == "skill" else "rule "
            print(
                f"[{kind_label}] [{entry.tier:11s}] [{state_label:9s}] "
                f"{entry.name} — {entry.summary}"
            )
        return 0

    try:
        config = load_project_config(config_path)
    except ConfigError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1

    try:
        if action == "add":
            config, added, already = add_agent_packs(
                config_path, args.names, kind_filter=kind_filter, cwd=cwd
            )
            if added:
                print(f"Added to {config_path.name}: {', '.join(added)}")
            if already:
                print(f"Already enabled: {', '.join(already)}")
            if args.sync:
                if group == "agents" and config.agents.compiler.enabled:
                    combined = compile_and_sync_agents(config, cwd)
                else:
                    combined = SyncReport()
                    if group in ("skills", "agents"):
                        combined.items.extend(sync_skills(config, cwd).items)
                    if group in ("rules", "agents"):
                        combined.items.extend(sync_rules(config, cwd).items)
                _print_sync_report(combined, cwd, dry_run=False)
            return 0

        if action == "remove":
            config, removed, not_enabled = remove_agent_packs(
                config_path, args.names, kind_filter=kind_filter, cwd=cwd
            )
            if removed:
                print(f"Removed from {config_path.name}: {', '.join(removed)}")
            if not_enabled:
                print(f"Not enabled: {', '.join(not_enabled)}")
            return 0

        if action == "list":
            statuses: list[AgentAssetStatus] = []
            if group in ("skills", "agents"):
                statuses.extend(list_skills(config, cwd))
            if group in ("rules", "agents"):
                statuses.extend(list_rules(config, cwd))
            _print_asset_statuses(statuses, cwd)
            return 0

        if action == "push":
            pack_name = str(args.name).strip()
            pack_dir = (
                Path(args.pack_dir).resolve()
                if getattr(args, "pack_dir", None)
                else (cwd / ".spechatch" / "packs" / pack_name)
            )
            files_map = collect_pack_files_for_push(
                pack_dir,
                security_gate=config.agents.compiler.security_gate,
            )
            client = IncubatorClient.from_project(config, cwd=cwd)
            try:
                published = client.publish_org_pack(
                    name=pack_name,
                    version=str(args.version).strip(),
                    files=files_map,
                    description=str(getattr(args, "description", "") or "").strip(),
                )
            except IncubatorClientError as exc:
                print(f"Error publishing org pack: {exc}", file=sys.stderr)
                return 1
            print(
                f"Published org pack '{published['name']}@{published['version']}' "
                f"({published['file_count']} file(s), sha256={published['content_sha256'][:12]})."
            )
            return 0

        if action == "pull":
            pack_name = str(args.name).strip()
            client = IncubatorClient.from_project(config, cwd=cwd)
            try:
                pack_data = client.get_org_pack(
                    pack_name,
                    version=getattr(args, "version", None),
                )
            except IncubatorClientError as exc:
                print(f"Error pulling org pack: {exc}", file=sys.stderr)
                return 1
            dest_override = Path(args.dest).resolve() if getattr(args, "dest", None) else None
            dest_root, count = install_org_pack_locally(
                pack_data,
                cwd,
                dest_dir=dest_override,
                security_gate=config.agents.compiler.security_gate,
            )
            try:
                rel_dest = dest_root.relative_to(cwd).as_posix()
            except ValueError:
                rel_dest = dest_root.as_posix()
            print(
                f"Pulled org pack '{pack_data['name']}@{pack_data['version']}' "
                f"({count} file(s)) -> {rel_dest}"
            )
            if getattr(args, "sync", False):
                if config.agents.compiler.enabled:
                    combined = compile_and_sync_agents(config, cwd)
                else:
                    combined = SyncReport()
                    combined.items.extend(sync_skills(config, cwd).items)
                    combined.items.extend(sync_rules(config, cwd).items)
                _print_sync_report(combined, cwd, dry_run=False)
            return 0

        if action == "registry":
            client = IncubatorClient.from_project(config, cwd=cwd)
            try:
                packs = client.list_org_packs(
                    all_versions=bool(getattr(args, "all_versions", False))
                )
            except IncubatorClientError as exc:
                print(f"Error listing org packs: {exc}", file=sys.stderr)
                return 1
            if not packs:
                print("No org agent packs published on the Incubator.")
                return 0
            for p in packs:
                desc = f" — {p['description']}" if p.get("description") else ""
                print(
                    f"  {p['name']}@{p['version']}  "
                    f"({p['file_count']} file(s), by {p['published_by']}){desc}"
                )
            return 0

        if action == "import":
            imp_report = import_agent_sources(
                config,
                cwd,
                source=getattr(args, "from_source", "auto") or "auto",
                dry_run=bool(getattr(args, "dry_run", False)),
                force=bool(getattr(args, "force", False)),
            )
            if not imp_report.items:
                print("No unmanaged IDE rules or skills found to import.")
                return 0
            prefix = "[dry-run] " if imp_report.dry_run else ""
            for item in imp_report.items:
                print(
                    f"{prefix}[{item.action:16s}] {item.kind:5s} {item.source_path} -> {item.dest_path}"
                )
            imported_cnt = sum(
                1 for i in imp_report.items if i.action in ("imported", "overwritten")
            )
            print(
                f"{prefix}Processed {len(imp_report.items)} item(s) "
                f"({imported_cnt} {'planned' if imp_report.dry_run else 'written'} in {imp_report.source_dir})."
            )
            return 0

        if action == "check":
            if not config.agents.compiler.enabled:
                print(
                    "Agent compiler is not enabled (set agents.compiler.enabled: true in "
                    f"{config_path.name})."
                )
                return 0
            cli_targets_raw = getattr(args, "targets", None)
            cli_targets = (
                [t.strip() for t in cli_targets_raw.split(",") if t.strip()]
                if isinstance(cli_targets_raw, str) and cli_targets_raw.strip()
                else None
            )
            drifted = check_agent_compiler_drift(config, cwd, targets=cli_targets)
            if not drifted:
                print("All compiled agent target files are up to date.")
                return 0
            print(
                f"Detected drift in {len(drifted)} compiled agent target file(s):",
                file=sys.stderr,
            )
            for rel_path in drifted:
                print(f"  - {rel_path}", file=sys.stderr)
            print("Run 'spechatch agents sync' to recompile.", file=sys.stderr)
            return 1

        if action == "sync":
            cli_targets_raw = getattr(args, "targets", None)
            cli_targets = (
                [t.strip() for t in cli_targets_raw.split(",") if t.strip()]
                if isinstance(cli_targets_raw, str) and cli_targets_raw.strip()
                else None
            )
            if group == "agents" and config.agents.compiler.enabled:
                combined = compile_and_sync_agents(
                    config,
                    cwd,
                    targets=cli_targets,
                    dry_run=args.dry_run or args.diff,
                    diff=args.diff,
                    force=args.force,
                )
            else:
                combined = SyncReport()
                if group in ("skills", "agents"):
                    combined.items.extend(
                        sync_skills(
                            config,
                            cwd,
                            dry_run=args.dry_run,
                            show_diff=args.diff,
                            force=args.force,
                        ).items
                    )
                if group in ("rules", "agents"):
                    combined.items.extend(
                        sync_rules(
                            config,
                            cwd,
                            dry_run=args.dry_run,
                            show_diff=args.diff,
                            force=args.force,
                        ).items
                    )
            _print_sync_report(combined, cwd, dry_run=args.dry_run or args.diff)
            return 0
    except AgentSyncError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1

    print(
        f"Error: specify 'catalog', 'add', 'remove', 'list', or 'sync' after 'spechatch {group}'.",
        file=sys.stderr,
    )
    return 1


def _cmd_new(args: argparse.Namespace, cwd: Path, *, global_env: Path | None = None) -> int:
    config_path = _resolve_config_path(args.config, cwd)
    try:
        config = load_project_config(config_path)
    except ConfigError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1

    depends_on = (
        [item.strip() for item in args.depends_on.split(",") if item.strip()]
        if args.depends_on
        else []
    )
    raw_author = (
        args.author
        if args.author is not None
        else load_settings(cwd=cwd, global_env=global_env).author
    )
    authors = [raw_author.strip()] if raw_author and raw_author.strip() else []
    explicit_id = args.id
    remote_client: IncubatorClient | None = None

    if not getattr(args, "no_hooks", False):
        try:
            run_hooks(
                config,
                cwd,
                "before-spec",
                HookPayload(
                    event="before-spec",
                    project=config.project,
                    kind=args.kind,
                    spec_id=explicit_id,
                    title=args.title,
                    status=config.statuses.default,
                    cwd=str(cwd),
                ),
            )
        except HookError as exc:
            print(f"Error: {exc}", file=sys.stderr)
            return 1

    settings = load_settings(cwd=cwd, global_env=global_env)
    use_remote, is_auto = _resolve_cli_remote(args, settings)
    if use_remote and not args.offline and not explicit_id:
        if args.kind not in config.paths.kinds:
            valid = ", ".join(config.paths.kinds.keys())
            print(f"Error: Unknown spec kind '{args.kind}'. Valid kinds: {valid}", file=sys.stderr)
            return 1
        eff_name, counter_cfg = _resolve_effective_counter(config, args.kind)
        local_specs, _ = discover_specs(config, cwd)
        local_floor = next_local_counter_value(config, args.kind, local_specs)
        remote_client = IncubatorClient.from_project(config, cwd=cwd, global_env=global_env)
        idem_key = make_idempotency_key(
            config.project,
            args.kind,
            slugify(args.title),
            authors[0] if authors else "",
        )
        try:
            alloc = remote_client.allocate_id(
                config.project,
                counter_name=eff_name,
                prefix=counter_cfg.prefix or "",
                start=local_floor,
                pad=counter_cfg.pad if counter_cfg.pad is not None else 6,
                step=counter_cfg.step if counter_cfg.step is not None else 1,
                idempotency_key=idem_key,
            )
            explicit_id = str(alloc["id"])
        except IncubatorClientError as exc:
            if is_auto:
                print(
                    f"Warning: auto-sync skipped remote ID allocation ({exc}); creating locally.",
                    file=sys.stderr,
                )
                remote_client = None
            else:
                print(
                    f"Error: {exc}\nTip: Pass --offline to create a local DRAFT spec without the incubator.",
                    file=sys.stderr,
                )
                return 1

    try:
        active_locale = _resolve_active_locale(
            args, cwd, project_locale=config.locale, global_env=global_env
        )
    except LocaleError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1

    try:
        record = create_spec(
            config,
            cwd,
            kind=args.kind,
            title=args.title,
            epic_id=args.epic,
            depends_on=depends_on,
            version=args.spec_version,
            authors=authors,
            offline=args.offline,
            explicit_id=explicit_id,
            locale=active_locale,
        )
    except SpecError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1

    if remote_client is not None:
        try:
            remote_client.upsert_roadmap(config.project, spec=record)
        except IncubatorClientError as exc:
            print(
                f"Warning: created local spec but failed to upsert roadmap: {exc}", file=sys.stderr
            )

    if not getattr(args, "no_hooks", False):
        after_results = run_hooks(
            config,
            cwd,
            "after-spec",
            HookPayload(
                event="after-spec",
                project=config.project,
                kind=record.kind,
                spec_id=record.id,
                title=record.title,
                status=record.status,
                tasks_done=record.tasks_done,
                tasks_total=record.tasks_total,
                cwd=str(cwd),
            ),
        )
        for hr in after_results:
            if not hr.skipped and hr.returncode != 0:
                print(
                    f"Warning: after-spec hook '{hr.command}' exited with code {hr.returncode}",
                    file=sys.stderr,
                )

    try:
        rel = record.path.relative_to(cwd)
    except ValueError:
        rel = record.path

    raw_links = getattr(args, "links", None) or []
    if raw_links:
        for raw_link in raw_links:
            try:
                parsed_link = parse_external_link(raw_link, trackers=config.trackers)
                add_link_to_spec_file(record.primary_file, parsed_link)
            except LinkError as exc:
                print(f"Error attaching link '{raw_link}': {exc}", file=sys.stderr)
                return 1

    print(f"Created {record.kind} {record.id} at {rel}")
    return 0


def _cmd_link(args: argparse.Namespace, cwd: Path, *, global_env: Path | None = None) -> int:
    config_path = _resolve_config_path(args.config, cwd)
    try:
        config = load_project_config(config_path)
    except ConfigError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1

    sub = getattr(args, "link_command", None)
    as_json = bool(getattr(args, "as_json", False))
    settings = load_settings(cwd=cwd, global_env=global_env)
    use_remote, is_auto = _resolve_cli_remote(args, settings)

    if sub == "list" and bool(getattr(args, "remote", False)):
        client = IncubatorClient(base_url=settings.url, api_key=settings.effective_api_key)
        try:
            target_spec_id = getattr(args, "spec_id", None)
            if target_spec_id or args.provider or args.kind or args.ref:
                remote_res = client.query_project_links(
                    config.project,
                    spec_id=target_spec_id,
                    provider=args.provider,
                    kind=args.kind,
                    ref=args.ref,
                )
            else:
                remote_res = client.list_project_links(config.project)
        except IncubatorClientError as exc:
            print(f"Error querying Incubator links: {exc}", file=sys.stderr)
            return 1
        links_list = remote_res.get("links", [])
        if as_json:
            print(
                json.dumps(
                    {"count": len(links_list), "remote": True, "links": links_list},
                    indent=2,
                )
            )
        elif not links_list:
            print("No matching remote external links found.")
        else:
            for item in links_list:
                title_part = f" — {item['title']}" if item.get("title") else ""
                print(
                    f"{item['spec_id']} [{item['provider']}/{item['kind']}] "
                    f"{item['ref']} ({item['relation']}): {item['url']}{title_part}"
                )
        return 0

    specs, parse_errors = discover_specs(config, cwd)
    if parse_errors and not specs:
        for err in parse_errors:
            print(f"Error: {err}", file=sys.stderr)
        return 1
    by_id = {s.id: s for s in specs}

    if sub == "add":
        targets: list[str] = list(args.targets)
        if len(targets) < 2:
            print(
                "Error: usage: spechatch link add <spec_id...> <url_or_ref>",
                file=sys.stderr,
            )
            return 1
        spec_ids = targets[:-1]
        raw_url_or_ref = targets[-1]
        missing = [sid for sid in spec_ids if sid not in by_id]
        if missing:
            print(f"Error: unknown spec ID(s): {', '.join(missing)}", file=sys.stderr)
            return 1
        try:
            parsed_link = parse_external_link(
                raw_url_or_ref,
                trackers=config.trackers,
                provider=args.provider,
                kind=args.kind,
                relation=args.relation,
                title=args.title,
            )
        except LinkError as exc:
            print(f"Error: {exc}", file=sys.stderr)
            return 1

        results: list[dict[str, Any]] = []
        for sid in spec_ids:
            spec = by_id[sid]
            try:
                changed, saved = add_link_to_spec_file(spec.primary_file, parsed_link)
            except LinkError as exc:
                print(f"Error updating {sid}: {exc}", file=sys.stderr)
                return 1
            results.append(
                {
                    "spec_id": sid,
                    "changed": changed,
                    "link": saved.model_dump(mode="json"),
                }
            )

        remote_synced = False
        if use_remote:
            client = IncubatorClient(base_url=settings.url, api_key=settings.effective_api_key)
            try:
                for item in results:
                    lnk = item["link"]
                    client.upsert_spec_link(
                        config.project,
                        item["spec_id"],
                        provider=lnk["provider"],
                        kind=lnk["kind"],
                        ref=lnk["ref"],
                        url=lnk["url"],
                        title=lnk.get("title"),
                        relation=lnk.get("relation", "tracks"),
                    )
                remote_synced = True
            except IncubatorClientError as exc:
                if is_auto:
                    print(
                        f"Warning: auto-sync failed to push link(s) to Incubator ({exc}); "
                        "local frontmatter updated.",
                        file=sys.stderr,
                    )
                else:
                    print(f"Error syncing link(s) to Incubator: {exc}", file=sys.stderr)
                    return 1

        if as_json:
            print(
                json.dumps(
                    {"action": "add", "remote_synced": remote_synced, "results": results},
                    indent=2,
                )
            )
        else:
            for item in results:
                verb = "Linked" if item["changed"] else "Already linked"
                lnk = item["link"]
                print(
                    f"{verb} {item['spec_id']} -> [{lnk['provider']}] {lnk['ref']} ({lnk['url']})"
                )
        return 0

    if sub == "remove":
        targets = list(args.targets)
        if len(targets) < 2:
            print(
                "Error: usage: spechatch link remove <spec_id...> <ref_or_url>",
                file=sys.stderr,
            )
            return 1
        spec_ids = targets[:-1]
        ref_or_url = targets[-1]
        missing = [sid for sid in spec_ids if sid not in by_id]
        if missing:
            print(f"Error: unknown spec ID(s): {', '.join(missing)}", file=sys.stderr)
            return 1

        removed_rows: list[dict[str, Any]] = []
        for sid in spec_ids:
            spec = by_id[sid]
            try:
                removed = remove_link_from_spec_file(spec.primary_file, ref_or_url)
            except LinkError as exc:
                print(f"Error updating {sid}: {exc}", file=sys.stderr)
                return 1
            removed_rows.append(
                {
                    "spec_id": sid,
                    "removed": [lnk.model_dump(mode="json") for lnk in removed],
                }
            )

        remote_synced = False
        if use_remote:
            client = IncubatorClient(base_url=settings.url, api_key=settings.effective_api_key)
            try:
                needle = ref_or_url.strip().lower()
                for sid in spec_ids:
                    remote_list = client.list_spec_links(config.project, sid).get("links", [])
                    for rlnk in remote_list:
                        r_ref = str(rlnk.get("ref", "")).lower()
                        r_url = str(rlnk.get("url", "")).rstrip("/").lower()
                        if r_ref == needle or r_url == needle.rstrip("/"):
                            client.delete_spec_link(config.project, sid, str(rlnk["id"]))
                remote_synced = True
            except IncubatorClientError as exc:
                if is_auto:
                    print(
                        f"Warning: auto-sync failed to delete link(s) on Incubator ({exc}); "
                        "local frontmatter updated.",
                        file=sys.stderr,
                    )
                else:
                    print(f"Error deleting link(s) on Incubator: {exc}", file=sys.stderr)
                    return 1

        if as_json:
            print(
                json.dumps(
                    {"action": "remove", "remote_synced": remote_synced, "results": removed_rows},
                    indent=2,
                )
            )
        else:
            for row in removed_rows:
                count = len(row["removed"])
                print(f"Removed {count} link(s) matching '{ref_or_url}' from {row['spec_id']}.")
        return 0

    if sub == "list":
        target_spec_id = getattr(args, "spec_id", None)
        if target_spec_id and target_spec_id not in by_id:
            print(f"Error: unknown spec ID '{target_spec_id}'.", file=sys.stderr)
            return 1
        matches = query_local_links(
            specs,
            spec_id=target_spec_id,
            provider=args.provider,
            kind=args.kind,
            ref=args.ref,
        )
        payload = [
            {
                "spec_id": spec.id,
                "spec_title": spec.title,
                "spec_status": spec.status,
                **lnk.model_dump(mode="json"),
            }
            for spec, lnk in matches
        ]
        if as_json:
            print(json.dumps({"count": len(payload), "remote": False, "links": payload}, indent=2))
        elif not payload:
            print("No matching external links found.")
        else:
            for item in payload:
                title_part = f" — {item['title']}" if item.get("title") else ""
                print(
                    f"{item['spec_id']} [{item['provider']}/{item['kind']}] "
                    f"{item['ref']} ({item['relation']}): {item['url']}{title_part}"
                )
        return 0

    print("Error: specify a subcommand: add, remove, or list.", file=sys.stderr)
    return 1


def _cmd_promote(args: argparse.Namespace, cwd: Path, *, global_env: Path | None = None) -> int:
    config_path = _resolve_config_path(args.config, cwd)
    try:
        config = load_project_config(config_path)
    except ConfigError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1

    try:
        active_locale = _resolve_active_locale(
            args, cwd, project_locale=config.locale, global_env=global_env
        )
    except LocaleError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1

    depends_on = (
        [item.strip() for item in args.depends_on.split(",") if item.strip()]
        if args.depends_on
        else None
    )
    settings = load_settings(cwd=cwd, global_env=global_env)
    effective_author = args.author or settings.author
    authors = [effective_author] if effective_author else None
    to_kind: str = args.to_kind

    explicit_id = args.id
    remote_client: IncubatorClient | None = None
    use_remote, is_auto = _resolve_cli_remote(args, settings)
    if use_remote:
        remote_client = IncubatorClient(
            base_url=settings.url,
            api_key=settings.effective_api_key,
        )
        if not explicit_id:
            counter_name, counter_cfg = _resolve_effective_counter(config, to_kind)
            prefix = counter_cfg.prefix if counter_cfg.prefix is not None else ""
            pad = counter_cfg.pad if counter_cfg.pad is not None else 6
            step = counter_cfg.step if counter_cfg.step is not None else 1
            local_specs, _ = discover_specs(config, cwd)
            start = next_local_counter_value(config, to_kind, local_specs)
            idem_key = make_idempotency_key(
                config.project, f"promote-{to_kind}", args.spec_id, args.title or ""
            )
            try:
                alloc = remote_client.allocate_id(
                    config.project,
                    counter_name=counter_name,
                    prefix=prefix,
                    pad=pad,
                    step=step,
                    start=start,
                    idempotency_key=idem_key,
                )
                explicit_id = str(alloc["id"])
            except IncubatorClientError as exc:
                if is_auto:
                    print(
                        f"Warning: auto-sync skipped remote ID allocation ({exc}); promoting locally.",
                        file=sys.stderr,
                    )
                    remote_client = None
                else:
                    print(f"Error allocating remote ID: {exc}", file=sys.stderr)
                    return 1

    try:
        updated_source, target = promote_spec(
            config,
            cwd,
            args.spec_id,
            to_kind=to_kind,
            title=args.title,
            epic_id=args.epic,
            depends_on=depends_on,
            version=args.spec_version,
            authors=authors,
            explicit_id=explicit_id,
            force=args.force,
            locale=active_locale,
        )
    except SpecError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1

    sync_roadmap(config, cwd, dry_run=False, locale=active_locale)

    if remote_client is not None:
        for rec in (updated_source, target):
            try:
                remote_client.upsert_roadmap(config.project, spec=rec)
            except IncubatorClientError as exc:
                print(
                    f"Warning: promoted locally but failed to upsert {rec.id} to roadmap: {exc}",
                    file=sys.stderr,
                )

    if not getattr(args, "no_hooks", False):
        after_results = run_hooks(
            config,
            cwd,
            "after-spec",
            HookPayload(
                event="after-spec",
                project=config.project,
                kind=target.kind,
                spec_id=target.id,
                title=target.title,
                status=target.status,
                tasks_done=target.tasks_done,
                tasks_total=target.tasks_total,
                cwd=str(cwd),
            ),
        )
        for hr in after_results:
            if not hr.skipped and hr.returncode != 0:
                print(
                    f"Warning: after-spec hook '{hr.command}' exited with code {hr.returncode}",
                    file=sys.stderr,
                )

    try:
        rel = target.path.relative_to(cwd)
    except ValueError:
        rel = target.path
    print(
        f"Promoted {updated_source.kind} {updated_source.id} -> {target.kind} {target.id} at {rel}"
    )
    return 0


def _cmd_create(args: argparse.Namespace, cwd: Path, *, global_env: Path | None = None) -> int:
    if args.subcommand == "makefile":
        try:
            out_path, action = create_makefile(
                cwd,
                directory=args.dir,
                output_path=args.output,
                runner=args.runner,
                include_incubator=not args.local_only,
                append=args.append,
                force=args.force,
            )
        except MakefileGenError as exc:
            print(f"Error: {exc}", file=sys.stderr)
            return 1

        try:
            rel = out_path.relative_to(cwd.resolve())
        except ValueError:
            rel = out_path
        print(f"Makefile {action} at {rel} (run 'make sh-help' to list shortcuts).")
        return 0

    if args.subcommand == "justfile":
        try:
            out_path, action, content = create_justfile(
                cwd,
                directory=args.dir,
                output_path=args.output,
                runner=args.runner,
                include_incubator=not args.local_only,
                append=args.append,
                force=args.force,
                dry_run=args.dry_run,
            )
        except JustfileGenError as exc:
            print(f"Error: {exc}", file=sys.stderr)
            return 1

        try:
            rel = out_path.relative_to(cwd.resolve())
        except ValueError:
            rel = out_path
        if args.dry_run:
            print(f"[dry-run] justfile would be {action} at {rel}:\n")
            print(content)
        else:
            print(f"justfile {action} at {rel} (run 'just sh-help' to list recipes).")
        return 0

    if args.subcommand != "blueprint":
        print(
            "Error: specify 'blueprint', 'makefile', or 'justfile' after 'spechatch create'.",
            file=sys.stderr,
        )
        return 1

    project_name: str | None = None
    project_locale: str | None = None
    templates_dir = ".spechatch/templates"
    config_path = _resolve_config_path(args.config, cwd)
    if config_path.is_file():
        try:
            cfg = load_project_config(config_path)
            project_name = cfg.project
            project_locale = cfg.locale
            templates_dir = cfg.paths.templates_dir
        except ConfigError:
            pass

    try:
        active_locale = _resolve_active_locale(
            args, cwd, project_locale=project_locale, global_env=global_env
        )
    except LocaleError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1

    try:
        out_path = create_blueprint(
            cwd,
            name=args.name,
            template_path=args.template,
            output_path=args.output,
            project_name=project_name,
            templates_dir=templates_dir,
            force=args.force,
            locale=active_locale,
        )
    except BlueprintError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1

    try:
        rel = out_path.relative_to(cwd.resolve())
    except ValueError:
        rel = out_path
    print(f"Created blueprint at {rel}")
    return 0


def _expand_spec_ids(raw_ids: list[str] | str | None) -> list[str]:
    """Expand space- and comma-separated spec IDs, deduplicating while preserving order."""
    if raw_ids is None:
        return []
    items = [raw_ids] if isinstance(raw_ids, str) else list(raw_ids)
    expanded: list[str] = []
    seen: set[str] = set()
    for item in items:
        for part in item.split(","):
            sid = part.strip()
            if sid and sid not in seen:
                seen.add(sid)
                expanded.append(sid)
    return expanded


def _cmd_step(args: argparse.Namespace, cwd: Path, *, global_env: Path | None = None) -> int:
    config_path = _resolve_config_path(args.config, cwd)
    try:
        config = load_project_config(config_path)
    except ConfigError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1

    spec_ids = _expand_spec_ids(args.spec_id)
    if not spec_ids:
        print("Error: Provide at least one spec ID.", file=sys.stderr)
        return 1

    specs, _ = discover_specs(config, cwd)
    by_id = {s.id: s for s in specs}

    settings = load_settings(cwd=cwd, global_env=global_env)
    use_remote, is_auto = _resolve_cli_remote(args, settings)
    client = (
        IncubatorClient.from_project(config, cwd=cwd, global_env=global_env) if use_remote else None
    )
    const_hash = compute_constitution_hash(config, cwd) if use_remote else None

    rc = 0
    for sid in spec_ids:
        matched = by_id.get(sid)
        if matched is None:
            print(f"Error: Spec '{sid}' not found.", file=sys.stderr)
            rc = 1
            continue

        if client is not None:
            try:
                client.upsert_roadmap(
                    config.project,
                    spec=matched,
                    constitution_hash=const_hash,
                )
            except IncubatorClientError as exc:
                if is_auto:
                    print(f"Warning: auto-sync skipped ({exc}).", file=sys.stderr)
                else:
                    print(f"Error: {exc}", file=sys.stderr)
                    rc = 1
                    continue

        print(
            f"{matched.id} ({matched.kind}, status={matched.status}): "
            f"{matched.tasks_done}/{matched.tasks_total} tasks complete"
        )
    return rc


def _cmd_transition(args: argparse.Namespace, cwd: Path, *, global_env: Path | None = None) -> int:
    config_path = _resolve_config_path(args.config, cwd)
    try:
        config = load_project_config(config_path)
    except ConfigError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1

    try:
        result = transition_spec_status(
            config,
            cwd,
            args.spec_id,
            args.status,
            force=bool(args.force),
        )
    except SpecError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1

    settings = load_settings(cwd=cwd, global_env=global_env)
    use_remote, is_auto = _resolve_cli_remote(args, settings)
    synced_remote = False
    warning: str | None = None
    if use_remote:
        try:
            client = IncubatorClient.from_project(config, cwd=cwd, global_env=global_env)
            client.upsert_roadmap(
                config.project,
                spec=result.spec,
                constitution_hash=compute_constitution_hash(config, cwd),
            )
            synced_remote = True
        except IncubatorClientError as exc:
            if is_auto:
                warning = f"Auto-sync skipped: {exc}"
            else:
                print(f"Error: {exc}", file=sys.stderr)
                return 1

    if args.json:
        payload: dict[str, Any] = {
            "spec_id": result.spec.id,
            "kind": result.spec.kind,
            "previous_status": result.previous_status,
            "status": result.status,
            "changed": result.changed,
            "requires_human_approval": result.requires_human_approval,
            "roadmap_updated": result.roadmap_updated,
            "synced_remote": synced_remote,
        }
        if is_auto:
            payload["auto_synced"] = synced_remote
        if warning:
            payload["warning"] = warning
        print(json.dumps(payload, indent=2))
        return 0

    if warning:
        print(f"Warning: {warning}", file=sys.stderr)
    sync_note = " (synced to Incubator)" if synced_remote else ""
    if result.changed:
        print(
            f"Transitioned {result.spec.id} ({result.spec.kind}): "
            f"{result.previous_status} -> {result.status}{sync_note}"
        )
    else:
        print(
            f"{result.spec.id} ({result.spec.kind}) already in status '{result.status}'{sync_note}"
        )
    return 0


def _cmd_install_hooks(args: argparse.Namespace, cwd: Path) -> int:
    try:
        if args.uninstall:
            hook_path, action = uninstall_git_hooks(cwd)
            if action == "not_found":
                print(f"No pre-commit hook found at {hook_path}.")
            else:
                print(f"Removed managed pre-commit hook at {hook_path}.")
            return 0

        hook_path, action = install_git_hooks(cwd, force=args.force)
        if action == "unchanged":
            print(f"Managed pre-commit hook already up to date at {hook_path}.")
        else:
            print(f"Installed managed pre-commit hook at {hook_path}.")
        return 0
    except HookError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1


def _cmd_verify(args: argparse.Namespace, cwd: Path, *, global_env: Path | None = None) -> int:
    config_path = _resolve_config_path(args.config, cwd)
    try:
        config = load_project_config(config_path)
    except ConfigError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1

    try:
        active_locale = _resolve_active_locale(
            args, cwd, project_locale=config.locale, global_env=global_env
        )
    except LocaleError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1

    try:
        with cli_spinner(
            "Verifying repository and running linked tests...",
            cwd=cwd,
            global_env=global_env,
            enabled=bool(args.run_linked),
        ):
            report = verify_repository(
                config,
                cwd,
                staged=args.staged,
                diff_base=args.diff_base,
                spec_id=args.spec_id,
                strict_scope=args.strict_scope,
                lint_tests=True if args.lint_tests else None,
                run_linked=args.run_linked,
                check_roadmap=not args.no_roadmap,
                locale=active_locale,
            )
    except (SpecError, VerifyError) as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1

    if args.as_json:
        print(report.model_dump_json(indent=2))
        return 0 if report.passed else 1

    for finding in report.findings:
        prefix = "WARN" if finding.severity == "warning" else "FAIL"
        loc = f" ({finding.spec_id})" if finding.spec_id else ""
        print(f"[{prefix}] [{finding.code}]{loc} {finding.message}")

    status_word = "PASSED" if report.passed else "FAILED"
    print(
        f"Verify {status_word}: {report.specs_checked} spec(s) checked, "
        f"{len(report.findings)} finding(s) (mode={report.mode})."
    )
    return 0 if report.passed else 1


def _cmd_attest(args: argparse.Namespace, cwd: Path) -> int:
    config_path = _resolve_config_path(args.config, cwd)
    try:
        config = load_project_config(config_path)
    except ConfigError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1

    if args.verify_path:
        target = Path(args.verify_path)
        if not target.is_absolute():
            target = (cwd / target).resolve()
        result = verify_truth_bundle(target, config, cwd)
        if args.as_json:
            print(result.model_dump_json(indent=2))
        elif result.passed:
            print(
                f"Attestation PASSED: {result.bundle_path} "
                f"(sha256={result.bundle_sha256[:12] if result.bundle_sha256 else 'n/a'})."
            )
        else:
            for msg in result.mismatches:
                print(f"[FAIL] {msg}", file=sys.stderr)
            print(f"Attestation FAILED: {len(result.mismatches)} mismatch(es).", file=sys.stderr)
        return 0 if result.passed else 1

    junit_paths = [
        Path(p) if Path(p).is_absolute() else (cwd / p).resolve() for p in (args.junit_paths or [])
    ]
    sarif_paths = [
        Path(p) if Path(p).is_absolute() else (cwd / p).resolve() for p in (args.sarif_paths or [])
    ]
    try:
        bundle = build_truth_bundle(
            config,
            cwd,
            junit_paths=junit_paths or None,
            sarif_paths=sarif_paths or None,
            lint_tests=True if args.lint_tests else None,
            version_override=args.version,
        )
    except (AttestError, SpecError, VerifyError) as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1

    rendered = bundle.model_dump_json(indent=2) + "\n"
    if args.output:
        out_path = Path(args.output)
        if not out_path.is_absolute():
            out_path = (cwd / out_path).resolve()
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_text(rendered, encoding="utf-8")
        print(
            f"Wrote Truth Bundle to {out_path} "
            f"(specs={bundle.specs.total}, sha256={bundle.bundle_sha256[:12]})."
        )
    else:
        print(rendered, end="")
    return 0


def _cmd_board(args: argparse.Namespace, cwd: Path, *, global_env: Path | None = None) -> int:
    import webbrowser

    from spechatch.board_local import create_local_board_server

    config_path = _resolve_config_path(args.config, cwd)
    try:
        config = load_project_config(config_path)
    except ConfigError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1

    view: str = getattr(args, "view", "board")
    no_open: bool = bool(getattr(args, "no_open", False))
    as_json: bool = bool(getattr(args, "json_output", False))

    if getattr(args, "local", False):
        port: int = int(getattr(args, "port", 0))
        server = create_local_board_server(config, cwd, port=port)
        actual_port = server.server_address[1]
        frag = "#view=graph" if view == "graph" else ""
        url = f"http://127.0.0.1:{actual_port}/ui/projects/{config.project}/board{frag}"
        if as_json:
            print(json.dumps({"mode": "local", "project": config.project, "url": url}))
        else:
            print(f"Local Spec Board ready at {url} (press Ctrl+C to stop)")
        if not no_open:
            webbrowser.open(url)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass
        finally:
            server.server_close()
        return 0

    ttl: int = int(getattr(args, "ttl", 7200))
    slug = getattr(args, "project", None) or config.project
    try:
        client = IncubatorClient.from_project(config, cwd=cwd, global_env=global_env)
        res = client.create_board_session(slug, ttl_seconds=ttl, view=view)
    except IncubatorClientError as exc:
        print(
            f"Error: {exc}\n"
            "Hint: Configure SPECHATCH_URL & SPECHATCH_API_KEY, or run 'spechatch board --local' "
            "for an offline local preview.",
            file=sys.stderr,
        )
        return 1

    launch_url = str(res["launch_url"])
    if as_json:
        print(json.dumps(res, indent=2))
    else:
        print(
            f"Spec Board launch URL (single-use, expires in {res['expires_in_seconds']}s):\n"
            f"  {launch_url}"
        )
    if not no_open:
        webbrowser.open(launch_url)
    return 0


def _cmd_bootstrap(args: argparse.Namespace, cwd: Path, *, global_env: Path | None = None) -> int:
    config_path = _resolve_config_path(args.config, cwd)
    try:
        config = load_project_config(config_path)
    except ConfigError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1

    specs, parse_errors = discover_specs(config, cwd)
    for err in parse_errors:
        print(f"Warning: {err}", file=sys.stderr)

    client = IncubatorClient.from_project(config, cwd=cwd, global_env=global_env)
    try:
        res = client.bootstrap(config, specs)
    except IncubatorClientError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1

    print(
        f"Bootstrapped project '{res['project_slug']}': "
        f"{res['counters_seeded']} counter(s) seeded, {res['specs_upserted']} spec(s) synced."
    )
    return 0


def _print_config_mutation(result: ConfigMutationResult, *, as_json: bool) -> None:
    if as_json:
        print(
            json.dumps(
                {
                    "path": str(result.path),
                    "key": result.key,
                    "previous": result.previous,
                    "current": result.current,
                    "changed": result.changed,
                    "dry_run": result.dry_run,
                },
                indent=2,
            )
        )
        return
    prefix = "[dry-run] " if result.dry_run else ""
    if not result.changed:
        print(f"{prefix}{result.key}: unchanged ({result.current!r})")
    else:
        print(f"{prefix}{result.key}: {result.previous!r} -> {result.current!r}")


def _cmd_config(args: argparse.Namespace, cwd: Path) -> int:
    import yaml

    cfg_path = _resolve_config_path(getattr(args, "config", None), cwd)
    sub = getattr(args, "config_command", None)
    as_json = bool(getattr(args, "json", False))

    if sub == "path":
        print(str(cfg_path))
        return 0

    if sub == "validate":
        res = validate_config_file(cfg_path)
        if as_json:
            print(
                json.dumps(
                    {
                        "path": str(res.path),
                        "valid": res.valid,
                        "project": res.project,
                        "errors": res.errors,
                        "unknown_keys": res.unknown_keys,
                    },
                    indent=2,
                )
            )
        elif res.valid:
            print(f"OK: {res.path} is valid (project={res.project}).")
        else:
            for key in res.unknown_keys:
                print(f"Error: unknown configuration key '{key}' in {res.path}", file=sys.stderr)
            for err in res.errors:
                print(f"Error: {err}", file=sys.stderr)
        return 0 if res.valid else 1

    try:
        if sub == "show":
            cfg = load_project_config(cfg_path)
            section = getattr(args, "section", None)
            if section:
                value: Any = get_config_value(cfg, section)
            else:
                value = cfg.model_dump(mode="json", by_alias=True, exclude_none=True)
            if as_json:
                print(json.dumps(value, indent=2))
            elif section:
                if isinstance(value, (dict, list)):
                    print(yaml.safe_dump(value, sort_keys=False, default_flow_style=False).rstrip())
                else:
                    print(
                        "true"
                        if value is True
                        else "false"
                        if value is False
                        else "null"
                        if value is None
                        else str(value)
                    )
            else:
                print(render_project_config_yaml(cfg).rstrip())
            return 0

        if sub == "get":
            cfg = load_project_config(cfg_path)
            val = get_config_value(cfg, args.key)
            if as_json:
                print(json.dumps(val, indent=2))
            elif isinstance(val, bool):
                print("true" if val else "false")
            elif val is None:
                print("null")
            elif isinstance(val, (dict, list)):
                print(yaml.safe_dump(val, sort_keys=False, default_flow_style=False).rstrip())
            else:
                print(str(val))
            return 0

        if sub == "set":
            res_mut = set_config_value(
                cfg_path,
                args.key,
                args.value,
                dry_run=bool(getattr(args, "dry_run", False)),
            )
            _print_config_mutation(res_mut, as_json=as_json)
            return 0

        if sub == "add":
            res_mut = add_config_list_values(
                cfg_path,
                args.key,
                list(args.values),
                dry_run=bool(getattr(args, "dry_run", False)),
            )
            _print_config_mutation(res_mut, as_json=as_json)
            return 0

        if sub == "remove":
            res_mut = remove_config_list_values(
                cfg_path,
                args.key,
                list(args.values),
                dry_run=bool(getattr(args, "dry_run", False)),
            )
            _print_config_mutation(res_mut, as_json=as_json)
            return 0

        if sub == "unset":
            res_mut = unset_config_value(
                cfg_path,
                args.key,
                dry_run=bool(getattr(args, "dry_run", False)),
            )
            _print_config_mutation(res_mut, as_json=as_json)
            return 0
    except ConfigError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1

    print(
        "Error: specify a subcommand after 'spechatch config' "
        "(show, get, set, add, remove, unset, validate, path).",
        file=sys.stderr,
    )
    return 1


_LOOPBACK_HOSTS = frozenset({"127.0.0.1", "localhost", "::1"})


def _build_incubator_server(
    *,
    host: str,
    port: int,
    timeout_graceful_shutdown: int = 2,
) -> Any:
    """Create a Uvicorn Server that tears down active SSE streams immediately on SIGINT/SIGTERM."""
    import signal

    import uvicorn

    from spechatch.incubator.events import get_event_bus

    class _IncubatorServer(uvicorn.Server):
        def handle_exit(self, sig: int, frame: Any) -> None:
            get_event_bus().close_all()
            super().handle_exit(sig, frame)
            # Deduplicate repeated SIGINT so capture_signals() never fires a double
            # signal inside asyncio.Runner._on_sigint and dumps a traceback.
            if sig == signal.SIGINT and self._captured_signals.count(signal.SIGINT) > 1:
                self._captured_signals = [s for s in self._captured_signals if s != signal.SIGINT]
                self._captured_signals.append(signal.SIGINT)

    config = uvicorn.Config(
        "spechatch.incubator.app:create_app",
        factory=True,
        host=host,
        port=port,
        timeout_graceful_shutdown=timeout_graceful_shutdown,
    )
    return _IncubatorServer(config)


def _cmd_serve(args: argparse.Namespace) -> int:
    auth_flag = bool(getattr(args, "auth", False))
    allow_insecure = bool(getattr(args, "allow_insecure_open_mode", False))
    if auth_flag and allow_insecure:
        print(
            "Error: --auth and --allow-insecure-open-mode cannot be used together.",
            file=sys.stderr,
        )
        return 1

    if auth_flag:
        os.environ["SPECHATCH_AUTH_ENABLED"] = "true"
        get_settings.cache_clear()
    elif allow_insecure:
        os.environ["SPECHATCH_AUTH_ENABLED"] = "false"
        get_settings.cache_clear()

    settings = get_settings()
    if not settings.auth_enabled and args.host not in _LOOPBACK_HOSTS and not allow_insecure:
        print(
            f"Error: Refusing to bind '{args.host}' with SPECHATCH_AUTH_ENABLED=false "
            "(unauthenticated superuser open mode). Pass --auth (or set "
            "SPECHATCH_AUTH_ENABLED=true) or pass --allow-insecure-open-mode explicitly.",
            file=sys.stderr,
        )
        return 1

    if not settings.auth_enabled:
        print(
            "Warning: Incubator is starting in unauthenticated open mode "
            "(SPECHATCH_AUTH_ENABLED=false). Do not expose this port to untrusted networks.",
            file=sys.stderr,
        )

    try:
        import uvicorn
    except ImportError:
        print(
            "Error: incubator server dependencies are not installed. "
            "Install them with 'uv sync --extra incubator' or 'pip install spechatch[incubator]'.",
            file=sys.stderr,
        )
        return 1

    try:
        if not args.reload and hasattr(uvicorn, "Server") and hasattr(uvicorn, "Config"):
            server = _build_incubator_server(
                host=args.host,
                port=args.port,
                timeout_graceful_shutdown=2,
            )
            server.run()
        elif args.reload:
            uvicorn.run(
                "spechatch.incubator.app:create_app",
                factory=True,
                host=args.host,
                port=args.port,
                reload=True,
                timeout_graceful_shutdown=2,
            )
        else:
            uvicorn.run(
                "spechatch.incubator.app:create_app",
                factory=True,
                host=args.host,
                port=args.port,
                reload=args.reload,
            )
    except KeyboardInterrupt:
        return 0
    return 0


def _cmd_admin(args: argparse.Namespace) -> int:
    if args.subcommand not in ("init", "reset-password", "transfer-superuser"):
        print(
            "Error: specify 'init', 'reset-password', or 'transfer-superuser' after 'spechatch admin'.",
            file=sys.stderr,
        )
        return 1

    try:
        from datetime import UTC, datetime

        from sqlmodel import Session, select

        from spechatch.incubator.crypto import generate_api_key, hash_password, new_id
        from spechatch.incubator.database import get_db_engine, run_migrations
        from spechatch.incubator.dependencies import record_auth_audit_event
        from spechatch.incubator.models import ApiKey, User
        from spechatch.incubator.permissions import ROLE_MEMBER, ROLE_SUPERUSER
    except ImportError:
        print(
            "Error: incubator server dependencies are not installed. "
            "Install them with 'uv sync --extra incubator' or 'pip install spechatch[incubator]'.",
            file=sys.stderr,
        )
        return 1

    settings = get_settings()
    if args.subcommand == "init" and settings.database_url is None:
        print(
            "Note: SPECHATCH_DATABASE_URL is unset — using local SQLite file './spechatch.db' "
            "in the current directory. When sharing one local Incubator across multiple projects, "
            "set SPECHATCH_DATABASE_URL globally (e.g. sqlite:////absolute/path/to/spechatch.db) "
            "and reuse one API key.",
            file=sys.stderr,
        )
    run_migrations("head", database_url=settings.effective_database_url)
    engine = get_db_engine(settings.effective_database_url)

    def _prompt_password() -> str | None:
        pw = getpass.getpass("Password (min 8 chars): ")
        if len(pw) < 8:
            print("Error: Password must be at least 8 characters long.", file=sys.stderr)
            return None
        confirm = getpass.getpass("Confirm password: ")
        if pw != confirm:
            print("Error: Passwords do not match.", file=sys.stderr)
            return None
        return pw

    def _revoke_user_keys(session: Session, target_user_id: str, now: datetime) -> int:
        keys = session.exec(
            select(ApiKey).where(ApiKey.user_id == target_user_id, ApiKey.revoked_at == None)  # noqa: E711
        ).all()
        for k in keys:
            k.revoked_at = now
            session.add(k)
        return len(keys)

    with Session(engine) as session:
        now = datetime.now(UTC)

        if args.subcommand == "init":
            existing_super = session.exec(select(User).where(User.role == ROLE_SUPERUSER)).first()
            if existing_super is not None:
                print(
                    f"Error: A superuser ('{existing_super.username}') already exists in this database. "
                    "Use 'spechatch admin reset-password' or 'spechatch admin transfer-superuser' for recovery.",
                    file=sys.stderr,
                )
                return 1

            username = (args.username or "").strip()
            if not username:
                entered = input("Superuser username [admin]: ").strip()
                username = entered or "admin"

            if session.exec(select(User).where(User.username == username)).first() is not None:
                print(f"Error: User '{username}' already exists.", file=sys.stderr)
                return 1

            full_name = (args.full_name or "").strip()
            if not full_name:
                entered_name = input(f"Full name [{username}]: ").strip()
                full_name = entered_name or username

            password = _prompt_password()
            if password is None:
                return 1

            user_id = new_id("usr")
            user = User(
                id=user_id,
                username=username,
                full_name=full_name,
                role=ROLE_SUPERUSER,
                password_hash=hash_password(password),
                is_active=True,
                created_at=now,
            )
            plaintext, prefix, key_hash = generate_api_key()
            api_key = ApiKey(
                id=new_id("key"),
                user_id=user_id,
                name=args.key_name,
                key_prefix=prefix,
                key_hash=key_hash,
                actor_type="human",
                created_at=now,
            )
            session.add(user)
            session.add(api_key)
            session.commit()
            record_auth_audit_event(
                session,
                actor_id="cli:admin",
                actor_role=ROLE_SUPERUSER,
                auth_method="db_cli",
                action="admin.init",
                resource=f"user:{username}",
                ip="127.0.0.1",
                status_code=201,
            )

            print(f"Created superuser '{username}' (id={user_id})")
            print(f"API key (save now — shown ONCE): {plaintext}")
            print("Tip: store it with 'spechatch secret put API_KEY'")
            return 0

        if args.subcommand == "reset-password":
            target = session.exec(select(User).where(User.username == args.username)).first()
            if target is None:
                print(f"Error: User '{args.username}' not found.", file=sys.stderr)
                return 1

            password = _prompt_password()
            if password is None:
                return 1

            target.password_hash = hash_password(password)
            session.add(target)

            new_plaintext: str | None = None
            revoked_count = 0
            if args.rotate_key:
                revoked_count = _revoke_user_keys(session, target.id, now)
                new_plaintext, prefix, key_hash = generate_api_key()
                session.add(
                    ApiKey(
                        id=new_id("key"),
                        user_id=target.id,
                        name=args.key_name,
                        key_prefix=prefix,
                        key_hash=key_hash,
                        actor_type="human",
                        created_at=now,
                    )
                )

            session.commit()
            record_auth_audit_event(
                session,
                actor_id="cli:admin",
                actor_role=ROLE_SUPERUSER,
                auth_method="db_cli",
                action="admin.reset_password",
                resource=f"user:{target.username}",
                ip="127.0.0.1",
                status_code=200,
            )
            print(f"Updated password for '{target.username}'.")
            if new_plaintext is not None:
                print(f"Revoked {revoked_count} previous API key(s).")
                print(f"New API key (save now — shown ONCE): {new_plaintext}")
            return 0

        # transfer-superuser
        old_user = session.exec(select(User).where(User.username == args.from_user)).first()
        if old_user is None or old_user.role != ROLE_SUPERUSER:
            print(f"Error: Active superuser '{args.from_user}' not found.", file=sys.stderr)
            return 1
        if args.from_user == args.to_user:
            print("Error: --from and --to must be different users.", file=sys.stderr)
            return 1

        revoked_old = _revoke_user_keys(session, old_user.id, now)
        old_user.role = ROLE_MEMBER
        old_user.is_active = False
        session.add(old_user)

        new_user = session.exec(select(User).where(User.username == args.to_user)).first()
        if new_user is None:
            password = _prompt_password()
            if password is None:
                return 1
            new_user_id = new_id("usr")
            new_user = User(
                id=new_user_id,
                username=args.to_user,
                full_name=(args.full_name or args.to_user).strip(),
                role=ROLE_SUPERUSER,
                password_hash=hash_password(password),
                is_active=True,
                created_at=now,
            )
            session.add(new_user)
        else:
            new_user_id = new_user.id
            new_user.role = ROLE_SUPERUSER
            new_user.is_active = True
            session.add(new_user)

        plaintext, prefix, key_hash = generate_api_key()
        session.add(
            ApiKey(
                id=new_id("key"),
                user_id=new_user_id,
                name=args.key_name,
                key_prefix=prefix,
                key_hash=key_hash,
                actor_type="human",
                created_at=now,
            )
        )
        session.commit()
        record_auth_audit_event(
            session,
            actor_id="cli:admin",
            actor_role=ROLE_SUPERUSER,
            auth_method="db_cli",
            action="admin.transfer_superuser",
            resource=f"user:{args.from_user}->{args.to_user}",
            ip="127.0.0.1",
            status_code=200,
        )

    print(
        f"Transferred superuser from '{args.from_user}' (deactivated, {revoked_old} key(s) revoked) "
        f"to '{args.to_user}'."
    )
    print(f"New API key for '{args.to_user}' (save now — shown ONCE): {plaintext}")
    return 0


def _cmd_approve(args: argparse.Namespace, cwd: Path, *, global_env: Path | None = None) -> int:
    config_path = _resolve_config_path(args.config, cwd)
    try:
        config = load_project_config(config_path)
    except ConfigError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1

    spec_ids = _expand_spec_ids(args.spec_id)
    if not spec_ids:
        print("Error: Provide at least one spec ID.", file=sys.stderr)
        return 1

    specs, _ = discover_specs(config, cwd)
    by_id = {s.id: s for s in specs}
    const_hash = compute_constitution_hash(config, cwd)
    client = IncubatorClient.from_project(config, cwd=cwd, global_env=global_env)

    rc = 0
    for sid in spec_ids:
        matched = by_id.get(sid)
        content_hash = matched.content_hash if matched else None
        try:
            res = client.approve_spec(
                config.project,
                sid,
                phase=args.phase,
                content_hash=content_hash,
                constitution_hash=const_hash,
                comment=args.comment,
            )
        except IncubatorClientError as exc:
            print(f"Error: {exc}", file=sys.stderr)
            rc = 1
            continue

        print(
            f"Approved {res['spec_id']} phase '{res['phase']}' "
            f"by {res['actor_username']} ({res['actor_type']})"
        )
    return rc


def _cmd_revise(args: argparse.Namespace, cwd: Path, *, global_env: Path | None = None) -> int:
    config_path = _resolve_config_path(args.config, cwd)
    try:
        config = load_project_config(config_path)
    except ConfigError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1

    client = IncubatorClient.from_project(config, cwd=cwd, global_env=global_env)
    try:
        res = client.revise_spec(
            config.project,
            args.spec_id,
            summary=args.summary,
            added=list(args.added or []),
            modified=list(args.modified or []),
            removed=list(args.removed or []),
        )
    except IncubatorClientError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1

    specs, _ = discover_specs(config, cwd)
    matched = next((s for s in specs if s.id == args.spec_id), None)
    if matched is not None and not args.no_local_delta:
        append_revision_delta(
            matched,
            rev=int(res["rev"]),
            summary=args.summary,
            added=list(args.added or []),
            modified=list(args.modified or []),
            removed=list(args.removed or []),
        )

    print(f"Revised {res['spec_id']} -> rev {res['rev']}: {res['summary']}")
    return 0


def _cmd_claim(args: argparse.Namespace, cwd: Path, *, global_env: Path | None = None) -> int:
    config_path = _resolve_config_path(args.config, cwd)
    try:
        config = load_project_config(config_path)
    except ConfigError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1

    spec_ids = _expand_spec_ids(args.spec_id)
    if not spec_ids:
        print("Error: Provide at least one spec ID.", file=sys.stderr)
        return 1

    client = IncubatorClient.from_project(config, cwd=cwd, global_env=global_env)
    rc = 0
    for sid in spec_ids:
        try:
            if args.release:
                res = client.release_claim(config.project, sid)
                print(f"Released lease on {res['spec_id']}")
            else:
                res = client.claim_spec(
                    config.project,
                    sid,
                    ttl_seconds=args.ttl,
                    force=args.force,
                )
                print(
                    f"Claimed {res['spec_id']} as {res['claimed_by']} "
                    f"(expires {res['lease_expires_at']})"
                )
        except IncubatorClientError as exc:
            print(f"Error: {exc}", file=sys.stderr)
            rc = 1
    return rc


def _cmd_epic(args: argparse.Namespace, cwd: Path, *, global_env: Path | None = None) -> int:
    if args.subcommand not in ("status", "next"):
        print("Error: specify 'status' or 'next' after 'spechatch epic'.", file=sys.stderr)
        return 1

    config_path = _resolve_config_path(args.config, cwd)
    try:
        config = load_project_config(config_path)
    except ConfigError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1

    settings = load_settings(cwd=cwd, global_env=global_env)
    use_remote, is_auto = _resolve_cli_remote(args, settings)
    res: dict[str, Any] | None = None
    is_local = False

    if use_remote:
        client = IncubatorClient.from_project(config, cwd=cwd, global_env=global_env)
        try:
            if args.subcommand == "status":
                res = client.get_epic_progress(config.project, args.epic_id)
            else:
                res = client.get_epic_next(config.project, args.epic_id)
        except IncubatorClientError as exc:
            if not is_auto:
                print(f"Error: {exc}", file=sys.stderr)
                return 1
            print(
                f"Warning: Incubator unreachable ({exc}); falling back to local disk.",
                file=sys.stderr,
            )

    if res is None:
        is_local = True
        try:
            if args.subcommand == "status":
                res, _ = compute_local_epic_progress(config, cwd, args.epic_id)
            else:
                res = compute_local_epic_next(config, cwd, args.epic_id)
        except LocalEpicError as exc:
            print(f"Error: {exc}", file=sys.stderr)
            return 1

    if args.subcommand == "status":
        suffix = " [local]" if is_local else ""
        print(
            f"{res['epic_id']} — {res['title']} "
            f"({res['done']}/{res['total']} done · {res['active']} active · "
            f"{res['ready']} ready · {res['blocked']} blocked · derived={res['derived_status']})"
            f"{suffix}"
        )
        return 0

    ready = res.get("ready", [])
    if not ready:
        if is_local:
            print(
                f"No unblocked child specs ready for {args.epic_id} "
                "(local; soft leases require Incubator)."
            )
        else:
            print(f"No unblocked, unleased child specs ready for {args.epic_id}.")
        return 0
    for item in ready:
        print(f"{item['spec_id']} ({item['kind']}, status={item['status']}): {item['title']}")
    if is_local:
        print("(local disk — multi-agent soft leases require Incubator)")
    return 0


def _cmd_context(args: argparse.Namespace, cwd: Path, *, global_env: Path | None = None) -> int:
    config_path = _resolve_config_path(args.config, cwd)
    try:
        config = load_project_config(config_path)
    except ConfigError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1

    client = IncubatorClient.from_project(config, cwd=cwd, global_env=global_env)
    try:
        res = client.get_context(config.project, spec_id=args.spec_id)
    except IncubatorClientError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1

    const_path = cwd / config.paths.constitution_file
    if const_path.is_file():
        res["local_constitution_file"] = str(config.paths.constitution_file)
        res["local_constitution_hash"] = compute_constitution_hash(config, cwd)

    if args.as_json:
        print(json.dumps(res, indent=2))
        return 0

    print(f"Project: {res['project_slug']} ({res['project_name']})")
    print(f"Active specs: {len(res['active_specs'])} | Active leases: {len(res['active_leases'])}")
    for item in res["active_specs"]:
        lease_note = f" [claimed by {item['claimed_by']}]" if item.get("claimed_by") else ""
        print(f"  - {item['spec_id']} ({item['status']}): {item['title']}{lease_note}")
    if res.get("parent_epic"):
        ep = res["parent_epic"]
        print(f"Parent Epic: {ep['epic_id']} ({ep['done']}/{ep['total']} done)")
    return 0


def _cmd_sync(args: argparse.Namespace, cwd: Path, *, global_env: Path | None = None) -> int:
    config_path = _resolve_config_path(args.config, cwd)
    try:
        config = load_project_config(config_path)
    except ConfigError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1

    specs, _ = discover_specs(config, cwd)
    drafts = [s for s in specs if s.id.startswith("DRAFT-")]
    if not drafts:
        print("No offline DRAFT specs found to reconcile.")
        return 0

    client = IncubatorClient.from_project(config, cwd=cwd, global_env=global_env)
    const_hash = compute_constitution_hash(config, cwd)
    reconciled = 0

    for draft in drafts:
        eff_name, ctr_cfg = _resolve_effective_counter(config, draft.kind)
        current_specs, _ = discover_specs(config, cwd)
        local_floor = next_local_counter_value(config, draft.kind, current_specs)
        idem_key = f"sync:{config.project}:{draft.id}"
        try:
            with cli_spinner(
                f"Allocating Incubator ID for {draft.id}...",
                cwd=cwd,
                global_env=global_env,
            ):
                alloc = client.allocate_id(
                    config.project,
                    counter_name=eff_name,
                    prefix=ctr_cfg.prefix or "",
                    start=local_floor,
                    pad=ctr_cfg.pad if ctr_cfg.pad is not None else 6,
                    step=ctr_cfg.step if ctr_cfg.step is not None else 1,
                    idempotency_key=idem_key,
                )
        except IncubatorClientError as exc:
            print(f"Error allocating ID for {draft.id}: {exc}", file=sys.stderr)
            return 1

        new_id = str(alloc["id"])
        all_current, _ = discover_specs(config, cwd)
        try:
            updated_rec, new_path = rewrite_spec_id_on_disk(draft, new_id, all_specs=all_current)
        except SpecError as exc:
            print(f"Error rewriting {draft.id}: {exc}", file=sys.stderr)
            return 1

        try:
            client.upsert_roadmap(
                config.project,
                spec=updated_rec,
                constitution_hash=const_hash,
            )
        except IncubatorClientError as exc:
            print(
                f"Warning: reconciled {draft.id} -> {new_id} locally but roadmap upsert failed: {exc}",
                file=sys.stderr,
            )

        reconciled += 1
        print(f"Reconciled {draft.id} -> {new_id} ({new_path.relative_to(cwd)})")

    sync_roadmap(config, cwd)
    all_decs = collect_decisions(all_current, status="all", config=config, cwd=cwd)
    if all_decs:
        try:
            d_res = _sync_decisions_to_incubator(client, config, cwd, all_current)
            print(
                f"Synced {len(all_decs)} decision(s) to Incubator "
                f"({d_res.get('created', 0)} created, {d_res.get('updated', 0)} updated, "
                f"{d_res.get('unchanged', 0)} unchanged)."
            )
        except IncubatorClientError as exc:
            print(f"Warning: decision sync skipped ({exc}).", file=sys.stderr)
    print(f"Reconciled {reconciled} offline draft(s) and synced {config.paths.roadmap_file}.")
    return 0


def _cmd_test_ingest(
    args: argparse.Namespace,
    cwd: Path,
    *,
    global_env: Path | None = None,
) -> int:
    config_path = _resolve_config_path(args.config, cwd)
    try:
        config = load_project_config(config_path)
    except ConfigError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1

    raw_patterns: list[str] = list(args.junit or [])
    if not raw_patterns:
        print("Error: specify at least one --junit <path_or_glob> file to ingest.", file=sys.stderr)
        return 1

    xml_paths: list[Path] = []
    for pattern in raw_patterns:
        p = Path(pattern)
        if p.is_absolute():
            matched = [Path(m) for m in sorted(glob.glob(pattern, recursive=True))]
        else:
            matched = [Path(m) for m in sorted(glob.glob(str(cwd / pattern), recursive=True))]
        xml_paths.extend(m for m in matched if m.is_file())

    if not xml_paths:
        print(f"Error: no JUnit XML files matched: {', '.join(raw_patterns)}", file=sys.stderr)
        return 1

    try:
        cases = parse_junit_files(xml_paths)
    except JUnitParseError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1

    specs, _ = discover_specs(config, cwd)
    attributions = attribute_cases_to_specs(cases, specs)
    active_lessons, _ = collect_lessons(config, cwd, status="active")
    lesson_matches = match_failed_cases_to_lessons(cases, active_lessons)
    lessons_by_test: dict[str, list[LessonMatch]] = {}
    for lm in lesson_matches:
        for tid in lm.matched_tests:
            lessons_by_test.setdefault(tid, []).append(lm)

    regressed = [a for a in attributions if a.failed_count > 0]
    printed_tests: set[str] = set()
    for item in attributions:
        label = "REGRESSED" if item.failed_count > 0 else "HEALTHY"
        print(
            f"[{label}] {item.spec_id}: {item.executed_count} executed, {item.failed_count} failed"
        )
        for test_id in item.failed_tests:
            printed_tests.add(test_id)
            print(f"  - {test_id}")
            for lm in lessons_by_test.get(test_id, []):
                print(
                    f"    -> Matched Lesson {lm.lesson_id} [{lm.severity}]: {lm.title} "
                    f"— see {lm.file_path}"
                )

    unattributed_matches = [
        lm for lm in lesson_matches if any(tid not in printed_tests for tid in lm.matched_tests)
    ]
    if unattributed_matches:
        print("Matched Lessons (failed tests):")
        for lm in unattributed_matches:
            tests_str = ", ".join(lm.matched_tests)
            print(
                f"  -> {lm.lesson_id} [{lm.severity}]: {lm.title} "
                f"(tests: {tests_str}) — see {lm.file_path}"
            )

    settings = load_settings(cwd=cwd, global_env=global_env)
    use_remote, is_auto = _resolve_cli_remote(args, settings)
    if use_remote:
        client = IncubatorClient.from_project(config, cwd=cwd, global_env=global_env)
        try:
            res = client.ingest_tests(
                config.project,
                commit_sha=args.commit,
                branch=args.branch,
                results=[a.model_dump() for a in attributions],
            )
            print(
                f"Ingested {res['specs_updated']} spec(s) to incubator "
                f"({len(res['regressed_spec_ids'])} regressed, {len(res['healthy_spec_ids'])} healthy)."
            )
        except IncubatorClientError as exc:
            if is_auto:
                print(f"Warning: auto-sync skipped test ingest ({exc}).", file=sys.stderr)
            else:
                print(f"Error: {exc}", file=sys.stderr)
                return 1

    print(
        f"Attributed {len(cases)} test case(s) across {len(attributions)} spec(s): "
        f"{len(regressed)} regressed."
    )
    return 1 if regressed else 0


def _cmd_test_run(
    args: argparse.Namespace,
    cwd: Path,
    *,
    global_env: Path | None = None,
) -> int:
    config_path = _resolve_config_path(args.config, cwd)
    try:
        config = load_project_config(config_path)
    except ConfigError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1

    settings = load_settings(cwd=cwd, global_env=global_env)
    use_remote, is_auto = _resolve_cli_remote(args, settings)
    auto_commit, auto_branch = detect_git_commit_and_branch(cwd)
    commit_sha = args.commit or auto_commit
    branch = args.branch or auto_branch
    runner_filter = getattr(args, "runner", None)

    active_run_id: str | None = None
    remote_client: IncubatorClient | None = None
    if use_remote:
        remote_client = IncubatorClient.from_project(config, cwd=cwd, global_env=global_env)
        try:
            started = remote_client.start_test_run(
                config.project,
                runner=runner_filter or (", ".join(sorted(config.tests.runners)) or "tests"),
                branch=branch,
                commit_sha=commit_sha,
            )
            rid = started.get("run_id")
            if isinstance(rid, str) and rid:
                active_run_id = rid
        except IncubatorClientError:
            active_run_id = None

    ingested_ok = False
    try:
        try:
            with cli_spinner("Running configured test runners...", cwd=cwd, global_env=global_env):
                cases, runner_errors, any_failed = run_configured_runners(
                    config, cwd, runner_filter=runner_filter
                )
        except JUnitParseError as exc:
            print(f"Error: {exc}", file=sys.stderr)
            return 1

        for err in runner_errors:
            print(f"Error: {err}", file=sys.stderr)

        specs, _ = discover_specs(config, cwd)
        attributions = attribute_cases_to_specs(cases, specs)
        active_lessons, _ = collect_lessons(config, cwd, status="active")
        lesson_matches = match_failed_cases_to_lessons(cases, active_lessons)
        lessons_by_test: dict[str, list[LessonMatch]] = {}
        for lm in lesson_matches:
            for tid in lm.matched_tests:
                lessons_by_test.setdefault(tid, []).append(lm)

        regressed = [a for a in attributions if a.failed_count > 0]
        printed_tests: set[str] = set()

        for item in attributions:
            label = "REGRESSED" if item.failed_count > 0 else "HEALTHY"
            print(
                f"[{label}] {item.spec_id}: {item.executed_count} executed, {item.failed_count} failed"
            )
            for test_id in item.failed_tests:
                printed_tests.add(test_id)
                print(f"  - {test_id}")
                for lm in lessons_by_test.get(test_id, []):
                    print(
                        f"    -> Matched Lesson {lm.lesson_id} [{lm.severity}]: {lm.title} "
                        f"— see {lm.file_path}"
                    )

        unattributed_matches = [
            lm for lm in lesson_matches if any(tid not in printed_tests for tid in lm.matched_tests)
        ]
        if unattributed_matches:
            print("Matched Lessons (failed tests):")
            for lm in unattributed_matches:
                tests_str = ", ".join(lm.matched_tests)
                print(
                    f"  -> {lm.lesson_id} [{lm.severity}]: {lm.title} "
                    f"(tests: {tests_str}) — see {lm.file_path}"
                )

        if use_remote and attributions and remote_client is not None:
            try:
                res = remote_client.ingest_tests(
                    config.project,
                    commit_sha=commit_sha,
                    branch=branch,
                    run_id=active_run_id,
                    results=[a.model_dump() for a in attributions],
                )
                ingested_ok = True
                print(
                    f"Ingested {res['specs_updated']} spec(s) to incubator "
                    f"({len(res['regressed_spec_ids'])} regressed, {len(res['healthy_spec_ids'])} healthy)."
                )
            except IncubatorClientError as exc:
                if is_auto:
                    print(f"Warning: auto-sync skipped test ingest ({exc}).", file=sys.stderr)
                else:
                    print(f"Error: {exc}", file=sys.stderr)
                    return 1
    finally:
        if active_run_id and not ingested_ok and remote_client is not None:
            try:
                remote_client.finish_test_run(config.project, run_id=active_run_id)
            except IncubatorClientError:
                pass

    print(
        f"Ran tests: {len(cases)} case(s) across {len(attributions)} spec(s): "
        f"{len(regressed)} regressed."
    )
    return 1 if (any_failed or runner_errors or regressed) else 0


def _cmd_test(args: argparse.Namespace, cwd: Path, *, global_env: Path | None = None) -> int:
    if args.spec_id == "run":
        return _cmd_test_run(args, cwd, global_env=global_env)
    if args.spec_id == "ingest" or args.junit:
        return _cmd_test_ingest(args, cwd, global_env=global_env)

    config_path = _resolve_config_path(args.config, cwd)
    try:
        config = load_project_config(config_path)
    except ConfigError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1

    try:
        with cli_spinner(
            "Running linked spec tests...",
            cwd=cwd,
            global_env=global_env,
            enabled=bool(args.run_linked),
        ):
            results = validate_specs(
                config,
                cwd,
                spec_id=args.spec_id,
                run_linked=args.run_linked,
            )
    except SpecError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1

    if not results:
        print(f"No specs found under '{config.paths.specs_dir}'.")
        return 0

    failed_count = 0
    for res in results:
        label = "PASS" if res.passed else "FAIL"
        print(f"[{label}] {res.spec_id} ({res.kind}, status={res.status})")
        for issue in res.issues:
            print(f"  - [{issue.code}] {issue.message}")
        if not res.passed:
            failed_count += 1

    print(
        f"Checked {len(results)} spec(s): {len(results) - failed_count} passed, {failed_count} failed (mode={config.mode})."
    )
    return 1 if failed_count > 0 else 0


def _cmd_status(args: argparse.Namespace, cwd: Path, *, global_env: Path | None = None) -> int:
    config_path = _resolve_config_path(args.config, cwd)
    try:
        config = load_project_config(config_path)
    except ConfigError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1

    try:
        active_locale = _resolve_active_locale(
            args, cwd, project_locale=config.locale, global_env=global_env
        )
    except LocaleError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1

    settings = load_settings(cwd=cwd, global_env=global_env)
    use_remote, is_auto = _resolve_cli_remote(args, settings)

    remote_context: dict[str, Any] | None = None
    remote_warning: str | None = None
    if use_remote:
        client = IncubatorClient.from_project(config, cwd=cwd, global_env=global_env)
        try:
            with cli_spinner(
                f"Fetching live Incubator status from {settings.url}...",
                cwd=cwd,
                global_env=global_env,
            ):
                remote_context = client.get_context(config.project)
        except IncubatorClientError as exc:
            if is_auto:
                remote_warning = str(exc)
                print(
                    f"Warning: auto-sync skipped remote status ({exc}).",
                    file=sys.stderr,
                )
            else:
                print(f"Error fetching Incubator status: {exc}", file=sys.stderr)
                return 1

    snapshot = build_status_snapshot(
        config,
        cwd,
        epic_id=args.epic,
        recent=max(0, int(args.recent)),
        remote_context=remote_context,
        remote_url=settings.url if use_remote else None,
        remote_warning=remote_warning,
        locale=active_locale,
    )

    if args.as_json:
        print(snapshot.model_dump_json(indent=2))
        return 0

    color = should_use_color(no_color=bool(args.no_color))
    unicode_ui = should_use_unicode()
    if args.board:
        rendered = render_status_board(snapshot, color=color, unicode_ui=unicode_ui)
    elif args.graph:
        rendered = render_status_graph(snapshot, color=color, unicode_ui=unicode_ui)
    else:
        rendered = render_status_cockpit(snapshot, color=color, unicode_ui=unicode_ui)
    print(rendered, end="")

    # Passive stderr update nudge: interactive non-local non-CI TTY only (000141)
    if (
        not getattr(args, "local_only", False)
        and not settings.no_update_check
        and not os.environ.get("CI")
        and getattr(sys.stdout, "isatty", lambda: False)()
    ):
        from spechatch.version_check import check_for_update, format_cli_update_nudge

        upd = check_for_update(
            allow_network=True,
            timeout=1.0,
            no_update_check=settings.no_update_check,
        )
        nudge = format_cli_update_nudge(upd)
        if nudge:
            print(nudge, file=sys.stderr)
    return 0


def _sync_decisions_to_incubator(
    client: IncubatorClient,
    config: ProjectConfig,
    cwd: Path,
    specs: list[SpecRecord],
) -> dict[str, Any]:
    """Push all local decisions (standalone + inline) to the Incubator ledger."""
    entries = collect_decisions(specs, status="all", config=config, cwd=cwd)
    prefix, _, pad, step = config.resolve_decision_counter()
    payload = [
        {
            "decision_id": e.id,
            "status": e.status,
            "choice": e.choice,
            "rejected": list(e.rejected),
            "reason": e.reason,
            "scope": list(e.scope),
            "specs": list(e.specs),
            "version": e.version,
            "authors": list(e.authors),
            "superseded_by": e.superseded_by,
            "source": e.source,
            "file_path": e.file_path,
        }
        for e in entries
    ]
    return client.sync_decisions(
        config.project,
        decisions=payload,
        prefix=prefix,
        pad=pad,
        step=step,
    )


def _cmd_revalidate(args: argparse.Namespace, cwd: Path) -> int:
    config_path = _resolve_config_path(args.config, cwd)
    try:
        config = load_project_config(config_path)
    except ConfigError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1

    specs, _ = discover_specs(config, cwd)
    target_ids: list[str] = list(args.spec_ids or [])
    if args.all_stale:
        stale_map = compute_upstream_invalidation(specs, depth=config.verify.invalidation_depth)
        for sid in stale_map:
            if sid not in target_ids:
                target_ids.append(sid)

    if not target_ids:
        if args.as_json:
            print(json.dumps({"revalidated": []}, indent=2))
        else:
            print("No stale specs to revalidate.")
        return 0

    revalidated: list[dict[str, Any]] = []
    for sid in target_ids:
        try:
            updated_spec, hashes = revalidate_spec(config, cwd, sid)
        except SpecError as exc:
            print(f"Error: {exc}", file=sys.stderr)
            return 1
        revalidated.append({"spec_id": updated_spec.id, "upstream_hashes": hashes})

    sync_roadmap(config, cwd, dry_run=False)
    if args.as_json:
        print(json.dumps({"revalidated": revalidated}, indent=2))
        return 0
    for item in revalidated:
        count = len(item["upstream_hashes"])
        print(f"Revalidated {item['spec_id']} ({count} upstream hash(es) refreshed).")
    return 0


def _lesson_to_sync_payload(entry: LessonEntry) -> dict[str, Any]:
    return {
        "lesson_id": entry.id,
        "title": entry.title,
        "status": entry.status,
        "severity": entry.severity,
        "source_spec": entry.source_spec,
        "scope": list(entry.scope),
        "tags": list(entry.tags),
        "error_signature": entry.error_signature,
        "promoted_to": entry.promoted_to,
        "version": entry.version,
        "authors": list(entry.authors),
        "file_path": entry.file_path,
    }


def _maybe_sync_lesson_remote(
    args: argparse.Namespace,
    config: ProjectConfig,
    cwd: Path,
    entry: LessonEntry,
    *,
    global_env: Path | None = None,
) -> bool:
    settings = load_settings(cwd=cwd, global_env=global_env)
    use_remote, is_auto = _resolve_cli_remote(args, settings)
    if not use_remote:
        return False
    try:
        client = IncubatorClient.from_project(config, cwd=cwd, global_env=global_env)
        client.upsert_lesson(
            config.project,
            entry.id,
            lesson=_lesson_to_sync_payload(entry),
        )
        return True
    except IncubatorClientError as exc:
        if is_auto:
            print(f"Warning: auto-sync skipped lesson upsert ({exc}).", file=sys.stderr)
            return False
        print(f"Error syncing lesson to incubator: {exc}", file=sys.stderr)
        raise


def _cmd_lessons(args: argparse.Namespace, cwd: Path, *, global_env: Path | None = None) -> int:
    config_path = _resolve_config_path(args.config, cwd)
    try:
        config = load_project_config(config_path)
    except ConfigError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1

    try:
        active_locale = _resolve_active_locale(
            args, cwd, project_locale=config.locale, global_env=global_env
        )
    except LocaleError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1

    sub = args.subcommand

    if sub == "list":
        entries, errors = collect_lessons(
            config,
            cwd,
            status=args.status,
            severity=args.severity,
            tag=args.tag,
            path_filter=args.path,
        )
        if args.as_json:
            print(
                json.dumps(
                    {
                        "lessons": [e.model_dump(mode="json") for e in entries],
                        "parse_errors": errors,
                    },
                    indent=2,
                )
            )
            return 0
        if not entries:
            print("No matching lessons found.")
            return 0
        for entry in entries:
            scope_str = ", ".join(entry.scope) if entry.scope else "repo-wide"
            src = f" ({entry.source_spec})" if entry.source_spec else ""
            promo = f" -> promoted to {entry.promoted_to}" if entry.promoted_to else ""
            print(
                f"{entry.id} [{entry.status}/{entry.severity}] {entry.title}{src}{promo} "
                f"(scope: {scope_str})"
            )
        return 0

    if sub == "show":
        try:
            entry = get_lesson(args.lesson_id, config, cwd)
        except LessonError as exc:
            print(f"Error: {exc}", file=sys.stderr)
            return 1
        if args.as_json:
            print(json.dumps(entry.model_dump(mode="json"), indent=2))
            return 0
        print(f"{entry.id} — {entry.title}")
        print(f"Status: {entry.status} | Severity: {entry.severity} | File: {entry.file_path}")
        if entry.source_spec:
            print(f"Source Spec: {entry.source_spec}")
        if entry.scope:
            print(f"Scope: {', '.join(entry.scope)}")
        if entry.tags:
            print(f"Tags: {', '.join(entry.tags)}")
        if entry.error_signature:
            print(f"Error Signature: {entry.error_signature}")
        if entry.promoted_to:
            print(f"Promoted To: {entry.promoted_to}")
        print()
        print(entry.body.strip())
        return 0

    if sub == "add":
        authors: list[str] = []
        if args.author:
            authors = [args.author.strip()]
        else:
            settings = load_settings(cwd=cwd, global_env=global_env)
            if settings.author:
                authors = [settings.author]
        try:
            entry, path = create_lesson(
                config,
                cwd,
                title=args.title,
                severity=args.severity,
                source_spec=args.source_spec,
                scope=args.scope or [],
                tags=args.tag or [],
                error_signature=args.error_signature,
                what_happened=args.what_happened or "",
                root_cause=args.root_cause or "",
                prevention=args.prevention or "",
                verification=args.verification or "",
                authors=authors,
                locale=active_locale,
            )
        except LessonError as exc:
            print(f"Error: {exc}", file=sys.stderr)
            return 1
        try:
            synced = _maybe_sync_lesson_remote(args, config, cwd, entry, global_env=global_env)
        except IncubatorClientError:
            return 1
        if args.as_json:
            payload = entry.model_dump(mode="json")
            payload["synced_remote"] = synced
            print(json.dumps(payload, indent=2))
            return 0
        print(f"Created lesson {entry.id}: {path.relative_to(cwd.resolve()).as_posix()}")
        return 0

    if sub == "retire":
        try:
            entry = retire_lesson(args.lesson_id, config, cwd, reason=args.reason)
        except LessonError as exc:
            print(f"Error: {exc}", file=sys.stderr)
            return 1
        try:
            synced = _maybe_sync_lesson_remote(args, config, cwd, entry, global_env=global_env)
        except IncubatorClientError:
            return 1
        if args.as_json:
            payload = entry.model_dump(mode="json")
            payload["synced_remote"] = synced
            print(json.dumps(payload, indent=2))
            return 0
        print(f"Retired lesson {entry.id} ({entry.file_path}).")
        return 0

    if sub == "promote":

        def _confirm(prompt: str) -> bool:
            if not sys.stdin.isatty():
                return False
            answer = input(f"{prompt} [y/N]: ").strip().lower()
            return answer in {"y", "yes"}

        try:
            entry, target_path = promote_lesson(
                args.lesson_id,
                config,
                cwd,
                to=args.to,
                yes=bool(args.yes),
                interactive_confirm=_confirm,
            )
        except LessonError as exc:
            print(f"Error: {exc}", file=sys.stderr)
            return 1
        try:
            synced = _maybe_sync_lesson_remote(args, config, cwd, entry, global_env=global_env)
        except IncubatorClientError:
            return 1
        rel_target = target_path.resolve().relative_to(cwd.resolve()).as_posix()
        if args.as_json:
            payload = entry.model_dump(mode="json")
            payload["target_path"] = rel_target
            payload["synced_remote"] = synced
            print(json.dumps(payload, indent=2))
            return 0
        print(f"Promoted {entry.id} to {args.to}: {rel_target}")
        return 0

    print("Error: specify a subcommand: add, list, show, retire, or promote.", file=sys.stderr)
    return 1


def _cmd_decisions(args: argparse.Namespace, cwd: Path, *, global_env: Path | None = None) -> int:
    config_path = _resolve_config_path(args.config, cwd)
    try:
        config = load_project_config(config_path)
    except ConfigError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1

    try:
        active_locale = _resolve_active_locale(
            args, cwd, project_locale=config.locale, global_env=global_env
        )
    except LocaleError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1

    specs, _ = discover_specs(config, cwd)
    sub = args.subcommand

    if sub == "list":
        try:
            entries = collect_decisions(
                specs,
                status=args.status,
                scope_file=args.file,
                spec_id=args.spec,
                config=config,
                cwd=cwd,
            )
        except DecisionError as exc:
            print(f"Error: {exc}", file=sys.stderr)
            return 1

        if args.as_json:
            print(json.dumps([e.model_dump(mode="json") for e in entries], indent=2))
            return 0

        if not entries:
            print("No matching decisions found.")
            return 0

        for entry in entries:
            sup = f" -> superseded by {entry.superseded_by}" if entry.superseded_by else ""
            ver = f" v{entry.version}" if entry.version else ""
            if entry.specs:
                origin = f"specs: {', '.join(entry.specs)}"
            elif entry.file_path:
                origin = entry.file_path
            else:
                origin = entry.source
            print(f"{entry.id} [{entry.status}{sup}]{ver} ({origin})")
            print(f"  Choice:   {entry.choice}")
            if entry.rejected:
                print(f"  Rejected: {', '.join(entry.rejected)}")
            print(f"  Reason:   {entry.reason}")
            if entry.scope:
                print(f"  Scope:    {', '.join(entry.scope)}")
        return 0

    if sub == "show":
        shown_entry = get_decision_by_id(args.decision_id, specs, config=config, cwd=cwd)
        if shown_entry is None:
            print(f"Error: Decision '{args.decision_id}' not found.", file=sys.stderr)
            return 1
        matched_files = (
            find_matching_repo_files(shown_entry.scope, cwd) if shown_entry.scope else []
        )
        if args.as_json:
            payload = shown_entry.model_dump(mode="json")
            payload["matched_files"] = matched_files
            print(json.dumps(payload, indent=2))
            return 0

        sup = f" -> superseded by {shown_entry.superseded_by}" if shown_entry.superseded_by else ""
        print(f"{shown_entry.id} [{shown_entry.status}{sup}] ({shown_entry.source})")
        if shown_entry.file_path:
            print(f"  File:     {shown_entry.file_path}")
        if shown_entry.version:
            print(f"  Version:  {shown_entry.version}")
        if shown_entry.created:
            print(f"  Created:  {shown_entry.created}")
        if shown_entry.updated:
            print(f"  Updated:  {shown_entry.updated}")
        if shown_entry.authors:
            print(f"  Authors:  {', '.join(shown_entry.authors)}")
        if shown_entry.specs:
            print(f"  Specs:    {', '.join(shown_entry.specs)}")
        print(f"  Choice:   {shown_entry.choice}")
        if shown_entry.rejected:
            print(f"  Rejected: {', '.join(shown_entry.rejected)}")
        print(f"  Reason:   {shown_entry.reason}")
        if shown_entry.scope:
            print(f"  Scope:    {', '.join(shown_entry.scope)}")
            if matched_files:
                print(f"  Matched ({len(matched_files)}):")
                for rel in matched_files[:20]:
                    print(f"    - {rel}")
                if len(matched_files) > 20:
                    print(f"    ... and {len(matched_files) - 20} more")
            else:
                print("  Matched:  0 files (stale scope warning)")
        if shown_entry.body:
            print("")
            print(shown_entry.body)
        return 0

    if sub == "add":
        linked_specs: list[str] = []
        if args.spec_id:
            linked_specs.append(args.spec_id.strip())
        for raw_specs in args.specs or []:
            for tok in raw_specs.split(","):
                cleaned = tok.strip()
                if cleaned:
                    linked_specs.append(cleaned)
        linked_specs = list(dict.fromkeys(linked_specs))

        choice_val: str | None = args.choice
        reason_val: str | None = args.reason
        rejected_val: list[str] = list(args.rejected or [])
        scope_val: list[str] = list(args.scope or [])

        want_interactive = bool(getattr(args, "interactive", False)) or (
            (not choice_val or not reason_val) and sys.stdin.isatty()
        )
        if want_interactive:
            try:
                wiz = run_decision_wizard(
                    cwd,
                    specs,
                    initial_choice=choice_val,
                    initial_reason=reason_val,
                    initial_rejected=rejected_val,
                    initial_specs=linked_specs,
                    initial_scope=scope_val,
                    enable_readline=sys.stdin.isatty(),
                )
            except (KeyboardInterrupt, EOFError):
                print("\nCancelled.", file=sys.stderr)
                return 1
            if not wiz.confirmed:
                print("Cancelled.")
                return 0
            choice_val = wiz.choice
            reason_val = wiz.reason
            rejected_val = wiz.rejected
            linked_specs = wiz.specs
            scope_val = wiz.scope

        if not choice_val or not reason_val:
            print(
                "Error: --choice and --reason are required in non-interactive mode "
                "(or pass -i / --interactive in a terminal).",
                file=sys.stderr,
            )
            return 1

        if args.inline:
            if not args.spec_id:
                print(
                    "Error: --inline requires a positional SPEC_ID (e.g. spechatch decisions add 000070 --inline ...).",
                    file=sys.stderr,
                )
                return 1
            settings = load_settings(cwd=cwd, global_env=global_env)
            use_remote, is_auto = _resolve_cli_remote(args, settings)
            allocated_id = args.decision_id
            if use_remote and not allocated_id:
                prefix, start, pad, step = config.resolve_decision_counter()
                existing_all = collect_decisions(specs, status="all", config=config, cwd=cwd)
                local_floor = max(
                    (
                        int(e.id[len(prefix) :])
                        for e in existing_all
                        if e.id.startswith(prefix) and e.id[len(prefix) :].isdigit()
                    ),
                    default=0,
                )
                try:
                    client = IncubatorClient.from_project(config, cwd=cwd, global_env=global_env)
                    alloc = client.allocate_decision_id(
                        config.project,
                        prefix=prefix,
                        start=start,
                        pad=pad,
                        step=step,
                        local_floor=local_floor,
                    )
                    allocated_id = str(alloc["decision_id"])
                except IncubatorClientError as exc:
                    if is_auto:
                        print(
                            f"Warning: auto-sync skipped remote decision ID allocation ({exc}); using local counter.",
                            file=sys.stderr,
                        )
                    else:
                        print(f"Error allocating remote decision ID: {exc}", file=sys.stderr)
                        return 1
            try:
                created = add_decision_to_spec(
                    specs,
                    spec_id=args.spec_id,
                    choice=choice_val,
                    reason=reason_val,
                    rejected=rejected_val,
                    scope=scope_val,
                    decision_id=allocated_id,
                    config=config,
                    cwd=cwd,
                )
            except DecisionError as exc:
                print(f"Error: {exc}", file=sys.stderr)
                return 1
            if use_remote:
                try:
                    client = IncubatorClient.from_project(config, cwd=cwd, global_env=global_env)
                    refreshed, _ = discover_specs(config, cwd)
                    _sync_decisions_to_incubator(client, config, cwd, refreshed)
                except IncubatorClientError as exc:
                    if is_auto:
                        print(
                            f"Warning: auto-sync skipped remote decision sync ({exc}).",
                            file=sys.stderr,
                        )
                    else:
                        print(f"Error syncing decision to incubator: {exc}", file=sys.stderr)
                        return 1
            if args.as_json:
                print(json.dumps(created.model_dump(mode="json"), indent=2))
                return 0
            print(f"Added decision {created.id} to spec {created.spec_id}: {created.choice}")
            return 0

        settings = load_settings(cwd=cwd, global_env=global_env)
        use_remote, is_auto = _resolve_cli_remote(args, settings)
        authors: list[str] = []
        if args.author:
            authors = [args.author.strip()]
        elif settings.author:
            authors = [settings.author]

        allocated_id = args.decision_id
        if use_remote and not allocated_id:
            prefix, start, pad, step = config.resolve_decision_counter()
            existing_all = collect_decisions(specs, status="all", config=config, cwd=cwd)
            local_floor = max(
                (
                    int(e.id[len(prefix) :])
                    for e in existing_all
                    if e.id.startswith(prefix) and e.id[len(prefix) :].isdigit()
                ),
                default=0,
            )
            try:
                client = IncubatorClient.from_project(config, cwd=cwd, global_env=global_env)
                alloc = client.allocate_decision_id(
                    config.project,
                    prefix=prefix,
                    start=start,
                    pad=pad,
                    step=step,
                    local_floor=local_floor,
                )
                allocated_id = str(alloc["decision_id"])
            except IncubatorClientError as exc:
                if is_auto:
                    print(
                        f"Warning: auto-sync skipped remote decision ID allocation ({exc}); using local counter.",
                        file=sys.stderr,
                    )
                else:
                    print(f"Error allocating remote decision ID: {exc}", file=sys.stderr)
                    return 1

        try:
            created = add_standalone_decision(
                config,
                cwd,
                specs,
                choice=choice_val,
                reason=reason_val,
                rejected=rejected_val,
                scope=scope_val,
                linked_specs=linked_specs,
                decision_id=allocated_id,
                version=args.version,
                authors=authors,
                locale=active_locale,
            )
        except DecisionError as exc:
            print(f"Error: {exc}", file=sys.stderr)
            return 1
        if use_remote:
            try:
                client = IncubatorClient.from_project(config, cwd=cwd, global_env=global_env)
                _sync_decisions_to_incubator(client, config, cwd, specs)
            except IncubatorClientError as exc:
                if is_auto:
                    print(
                        f"Warning: auto-sync skipped remote decision sync ({exc}).",
                        file=sys.stderr,
                    )
                else:
                    print(f"Error syncing decision to incubator: {exc}", file=sys.stderr)
                    return 1
        if args.as_json:
            print(json.dumps(created.model_dump(mode="json"), indent=2))
            return 0
        print(f"Created decision {created.id} ({created.file_path}): {created.choice}")
        return 0

    if sub == "supersede":
        settings = load_settings(cwd=cwd, global_env=global_env)
        use_remote, is_auto = _resolve_cli_remote(args, settings)
        try:
            updated = supersede_decision_in_specs(
                specs,
                decision_id=args.decision_id,
                superseded_by=args.by,
                config=config,
                cwd=cwd,
            )
        except DecisionError as exc:
            print(f"Error: {exc}", file=sys.stderr)
            return 1
        if use_remote:
            try:
                client = IncubatorClient.from_project(config, cwd=cwd, global_env=global_env)
                refreshed, _ = discover_specs(config, cwd)
                _sync_decisions_to_incubator(client, config, cwd, refreshed)
            except IncubatorClientError as exc:
                if is_auto:
                    print(
                        f"Warning: auto-sync skipped remote decision sync ({exc}).",
                        file=sys.stderr,
                    )
                else:
                    print(f"Error syncing decision to incubator: {exc}", file=sys.stderr)
                    return 1
        if args.as_json:
            print(json.dumps(updated.model_dump(mode="json"), indent=2))
            return 0
        origin = (
            f"spec {updated.spec_id}"
            if updated.source == "inline"
            else (updated.file_path or updated.source)
        )
        print(f"Superseded decision {updated.id} -> {updated.superseded_by} ({origin})")
        return 0

    if sub == "deprecate":
        settings = load_settings(cwd=cwd, global_env=global_env)
        use_remote, is_auto = _resolve_cli_remote(args, settings)
        try:
            updated = deprecate_decision(
                specs,
                decision_id=args.decision_id,
                reason=args.reason,
                config=config,
                cwd=cwd,
            )
        except DecisionError as exc:
            print(f"Error: {exc}", file=sys.stderr)
            return 1
        if use_remote:
            try:
                client = IncubatorClient.from_project(config, cwd=cwd, global_env=global_env)
                refreshed, _ = discover_specs(config, cwd)
                _sync_decisions_to_incubator(client, config, cwd, refreshed)
            except IncubatorClientError as exc:
                if is_auto:
                    print(
                        f"Warning: auto-sync skipped remote decision sync ({exc}).",
                        file=sys.stderr,
                    )
                else:
                    print(f"Error syncing decision to incubator: {exc}", file=sys.stderr)
                    return 1
        if args.as_json:
            print(json.dumps(updated.model_dump(mode="json"), indent=2))
            return 0
        origin = (
            f"spec {updated.spec_id}"
            if updated.source == "inline"
            else (updated.file_path or updated.source)
        )
        print(f"Deprecated decision {updated.id} ({origin})")
        return 0

    print("Error: missing subcommand (list, show, add, supersede, deprecate).", file=sys.stderr)
    return 1


def _cmd_roadmap(args: argparse.Namespace, cwd: Path, *, global_env: Path | None = None) -> int:
    config_path = _resolve_config_path(args.config, cwd)
    try:
        config = load_project_config(config_path)
    except ConfigError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1

    try:
        active_locale = _resolve_active_locale(
            args, cwd, project_locale=config.locale, global_env=global_env
        )
    except LocaleError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1

    if args.subcommand == "sync":
        roadmap_path, changed, diff_text = sync_roadmap(
            config, cwd, dry_run=args.dry_run, locale=active_locale
        )
        prefix = "[dry-run] " if args.dry_run else ""
        try:
            rel = roadmap_path.relative_to(cwd).as_posix()
        except ValueError:
            rel = roadmap_path.as_posix()
        if changed:
            print(f"{prefix}Updated {rel}")
            if args.dry_run and diff_text:
                print(diff_text, end="" if diff_text.endswith("\n") else "\n")
        else:
            print(f"{prefix}Unchanged {rel}")

        changelog_opt = getattr(args, "changelog", None)
        should_sync_changelog = (
            bool(changelog_opt) if changelog_opt is not None else config.changelog.auto_sync
        )
        if should_sync_changelog:
            cl_res = sync_changelog(config, cwd, dry_run=args.dry_run)
            try:
                cl_rel = cl_res.path.relative_to(cwd).as_posix()
            except ValueError:
                cl_rel = cl_res.path.as_posix()
            if cl_res.changed:
                verb = "Would update" if args.dry_run else "Updated"
                print(f"{prefix}{verb} {cl_rel} ({cl_res.release_count} release(s))")
            else:
                print(f"{prefix}Unchanged {cl_rel}")

        settings = load_settings(cwd=cwd, global_env=global_env)
        use_remote, is_auto = _resolve_cli_remote(args, settings)
        do_prune = bool(getattr(args, "prune", False))
        if do_prune and not use_remote:
            print(
                "Error: '--prune' requires Incubator sync (pass '--remote' or enable SPECHATCH_INCUBATOR_AUTO_SYNC=true).",
                file=sys.stderr,
            )
            return 1
        if use_remote:
            specs, _ = discover_specs(config, cwd)
            client = IncubatorClient.from_project(config, cwd=cwd, global_env=global_env)
            if args.dry_run:
                print(
                    f"[dry-run] Would upsert {len(specs)} spec(s) to incubator project '{config.project}'."
                )
                if do_prune:
                    try:
                        rec = client.reconcile(config, specs, dry_run=True)
                    except IncubatorClientError as exc:
                        print(f"Error reconciling incubator: {exc}", file=sys.stderr)
                        return 1
                    pruned = rec.get("pruned_spec_ids", [])
                    cnts = rec.get("counters_updated", [])
                    print(
                        f"[dry-run] Would prune {len(pruned)} orphaned spec(s) ({', '.join(pruned) or 'none'}) "
                        f"and reconcile {len(cnts)} counter(s) ({', '.join(cnts) or 'none'})."
                    )
                return 0
            const_hash = compute_constitution_hash(config, cwd)
            try:
                with cli_spinner(
                    f"Syncing {len(specs)} spec(s) to Incubator...",
                    cwd=cwd,
                    global_env=global_env,
                ):
                    bulk_res = client.upsert_roadmap_bulk(
                        config.project,
                        specs=specs,
                        constitution_hash=const_hash,
                    )
                    local_lessons, _ = collect_lessons(config, cwd, status="all")
                    if local_lessons or do_prune:
                        try:
                            client.sync_lessons(
                                config.project,
                                lessons=[_lesson_to_sync_payload(item) for item in local_lessons],
                                prune=do_prune,
                            )
                        except IncubatorClientError as les_exc:
                            if "404" in str(les_exc):
                                print(
                                    "Warning: skipped remote lessons sync (Incubator lacks /lessons/sync).",
                                    file=sys.stderr,
                                )
                            else:
                                raise
            except IncubatorClientError as exc:
                if is_auto and not do_prune:
                    print(
                        f"Warning: auto-sync skipped roadmap upsert ({exc}).",
                        file=sys.stderr,
                    )
                    return 0
                print(f"Error syncing roadmap to incubator: {exc}", file=sys.stderr)
                return 1
            if bulk_res.get("fallback"):
                print(f"Synced {len(specs)} spec(s) to incubator project '{config.project}'.")
            else:
                print(
                    f"Synced {bulk_res.get('total', len(specs))} spec(s) to incubator project "
                    f"'{config.project}'. ({bulk_res.get('created', 0)} created, "
                    f"{bulk_res.get('updated', 0)} updated, {bulk_res.get('unchanged', 0)} unchanged)"
                )
            all_decs = collect_decisions(specs, status="all", config=config, cwd=cwd)
            if all_decs:
                try:
                    d_res = _sync_decisions_to_incubator(client, config, cwd, specs)
                    print(
                        f"Synced {len(all_decs)} decision(s) to Incubator "
                        f"({d_res.get('created', 0)} created, {d_res.get('updated', 0)} updated, "
                        f"{d_res.get('unchanged', 0)} unchanged)."
                    )
                except IncubatorClientError as exc:
                    if is_auto:
                        print(
                            f"Warning: auto-sync skipped decision sync ({exc}).",
                            file=sys.stderr,
                        )
                    else:
                        print(f"Error syncing decisions to incubator: {exc}", file=sys.stderr)
                        return 1
            if do_prune:
                try:
                    rec = client.reconcile(config, specs, dry_run=False)
                except IncubatorClientError as exc:
                    print(f"Error reconciling incubator: {exc}", file=sys.stderr)
                    return 1
                pruned = rec.get("pruned_spec_ids", [])
                cnts = rec.get("counters_updated", [])
                print(
                    f"Reconciled incubator '{config.project}': pruned {len(pruned)} orphaned spec(s) "
                    f"({', '.join(pruned) or 'none'}), updated {len(cnts)} counter(s) "
                    f"({', '.join(cnts) or 'none'})."
                )
        return 0

    if args.subcommand == "diff":
        has_drift, diff_text = diff_roadmap(config, cwd, locale=active_locale)
        if not has_drift:
            print(f"{config.paths.roadmap_file} is up to date.")
            return 0
        print(diff_text, end="" if diff_text.endswith("\n") else "\n")
        return 1

    if args.subcommand == "summarize":
        from spechatch.roadmap_notify import (
            RoadmapNotifyError,
            build_summary_event_data,
            send_direct_summary_webhook,
        )
        from spechatch.roadmap_summary import (
            RoadmapSummaryError,
            build_roadmap_summary,
            parse_since_window,
            render_roadmap_summary,
        )

        raw_since = getattr(args, "since", None)
        raw_date_from = getattr(args, "date_from", None)
        sort_order = getattr(args, "sort_order", None)
        layout_mode: Literal["chronological", "grouped"] = (
            "grouped"
            if getattr(args, "layout_mode", "chronological") == "grouped"
            else "chronological"
        )
        notify = bool(getattr(args, "notify", False))
        webhook_id = getattr(args, "webhook_id", None)
        webhook_url = getattr(args, "webhook_url", None)
        webhook_format = getattr(args, "webhook_format", "json")
        webhook_secret = getattr(args, "webhook_secret", None)

        if raw_since and raw_date_from:
            print("Error: --since and --from cannot be used together.", file=sys.stderr)
            return 1
        if webhook_id and not notify:
            print("Error: --webhook requires --notify.", file=sys.stderr)
            return 1
        if notify and webhook_url:
            print(
                "Error: --notify and --webhook-url cannot be used together.",
                file=sys.stderr,
            )
            return 1

        try:
            effective_from = (
                parse_since_window(raw_since).isoformat() if raw_since else raw_date_from
            )
            report = build_roadmap_summary(
                config,
                cwd,
                audience=args.audience,
                date_from=effective_from,
                date_to=getattr(args, "date_to", None),
                statuses=list(getattr(args, "statuses", None) or []),
                epic_id=getattr(args, "epic", None),
                sort_order=sort_order,
            )
            rendered = render_roadmap_summary(report, args.output_format)
        except RoadmapSummaryError as exc:
            print(f"Error: {exc}", file=sys.stderr)
            return 1

        output_path = getattr(args, "output", None)
        if output_path:
            raw_out = Path(output_path)
            target = raw_out if raw_out.is_absolute() else (cwd / raw_out)
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text(rendered, encoding="utf-8", newline="\n")
            try:
                rel = target.resolve().relative_to(cwd.resolve()).as_posix()
            except ValueError:
                rel = target.as_posix()
            print(f"Wrote {args.audience} roadmap summary ({args.output_format}) to {rel}.")

        if notify:
            try:
                client = IncubatorClient.from_project(config, cwd=cwd, global_env=global_env)
                summary_data = build_summary_event_data(
                    report,
                    sort_order=sort_order or "newest",
                    mode=layout_mode,
                )
                resp = client.notify_roadmap_summary(
                    config.project,
                    summary_data,
                    webhook_id=webhook_id,
                )
            except IncubatorClientError as exc:
                print(f"Error: {exc}", file=sys.stderr)
                return 1
            delivered = int(resp.get("delivered") or 0)
            target_info = (
                f" (webhook={resp.get('targeted_webhook_id')})"
                if resp.get("targeted_webhook_id")
                else ""
            )
            print(f"Dispatched roadmap.summarized to {delivered} webhook(s){target_info}.")
            return 0

        if webhook_url:
            try:
                _, msg = send_direct_summary_webhook(
                    webhook_url,
                    report,
                    payload_format=webhook_format,
                    secret=webhook_secret,
                    sort_order=sort_order or "newest",
                    mode=layout_mode,
                )
            except RoadmapNotifyError as exc:
                print(f"Error: {exc}", file=sys.stderr)
                return 1
            print(msg)
            return 0

        if output_path:
            return 0

        print(rendered, end="" if rendered.endswith("\n") else "\n")
        return 0

    print(
        "Error: specify 'sync', 'diff', or 'summarize' after 'spechatch roadmap'.",
        file=sys.stderr,
    )
    return 1


def _resolve_secret_prefix(args: argparse.Namespace, cwd: Path) -> str | None:
    if getattr(args, "shared", False) or getattr(args, "local", False):
        return None
    config_path = _resolve_config_path(args.config, cwd)
    if not config_path.is_file():
        return None
    try:
        return load_project_config(config_path).secret_prefix
    except ConfigError:
        return None


def _cmd_secret(
    args: argparse.Namespace,
    cwd: Path,
    *,
    global_env: Path | None = None,
) -> int:
    global_path = global_env if global_env is not None else global_secrets_path()
    local_path = local_secrets_path(cwd)
    action = args.subcommand
    secret_prefix = _resolve_secret_prefix(args, cwd)

    try:
        if action in ("put", "edit"):
            target_path = local_path if args.local else global_path
            value = args.value
            if value is None:
                value = getpass.getpass(f"Enter value for {args.key}: ")
            env_var_name = normalize_secret_key(args.key, secret_prefix=secret_prefix)
            if action == "put":
                put_secret(args.key, value, path=target_path, secret_prefix=secret_prefix)
            else:
                edit_secret(args.key, value, path=target_path, secret_prefix=secret_prefix)

            if args.local and ensure_local_env_gitignored(cwd):
                print("Added .spechatch/.env to .gitignore")
            scope_label = "local" if args.local else "global"
            print(f"Saved {env_var_name} ({scope_label}: {target_path})")
            return 0

        if action == "delete":
            target_path = local_path if args.local else global_path
            env_var_name = normalize_secret_key(args.key, secret_prefix=secret_prefix)
            delete_secret(args.key, path=target_path, secret_prefix=secret_prefix)
            scope_label = "local" if args.local else "global"
            print(f"Deleted {env_var_name} ({scope_label}: {target_path})")
            return 0

        if action == "get":
            scope: SecretScope = "all"
            if args.local:
                scope = "local"
            elif args.global_only:
                scope = "global"
            entry = get_secret(
                args.key,
                global_path=global_path,
                local_path=local_path,
                scope=scope,
                secret_prefix=secret_prefix,
            )
            if entry is None:
                print(f"Error: Secret '{args.key}' not found.", file=sys.stderr)
                return 1
            shown = entry.value if args.reveal else mask_secret(entry.value)
            print(f"{entry.key}={shown} [{entry.source}]")
            return 0

        if action == "list":
            list_scope: SecretScope = "all"
            if args.local:
                list_scope = "local"
            elif args.global_only:
                list_scope = "global"
            entries = list_secrets(
                global_path=global_path,
                local_path=local_path,
                scope=list_scope,
            )
            if not entries:
                print("No secrets stored.")
                return 0
            for entry in entries:
                shown = entry.value if args.reveal else mask_secret(entry.value)
                print(f"[{entry.source:6s}] {entry.key}={shown}")
            return 0
    except SecretError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1

    print(
        "Error: specify 'put', 'edit', 'get', 'list', or 'delete' after 'spechatch secret'.",
        file=sys.stderr,
    )
    return 1


def _add_list_sync_subparsers(
    parent: argparse.ArgumentParser, label: str
) -> argparse._SubParsersAction[argparse.ArgumentParser]:
    sub = parent.add_subparsers(dest="subcommand")
    cat_p = sub.add_parser("catalog", help=f"Browse available bundled {label} by tier.")
    cat_p.add_argument(
        "--tier",
        choices=("core", "methodology", "tooling", "custom"),
        default=None,
        help="Optional tier filter (core, methodology, tooling, or custom).",
    )
    add_p = sub.add_parser(
        "add", help=f"Enable one or more bundled {label} in spechatch.project.yml."
    )
    add_p.add_argument(
        "names", nargs="+", metavar="NAME", help="Skill or rule pack name(s) to enable."
    )
    add_p.add_argument(
        "--sync",
        action="store_true",
        help="Immediately render and sync the newly enabled files.",
    )
    rem_p = sub.add_parser(
        "remove", help=f"Disable one or more bundled {label} in spechatch.project.yml."
    )
    rem_p.add_argument(
        "names", nargs="+", metavar="NAME", help="Skill or rule pack name(s) to disable."
    )
    sub.add_parser("list", help=f"Show sync status for configured {label}.")
    sync_p = sub.add_parser("sync", help=f"Render and sync configured {label}.")
    sync_p.add_argument(
        "--dry-run",
        action="store_true",
        help="Show planned actions without modifying any files.",
    )
    sync_p.add_argument(
        "--diff",
        action="store_true",
        help="Show unified diffs without modifying any files.",
    )
    sync_p.add_argument(
        "--force",
        action="store_true",
        help="Overwrite existing unmanaged files.",
    )
    sync_p.add_argument(
        "--targets",
        default=None,
        help="Optional comma-separated IDE target override when agents.compiler.enabled is true (e.g. cursor,claude).",
    )
    return sub


LOCAL_COMMANDS: frozenset[str] = frozenset(
    {
        "agents",
        "ask",
        "attest",
        "board",
        "changelog",
        "ci",
        "clarify",
        "completion",
        "config",
        "constitute",
        "create",
        "decisions",
        "lessons",
        "retro",
        "revalidate",
        "doctor",
        "estimate",
        "git",
        "hatch",
        "init",
        "inspect",
        "install-hooks",
        "link",
        "man",
        "mcp",
        "new",
        "promote",
        "resolve",
        "roadmap",
        "rules",
        "sandbox",
        "search",
        "secret",
        "security",
        "setup",
        "skills",
        "status",
        "step",
        "test",
        "transition",
        "understand",
        "verify",
        "version",
    }
)

INCUBATOR_COMMANDS: frozenset[str] = frozenset(
    {
        "admin",
        "approve",
        "bootstrap",
        "claim",
        "context",
        "epic",
        "healthcheck",
        "incubator",
        "ping",
        "revise",
        "serve",
        "sync",
        "webhook",
    }
)


class _GroupedCommandHelpFormatter(argparse.HelpFormatter):
    """Render top-level subcommands grouped into Local SDD vs. Incubator & Team sections."""

    def _format_action(self, action: argparse.Action) -> str:
        if not isinstance(action, argparse._SubParsersAction):
            return super()._format_action(action)

        subactions = list(action._get_subactions())
        local_items = sorted(
            (sa for sa in subactions if sa.dest in LOCAL_COMMANDS),
            key=lambda sa: sa.dest,
        )
        incubator_items = sorted(
            (sa for sa in subactions if sa.dest in INCUBATOR_COMMANDS),
            key=lambda sa: sa.dest,
        )
        other_items = sorted(
            (
                sa
                for sa in subactions
                if sa.dest not in LOCAL_COMMANDS and sa.dest not in INCUBATOR_COMMANDS
            ),
            key=lambda sa: sa.dest,
        )

        groups: list[tuple[str, list[argparse.Action]]] = []
        if local_items:
            groups.append(("Local SDD Commands:", local_items))
        if incubator_items:
            groups.append(("Incubator & Team Commands (optional):", incubator_items))
        if other_items:
            groups.append(("Other Commands:", other_items))

        parts: list[str] = []
        for idx, (heading, items) in enumerate(groups):
            if idx > 0:
                parts.append("\n")
            parts.append(f"{heading}\n")
            self._indent()
            for item in items:
                parts.append(super()._format_action(item))
            self._dedent()
        return "".join(parts)


def _cmd_man(args: argparse.Namespace, parser: argparse.ArgumentParser, cwd: Path) -> int:
    ver = _get_version()
    try:
        if args.markdown:
            md = render_markdown_reference(
                parser,
                args.target_command,
                local_commands=LOCAL_COMMANDS,
                incubator_commands=INCUBATOR_COMMANDS,
            )
            if args.output:
                raw_out = Path(args.output)
                target = raw_out if raw_out.is_absolute() else (cwd / raw_out)
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_text(md, encoding="utf-8", newline="\n")
                try:
                    rel = target.resolve().relative_to(cwd.resolve()).as_posix()
                except ValueError:
                    rel = target.as_posix()
                print(f"Wrote Markdown CLI reference to {rel}.")
            else:
                print(md, end="")
            return 0

        if args.install:
            target_dir = (
                Path(args.dir).expanduser().resolve()
                if args.dir
                else (Path.home() / ".local" / "share" / "man" / "man1")
            )
            written = install_manpages(
                parser,
                target_dir,
                version=ver,
                local_commands=LOCAL_COMMANDS,
                incubator_commands=INCUBATOR_COMMANDS,
            )
            print(f"Installed {len(written)} man page(s) in {target_dir}")
            man_root = target_dir.parent
            print(
                f"Tip: run 'man spechatch' (or add 'export MANPATH=\"{man_root}:$MANPATH\"' "
                "to your shell profile if man does not search this directory automatically)."
            )
            return 0

        if args.target_command:
            roff = render_command_manpage(parser, args.target_command, version=ver)
            page_name = f"spechatch-{args.target_command}.1"
        else:
            roff = render_root_manpage(
                parser,
                version=ver,
                local_commands=LOCAL_COMMANDS,
                incubator_commands=INCUBATOR_COMMANDS,
            )
            page_name = "spechatch.1"
    except ManPageError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1

    if args.raw:
        print(roff, end="")
        return 0

    return view_manpage(roff, page_name=page_name)


def _cmd_completion(args: argparse.Namespace, parser: argparse.ArgumentParser) -> int:
    try:
        if args.install:
            target_dir = Path(args.dir).expanduser().resolve() if args.dir else None
            installed = install_completion(parser, args.shell, target_dir=target_dir)
            print(f"Installed {args.shell} completion script at {installed}")
            print(completion_install_tip(args.shell, installed))
            return 0

        script = render_completion_script(parser, args.shell)
    except CompletionError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1

    print(script, end="")
    return 0


def _cmd_webhook(args: argparse.Namespace, cwd: Path, *, global_env: Path | None = None) -> int:
    sub = getattr(args, "webhook_command", None)
    if not sub:
        print(
            "Error: specify a webhook subcommand (add, list, test, toggle, deliveries, delete).",
            file=sys.stderr,
        )
        return 1

    config_path = _resolve_config_path(args.config, cwd)
    config: ProjectConfig | None = None
    if config_path.is_file():
        try:
            config = load_project_config(config_path)
        except ConfigError as exc:
            print(f"Error: {exc}", file=sys.stderr)
            return 1

    project_slug = getattr(args, "project", None) or (
        config.project if config is not None else None
    )
    if not project_slug:
        print(
            "Error: could not determine project slug (pass --project SLUG or run inside a spechatch repo).",
            file=sys.stderr,
        )
        return 1

    settings = load_settings(cwd=cwd, global_env=global_env)
    client = (
        IncubatorClient.from_project(config, cwd=cwd, global_env=global_env)
        if config is not None
        else IncubatorClient(base_url=settings.url, api_key=settings.effective_api_key)
    )

    try:
        if sub == "add":
            events = [e.strip() for e in args.events.split(",") if e.strip()] if args.events else []
            payload_template: str | None = None
            if args.template:
                tpl_path = Path(args.template)
                resolved_tpl = tpl_path if tpl_path.is_absolute() else (cwd / tpl_path)
                if not resolved_tpl.is_file():
                    print(f"Error: Template file not found: {resolved_tpl}", file=sys.stderr)
                    return 1
                payload_template = resolved_tpl.read_text(encoding="utf-8")

            created = client.create_webhook(
                project_slug,
                url=args.url,
                events=events,
                payload_format=args.format,
                payload_template=payload_template,
                secret=args.secret,
            )
            tpl_note = ", custom-template" if created.get("has_template") else ""
            print(
                f"Registered webhook {created['id']} ({created.get('payload_format', 'json')}{tpl_note}) "
                f"-> {created['url']} [events={','.join(created.get('events') or ['*'])}]"
            )
            return 0

        if sub == "list":
            rows = client.list_webhooks(project_slug)
            if args.as_json:
                print(json.dumps(rows, indent=2))
                return 0
            if not rows:
                print(f"No webhooks registered for project '{project_slug}'.")
                return 0
            for r in rows:
                state = "active" if r.get("is_active") else "disabled"
                sec = "signed" if r.get("has_secret") else "unsigned"
                tpl = ", custom-template" if r.get("has_template") else ""
                evs = ",".join(r.get("events") or ["*"])
                fmt = r.get("payload_format", "json")
                print(f"{r['id']}  [{state}, {fmt}, {sec}{tpl}]  events={evs}  {r['url']}")
            return 0

        if sub == "update":
            events_upd: list[str] | None = (
                [e.strip() for e in args.events.split(",") if e.strip()]
                if args.events is not None
                else None
            )
            tpl_upd: str | None = None
            if args.template:
                tpl_path = Path(args.template)
                resolved_tpl = tpl_path if tpl_path.is_absolute() else (cwd / tpl_path)
                if not resolved_tpl.is_file():
                    print(f"Error: Template file not found: {resolved_tpl}", file=sys.stderr)
                    return 1
                tpl_upd = resolved_tpl.read_text(encoding="utf-8")
            updated = client.update_webhook(
                project_slug,
                args.webhook_id,
                events=events_upd,
                payload_format=args.format,
                payload_template=tpl_upd,
                clear_template=bool(args.clear_template),
            )
            tpl_note = ", custom-template" if updated.get("has_template") else ""
            print(
                f"Updated webhook {updated['id']} ({updated.get('payload_format', 'json')}{tpl_note})."
            )
            return 0

        if sub == "toggle":
            is_active = bool(args.enable)
            updated = client.update_webhook(project_slug, args.webhook_id, is_active=is_active)
            state = "enabled" if updated.get("is_active") else "disabled"
            print(f"Webhook {updated['id']} is now {state}.")
            return 0

        if sub == "test":
            res = client.test_webhook(project_slug, args.webhook_id)
            if res.get("success"):
                print(
                    f"Webhook {args.webhook_id} ping OK "
                    f"(HTTP {res.get('status_code')}, {res.get('latency_ms')}ms)."
                )
                return 0
            print(
                f"Webhook {args.webhook_id} ping FAILED "
                f"(status={res.get('status_code')}, error={res.get('error')}).",
                file=sys.stderr,
            )
            return 1

        if sub == "deliveries":
            rows = client.list_webhook_deliveries(project_slug, args.webhook_id, limit=args.limit)
            if args.as_json:
                print(json.dumps(rows, indent=2))
                return 0
            if not rows:
                print(f"No deliveries recorded for webhook '{args.webhook_id}'.")
                return 0
            for d in rows:
                tag = "OK  " if d.get("success") else "FAIL"
                code = d.get("status_code") or "-"
                err = f" ({d['error']})" if d.get("error") else ""
                print(
                    f"[{tag}] {d.get('delivered_at')}  {d.get('event')}  "
                    f"http={code}  {d.get('latency_ms')}ms  attempts={d.get('attempts')}{err}"
                )
            return 0

        if sub == "delete":
            client.delete_webhook(project_slug, args.webhook_id)
            print(f"Deleted webhook {args.webhook_id} from project '{project_slug}'.")
            return 0
    except IncubatorClientError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1

    return 1


def _cmd_version(args: argparse.Namespace, cwd: Path, *, global_env: Path | None = None) -> int:
    sub = args.version_command or "show"
    settings = load_settings(cwd=cwd, global_env=global_env)
    use_remote, is_auto = _resolve_cli_remote(args, settings)

    def _load_optional_project() -> ProjectConfig | None:
        config_path = _resolve_config_path(args.config, cwd)
        if not config_path.is_file():
            return None
        return load_project_config(config_path)

    if sub == "show":
        try:
            info = detect_project_version(cwd, extra_files=args.files)
        except VersionError as exc:
            print(f"Error: {exc}", file=sys.stderr)
            return 1

        remote_version: str | None = None
        remote_warning: str | None = None
        if use_remote:
            try:
                config = _load_optional_project()
            except ConfigError as exc:
                print(f"Error: {exc}", file=sys.stderr)
                return 1
            if config is None:
                if not is_auto:
                    print(
                        "Error: --remote requires spechatch.project.yml to identify the project slug.",
                        file=sys.stderr,
                    )
                    return 1
            else:
                try:
                    client = IncubatorClient.from_project(config, cwd=cwd, global_env=global_env)
                    rem = client.get_project_version(config.project)
                    remote_version = rem.get("current_version")
                except IncubatorClientError as exc:
                    if is_auto:
                        remote_warning = f"Auto-sync skipped: {exc}"
                    else:
                        print(f"Error: {exc}", file=sys.stderr)
                        return 1

        drifted = bool(remote_version and remote_version != info.version)
        if args.as_json:
            payload = info.to_dict()
            if use_remote:
                payload["remote_version"] = remote_version
                payload["drifted"] = drifted
                if remote_warning:
                    payload["warning"] = remote_warning
            print(json.dumps(payload, indent=2))
            return 0

        print(f"{info.version} (from {info.source})")
        if use_remote and remote_warning is None:
            if remote_version is None:
                print("Incubator: (not yet recorded)")
            elif drifted:
                print(f"Incubator: {remote_version}  [DRIFT: local={info.version}]")
            else:
                print(f"Incubator: {remote_version}  [in sync]")
        elif remote_warning:
            print(f"Warning: {remote_warning}", file=sys.stderr)
        return 0

    if sub == "bump":
        scheme = "calver" if args.calver else "semver"
        target = args.target if args.target is not None else "patch"
        dry_run = bool(args.dry_run)

        allocated_remote: str | None = None
        remote_reused = False
        remote_warning = None

        if use_remote and not dry_run:
            try:
                local_info = detect_project_version(cwd, extra_files=args.files)
            except VersionError as exc:
                print(f"Error: {exc}", file=sys.stderr)
                return 1
            try:
                config = _load_optional_project()
            except ConfigError as exc:
                print(f"Error: {exc}", file=sys.stderr)
                return 1
            if config is None:
                if not is_auto:
                    print(
                        "Error: --remote requires spechatch.project.yml to identify the project slug.",
                        file=sys.stderr,
                    )
                    return 1
            else:
                try:
                    client = IncubatorClient.from_project(config, cwd=cwd, global_env=global_env)
                    rem_bump = client.bump_project_version(
                        config.project,
                        target=target,
                        scheme=scheme,
                        pre=args.pre,
                        local_version=local_info.version,
                    )
                    allocated_remote = str(rem_bump["current"])
                    remote_reused = bool(rem_bump.get("reused", False))
                except IncubatorClientError as exc:
                    if is_auto:
                        remote_warning = f"Auto-sync skipped (bumped locally): {exc}"
                    else:
                        print(f"Error: {exc}", file=sys.stderr)
                        return 1

        effective_target = allocated_remote if allocated_remote is not None else target
        effective_pre = None if allocated_remote is not None else args.pre
        try:
            res = bump_project_version(
                cwd,
                target=effective_target,
                scheme=scheme,
                pre=effective_pre,
                extra_files=args.files,
                dry_run=dry_run,
                no_lock=bool(args.no_lock),
            )
        except VersionError as exc:
            print(f"Error: {exc}", file=sys.stderr)
            return 1

        changelog_opt = getattr(args, "changelog", None)
        cl_res = None
        cl_rel: str | None = None
        try:
            proj_cfg = _load_optional_project()
        except ConfigError as exc:
            if changelog_opt is True:
                print(f"Error: {exc}", file=sys.stderr)
                return 1
            proj_cfg = None
        if proj_cfg is None:
            if changelog_opt is True:
                print(
                    "Error: --changelog requires spechatch.project.yml to discover specs.",
                    file=sys.stderr,
                )
                return 1
        else:
            should_sync_changelog = (
                bool(changelog_opt) if changelog_opt is not None else proj_cfg.changelog.auto_sync
            )
            if should_sync_changelog:
                cl_res = sync_changelog(proj_cfg, cwd, dry_run=dry_run)
                try:
                    cl_rel = cl_res.path.relative_to(cwd).as_posix()
                except ValueError:
                    cl_rel = cl_res.path.as_posix()

        if args.as_json:
            out_dict = res.to_dict()
            out_dict["remote_allocated"] = allocated_remote is not None
            if allocated_remote is not None:
                out_dict["reused"] = remote_reused
            if remote_warning:
                out_dict["warning"] = remote_warning
            if cl_res is not None and cl_rel is not None:
                out_dict["changelog_synced"] = not cl_res.dry_run
                out_dict["changelog_changed"] = cl_res.changed
                out_dict["changelog_path"] = cl_rel
            print(json.dumps(out_dict, indent=2))
            return 0

        prefix = "[dry-run] " if res.dry_run else ""
        remote_note = " [incubator]" if allocated_remote is not None else ""
        print(
            f"{prefix}Bumped version ({res.scheme}){remote_note}: {res.previous} -> {res.current}"
        )
        for path in res.updated_files:
            verb = "Would update" if res.dry_run else "Updated"
            print(f"  - {verb} {path}")
        if cl_res is not None and cl_rel is not None:
            if cl_res.changed:
                cl_verb = "Would update" if res.dry_run else "Updated"
                print(f"  - {cl_verb} {cl_rel} ({cl_res.release_count} release(s))")
            else:
                print(f"  - Unchanged {cl_rel}")
        if remote_warning:
            print(f"Warning: {remote_warning}", file=sys.stderr)
        for warn in res.warnings:
            print(f"Warning: {warn}", file=sys.stderr)
        return 0

    print(
        "Usage: spechatch version [show | bump [patch|minor|major|<ver>] [--semver|--calver] [--pre LABEL] [--remote|--local] [--dry-run]]",
        file=sys.stderr,
    )
    return 1


def _cmd_incubator(args: argparse.Namespace, cwd: Path, *, global_env: Path | None = None) -> int:
    if args.incubator_command == "init":
        raw_path = Path(args.path) if args.path else cwd
        target_dir = raw_path if raw_path.is_absolute() else (cwd / raw_path)
        ver = args.version if args.version is not None else _get_version()
        try:
            res = init_incubator_docker(
                target_dir,
                filename=args.filename,
                version=ver,
                force=bool(args.force),
            )
        except IncubatorInitError as exc:
            print(f"Error: {exc}", file=sys.stderr)
            return 1

        try:
            rel_df = res.dockerfile_path.relative_to(cwd.resolve()).as_posix()
        except ValueError:
            rel_df = res.dockerfile_path.as_posix()
        try:
            rel_di = res.dockerignore_path.relative_to(cwd.resolve()).as_posix()
        except ValueError:
            rel_di = res.dockerignore_path.as_posix()

        print(f"Created {rel_df} ({res.package_spec})")
        if res.dockerignore_written:
            print(f"Created {rel_di}")
        else:
            print(f"Preserved existing {rel_di} (pass --force to overwrite)")

        build_ctx = args.path if args.path else "."
        file_flag = f"-f {rel_df} " if res.dockerfile_path.name != "Dockerfile" else ""
        print("\nNext steps:")
        print(f"  1. docker build {file_flag}-t spechatch-incubator {build_ctx}")
        print(
            '  2. docker run -p 8787:8787 -e SPECHATCH_DATABASE_URL="postgresql://..." '
            "spechatch-incubator"
        )
        return 0

    def _make_client() -> IncubatorClient:
        config_path = _resolve_config_path(args.config, cwd)
        if config_path.is_file():
            try:
                cfg = load_project_config(config_path)
                return IncubatorClient.from_project(cfg, cwd=cwd, global_env=global_env)
            except ConfigError:
                pass
        settings = load_settings(cwd=cwd, global_env=global_env)
        return IncubatorClient(base_url=settings.url, api_key=settings.effective_api_key)

    as_json = bool(getattr(args, "as_json", False))

    try:
        if args.incubator_command == "user":
            sub = getattr(args, "user_command", None)
            client = _make_client()
            if sub == "list":
                users = client.list_users()
                if as_json:
                    print(json.dumps(users, indent=2))
                    return 0
                if not users:
                    print("No users found.")
                    return 0
                for u in users:
                    state = "active" if u.get("is_active") else "inactive"
                    name_part = f" ({u['full_name']})" if u.get("full_name") else ""
                    print(f"{u['id']}  [{u['role']}, {state}]  {u['username']}{name_part}")
                return 0
            if sub == "create":
                password = args.password
                if not password:
                    pw1 = getpass.getpass(f"Password for '{args.username}': ")
                    pw2 = getpass.getpass("Confirm password: ")
                    if pw1 != pw2:
                        print("Error: Passwords do not match.", file=sys.stderr)
                        return 1
                    password = pw1
                created = client.create_user(
                    username=args.username,
                    password=password,
                    full_name=args.full_name,
                    role=args.role,
                )
                if as_json:
                    print(json.dumps(created, indent=2))
                else:
                    print(
                        f"Created user {created['id']} ({created['username']}, role={created['role']})."
                    )
                return 0
            if sub in ("update", "activate", "deactivate"):
                uid = client.resolve_user_id(args.user)
                is_active: bool | None = None
                full_name: str | None = None
                role: str | None = None
                if sub == "activate":
                    is_active = True
                elif sub == "deactivate":
                    is_active = False
                else:
                    full_name = args.full_name
                    role = args.role
                    if args.active:
                        is_active = True
                    elif args.inactive:
                        is_active = False
                updated = client.update_user(
                    uid, full_name=full_name, role=role, is_active=is_active
                )
                if as_json:
                    print(json.dumps(updated, indent=2))
                else:
                    state = "active" if updated.get("is_active") else "inactive"
                    print(
                        f"Updated user {updated['id']} ({updated['username']}, role={updated['role']}, {state})."
                    )
                return 0
            print(
                "Usage: spechatch incubator user <create|list|update|activate|deactivate> ...",
                file=sys.stderr,
            )
            return 1

        if args.incubator_command == "key":
            sub = getattr(args, "key_command", None)
            client = _make_client()
            if sub == "list":
                uid = client.resolve_user_id(args.user)
                keys = client.list_api_keys(uid)
                if as_json:
                    print(json.dumps(keys, indent=2))
                    return 0
                if not keys:
                    print("No API keys found.")
                    return 0
                for k in keys:
                    state = "revoked" if k.get("revoked_at") else "active"
                    print(
                        f"{k['id']}  [{k['actor_type']}, {state}]  {k['key_prefix']}...  {k['name']}"
                    )
                return 0
            if sub == "create":
                uid = client.resolve_user_id(args.user)
                scopes = (
                    [s.strip() for s in args.scopes.split(",") if s.strip()]
                    if args.scopes
                    else None
                )
                created = client.create_api_key(
                    uid,
                    name=args.name,
                    actor_type=args.actor_type,
                    scopes=scopes,
                    expires_in_days=args.expires_days,
                )
                if as_json:
                    print(json.dumps(created, indent=2))
                else:
                    print(
                        f"Created API key {created['id']} ({created['name']}, {created['actor_type']})."
                    )
                    print(f"API Key (shown once — save now): {created['api_key']}")
                return 0
            if sub == "revoke":
                client.revoke_api_key(args.key_id)
                print(f"Revoked API key {args.key_id}.")
                return 0
            print("Usage: spechatch incubator key <create|list|revoke> ...", file=sys.stderr)
            return 1

        if args.incubator_command == "project":
            sub = getattr(args, "project_command", None)
            client = _make_client()
            if sub == "list":
                projects = client.list_projects()
                if as_json:
                    print(json.dumps(projects, indent=2))
                    return 0
                if not projects:
                    print("No projects found.")
                    return 0
                for p in projects:
                    state = "active" if p.get("is_active") else "inactive"
                    print(f"{p['slug']}  [{state}]  {p['name']}")
                return 0
            if sub == "show":
                proj = client.get_project(args.slug)
                if as_json:
                    print(json.dumps(proj, indent=2))
                else:
                    state = "active" if proj.get("is_active") else "inactive"
                    print(f"{proj['slug']} ({proj['name']}) [{state}]")
                    if proj.get("description"):
                        print(f"  {proj['description']}")
                return 0
            if sub == "create":
                created = client.create_project(
                    slug=args.slug,
                    name=args.name or args.slug,
                    description=args.description,
                )
                if as_json:
                    print(json.dumps(created, indent=2))
                else:
                    print(f"Created project '{created['slug']}' ({created['name']}).")
                return 0
            if sub in ("update", "activate", "deactivate"):
                is_active = True if sub == "activate" else (False if sub == "deactivate" else None)
                name = args.name if sub == "update" else None
                desc = args.description if sub == "update" else None
                if sub == "update":
                    if args.active:
                        is_active = True
                    elif args.inactive:
                        is_active = False
                updated = client.update_project(
                    args.slug, name=name, description=desc, is_active=is_active
                )
                if as_json:
                    print(json.dumps(updated, indent=2))
                else:
                    state = "active" if updated.get("is_active") else "inactive"
                    print(f"Updated project '{updated['slug']}' ({updated['name']}, {state}).")
                return 0
            print(
                "Usage: spechatch incubator project <create|list|show|update|activate|deactivate> ...",
                file=sys.stderr,
            )
            return 1

        if args.incubator_command == "member":
            sub = getattr(args, "member_command", None)
            client = _make_client()
            if sub == "list":
                members = client.list_project_members(args.project)
                if as_json:
                    print(json.dumps(members, indent=2))
                    return 0
                if not members:
                    print(f"No members found for project '{args.project}'.")
                    return 0
                for m in members:
                    print(f"{m['user_id']}  [{m['role']}]  {m['username']}")
                return 0
            if sub == "add":
                uid = client.resolve_user_id(args.user)
                added = client.add_project_member(args.project, user_id=uid, role=args.role)
                if as_json:
                    print(json.dumps(added, indent=2))
                else:
                    print(
                        f"Assigned {added['username']} ({added['user_id']}) as '{added['role']}' on '{args.project}'."
                    )
                return 0
            if sub == "remove":
                uid = client.resolve_user_id(args.user)
                client.remove_project_member(args.project, user_id=uid)
                print(f"Removed {args.user} ({uid}) from project '{args.project}'.")
                return 0
            print("Usage: spechatch incubator member <add|list|remove> ...", file=sys.stderr)
            return 1

        if args.incubator_command == "audit":
            client = _make_client()
            events = client.list_audit_events(limit=args.limit)
            if as_json:
                print(json.dumps(events, indent=2))
                return 0
            if not events:
                print("No audit events found.")
                return 0
            for e in events:
                print(
                    f"{e['timestamp']}  [{e['status_code']}]  {e['action']}  {e['resource']}  by {e.get('actor_id') or 'anonymous'}"
                )
            return 0
    except IncubatorClientError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1

    print(
        "Usage: spechatch incubator <init|user|key|project|member|audit> ...",
        file=sys.stderr,
    )
    return 1


def _parse_clarify_answers(raw_items: list[str]) -> dict[int, str]:
    parsed: dict[int, str] = {}
    for item in raw_items:
        if "=" not in item:
            raise ValueError(f"Invalid --answer '{item}'. Expected format N=TEXT (e.g. 1=30m TTL).")
        idx_str, text = item.split("=", 1)
        try:
            idx = int(idx_str.strip())
        except ValueError as exc:
            raise ValueError(f"Invalid marker number '{idx_str}' in --answer '{item}'.") from exc
        parsed[idx] = text.strip()
    return parsed


def _cmd_clarify(
    args: argparse.Namespace,
    cwd: Path,
    *,
    global_env: Path | None = None,
) -> int:
    from spechatch.clarify import ClarifyError, apply_clarifications, audit_spec_clarity

    config_path = _resolve_config_path(args.config, cwd)
    try:
        config = load_project_config(config_path)
    except ConfigError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1

    spec_ids = _expand_spec_ids(args.spec_id)
    if not spec_ids:
        print("Error: Provide at least one spec ID.", file=sys.stderr)
        return 1

    if len(spec_ids) > 1 and (args.interactive or args.answers):
        print(
            "Error: --interactive and --answer can only be used with a single spec ID.",
            file=sys.stderr,
        )
        return 1

    answers: dict[int, str] = {}
    if args.answers:
        try:
            answers = _parse_clarify_answers(args.answers)
        except ValueError as exc:
            print(f"Error: {exc}", file=sys.stderr)
            return 1

    reports: list[Any] = []
    any_error = False
    any_transitioned = False
    transitioned_ids: list[str] = []

    for sid in spec_ids:
        try:
            if args.interactive:
                initial = audit_spec_clarity(config, cwd, sid)
                if initial.markers:
                    print(
                        f"Resolving {len(initial.markers)} clarification marker(s) in {initial.spec_id}:"
                    )
                    for marker in initial.markers:
                        if marker.index in answers:
                            continue
                        ans = input(
                            f"  [{marker.index}] {marker.question} ({marker.file}:{marker.line}): "
                        ).strip()
                        if ans:
                            answers[marker.index] = ans

            if answers or args.mark_clarified:
                report = apply_clarifications(
                    config,
                    cwd,
                    sid,
                    answers=answers,
                    mark_clarified=bool(args.mark_clarified),
                )
            else:
                report = audit_spec_clarity(config, cwd, sid)
        except ClarifyError as exc:
            print(f"Error: {exc}", file=sys.stderr)
            any_error = True
            if len(spec_ids) == 1:
                return 1
            continue

        reports.append(report)
        if report.transitioned_to_clarified:
            any_transitioned = True
            transitioned_ids.append(report.spec_id)

    if any_transitioned:
        effective_locale = _resolve_active_locale(
            args, cwd, project_locale=config.locale, global_env=global_env
        )
        sync_roadmap(config, cwd, locale=effective_locale)
        settings = load_settings(cwd=cwd, global_env=global_env)
        use_remote, is_auto = _resolve_cli_remote(args, settings)
        if use_remote:
            try:
                client = IncubatorClient.from_project(config, cwd=cwd, global_env=global_env)
                specs, _ = discover_specs(config, cwd)
                by_id = {s.id: s for s in specs}
                for tid in transitioned_ids:
                    target_spec = by_id.get(tid)
                    if target_spec is not None:
                        client.upsert_roadmap(config.project, spec=target_spec)
            except IncubatorClientError as exc:
                if is_auto:
                    print(f"Warning: Auto-sync skipped: {exc}", file=sys.stderr)
                else:
                    print(f"Error: {exc}", file=sys.stderr)
                    return 1

    all_ready = (not any_error) and all(r.ready_for_clarified for r in reports)
    if args.as_json:
        if len(spec_ids) == 1 and reports:
            print(json.dumps(reports[0].model_dump(mode="json"), indent=2))
        else:
            print(
                json.dumps(
                    {
                        "count": len(reports),
                        "passed": all_ready,
                        "specs": [r.model_dump(mode="json") for r in reports],
                    },
                    indent=2,
                )
            )
        return 0 if all_ready else 1

    for idx, report in enumerate(reports):
        if idx > 0:
            print("")
        status_badge = "READY" if report.ready_for_clarified else "NEEDS CLARIFICATION"
        print(f"[{status_badge}] {report.spec_id} ({report.status}) — {report.title}")
        if report.resolved_count:
            print(f"Resolved {report.resolved_count} clarification marker(s).")
        if report.transitioned_to_clarified:
            print(f"Transitioned {report.spec_id} to status: clarified and synced roadmap.")
        if report.markers:
            print("\nOpen Clarification Markers:")
            for m in report.markers:
                print(f"  [{m.index}] {m.file}:{m.line} — {m.question}")
        if report.findings:
            non_marker = [f for f in report.findings if f.code != "needs_clarification"]
            if non_marker:
                print("\nFindings:")
                for f in non_marker:
                    loc = f"{f.file}:{f.line}" if f.line else f.file
                    print(f"  [{f.severity.upper()}] {f.code} ({loc}): {f.message}")
        elif not report.markers:
            print("No ambiguities or missing clarify dimensions found.")

    return 0 if all_ready else 1


def _cmd_inspect(
    args: argparse.Namespace,
    cwd: Path,
    *,
    global_env: Path | None = None,
) -> int:
    from spechatch.inspect_specs import InspectError, inspect_specs

    config_path = _resolve_config_path(args.config, cwd)
    try:
        config = load_project_config(config_path)
        effective_locale = _resolve_active_locale(
            args, cwd, project_locale=config.locale, global_env=global_env
        )
    except (ConfigError, LocaleError) as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1

    spec_ids = _expand_spec_ids(getattr(args, "spec_id", None))
    try:
        report = inspect_specs(
            config,
            cwd,
            spec_ids=spec_ids or None,
            kind=getattr(args, "kind", None),
            active_only=bool(getattr(args, "active_only", False)),
            strict=bool(getattr(args, "strict", False)),
            locale=effective_locale,
        )
    except (InspectError, LocaleError) as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1

    if args.as_json:
        print(json.dumps(report.model_dump(mode="json"), indent=2))
        return 0 if report.passed else 1

    badge = "PASS" if report.passed else "FAIL"
    print(
        f"[{badge}] Template inspection for {report.project} "
        f"(locale: {report.locale}, inspected: {report.specs_inspected}, "
        f"non-conforming: {report.non_conforming_count})"
    )
    for res in report.results:
        if not res.findings:
            continue
        state = "OK" if res.conforms else "DRIFT"
        print(f"\n  [{state}] {res.spec_id} ({res.kind}, {res.status}) — {res.title}")
        for f in res.findings:
            print(f"    [{f.severity.upper()}] {f.code} ({f.file}): {f.message}")
    if report.passed and all(not r.findings for r in report.results):
        print("All inspected specs conform to their configured templates.")
    return 0 if report.passed else 1


def _emit_security_output(
    serialized: str,
    output_path: str | None,
    cwd: Path,
    *,
    label: str,
) -> None:
    if output_path:
        dest = Path(output_path)
        if not dest.is_absolute():
            dest = cwd / dest
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_text(serialized + "\n", encoding="utf-8", newline="\n")
        print(f"Wrote {label} to {output_path}.")
    else:
        print(serialized)


def _cmd_security(
    args: argparse.Namespace,
    cwd: Path,
    *,
    global_env: Path | None = None,
) -> int:
    from spechatch.security_audit import (
        ALL_CATEGORIES,
        Category,
        Severity,
        run_security_audit,
    )
    from spechatch.security_scan import SecurityScanError, render_sarif, run_security_scan

    sub = getattr(args, "security_command", None)
    if sub not in ("audit", "scan"):
        print(
            "Usage: spechatch security {audit|scan} [options]",
            file=sys.stderr,
        )
        return 1

    config_path = _resolve_config_path(args.config, cwd)
    try:
        config = load_project_config(config_path)
    except ConfigError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1

    output_path: str | None = getattr(args, "output", None)
    as_sarif = bool(getattr(args, "as_sarif", False))
    as_json = bool(getattr(args, "as_json", False))

    if sub == "audit":
        raw_cat = str(getattr(args, "category", "all"))
        categories: list[Category] = (
            list(ALL_CATEGORIES) if raw_cat == "all" else [raw_cat]  # type: ignore[list-item]
        )
        fail_on: Severity = getattr(args, "fail_on", "high")

        report = run_security_audit(
            config,
            cwd,
            categories=categories,
            fail_on=fail_on,
            global_env=global_env,
        )

        if as_sarif:
            _emit_security_output(
                json.dumps(render_sarif(report), indent=2),
                output_path,
                cwd,
                label="SARIF report",
            )
            return 0 if report.passed else 1

        if as_json:
            _emit_security_output(
                json.dumps(report.model_dump(mode="json"), indent=2),
                output_path,
                cwd,
                label="JSON audit report",
            )
            return 0 if report.passed else 1

        badge = "PASS" if report.passed else "FAIL"
        print(
            f"[{badge}] Security audit for {report.project} "
            f"(scanned {report.scanned_files} file(s), fail-on: {report.fail_on})"
        )
        counts = report.summary_by_severity
        print(
            f"Summary: critical={counts.get('critical', 0)} high={counts.get('high', 0)} "
            f"medium={counts.get('medium', 0)} low={counts.get('low', 0)}"
        )
        if report.findings:
            print("\nFindings:")
            for f in report.findings:
                loc = f"{f.file}:{f.line}" if f.line is not None else f.file
                print(f"  [{f.severity.upper()}] ({f.category}) {f.code} at {loc}")
                print(f"    {f.message}")
                if f.redacted_preview:
                    print(f"    Preview: {f.redacted_preview}")
                print(f"    Remediation: {f.remediation}")
        else:
            print("No security findings detected.")
        return 0 if report.passed else 1

    # sub == "scan"
    scanner_names: list[str] | None = getattr(args, "scanners", None) or None
    include_audit = bool(getattr(args, "include_audit", False))
    scan_fail_on: Severity | None = getattr(args, "fail_on", None)
    allow_missing = bool(getattr(args, "allow_missing", False))

    try:
        with cli_spinner("Running security scanners...", cwd=cwd, global_env=global_env):
            scan_report = run_security_scan(
                config,
                cwd,
                scanner_names=scanner_names,
                include_audit=include_audit,
                fail_on=scan_fail_on,
                allow_missing=allow_missing,
                global_env=global_env,
            )
    except SecurityScanError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1

    if as_sarif:
        _emit_security_output(
            json.dumps(render_sarif(scan_report), indent=2),
            output_path,
            cwd,
            label="SARIF report",
        )
        return 0 if scan_report.passed else 1

    if as_json:
        _emit_security_output(
            json.dumps(scan_report.model_dump(mode="json"), indent=2),
            output_path,
            cwd,
            label="JSON scan report",
        )
        return 0 if scan_report.passed else 1

    badge = "PASS" if scan_report.passed else "FAIL"
    print(
        f"[{badge}] Security scan for {scan_report.project} "
        f"(scanners: {len(scan_report.scanners_run)}, fail-on: {scan_report.fail_on})"
    )
    if scan_report.scanners_run:
        for sr in scan_report.scanners_run:
            extra = f" — {sr.error}" if sr.error else f" ({sr.findings_count} finding(s))"
            print(f"  [{sr.status.upper()}] {sr.name} ({sr.format}){extra}")
    elif not scan_report.include_audit:
        print("No scanners configured under `security.scanners` in spechatch.project.yml.")
    counts = scan_report.summary_by_severity
    print(
        f"Summary: critical={counts.get('critical', 0)} high={counts.get('high', 0)} "
        f"medium={counts.get('medium', 0)} low={counts.get('low', 0)}"
    )
    if scan_report.findings:
        print("\nFindings:")
        for f in scan_report.findings:
            loc = f"{f.file}:{f.line}" if f.line is not None else f.file
            print(f"  [{f.severity.upper()}] ({f.category}) {f.code} at {loc}")
            print(f"    {f.message}")
            if f.redacted_preview:
                print(f"    Preview: {f.redacted_preview}")
            print(f"    Remediation: {f.remediation}")
    else:
        print("No security findings detected.")
    return 0 if scan_report.passed else 1


def _cmd_search(
    args: argparse.Namespace,
    cwd: Path,
) -> int:
    from spechatch.search import SearchError, format_search_text, search_repository

    config_path = _resolve_config_path(getattr(args, "config", None), cwd)
    if not config_path.is_file():
        print(
            f"Error: Configuration file not found at {config_path}. Run 'spechatch init' first.",
            file=sys.stderr,
        )
        return 1
    try:
        config = load_project_config(config_path)
    except ConfigError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1

    query = " ".join(args.query).strip()
    try:
        response = search_repository(
            config,
            cwd,
            query,
            kinds=getattr(args, "kind", None),
            statuses=getattr(args, "status", None),
            epic=getattr(args, "epic", None),
            section=getattr(args, "section", None),
            limit=int(args.limit),
        )
    except SearchError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1

    if args.json:
        print(json.dumps(response.model_dump(mode="json"), indent=2, ensure_ascii=False))
    else:
        print(format_search_text(response))
    return 0


def _cmd_ask(args: argparse.Namespace) -> int:
    from spechatch.ask import DEFAULT_LOCALE, ask_guides, format_ask_text

    query = " ".join(args.question).strip()
    if not query:
        print("Error: Please provide a non-empty question.", file=sys.stderr)
        return 1

    limit = int(args.limit)
    if limit < 1 or limit > 20:
        print("Error: --limit must be between 1 and 20.", file=sys.stderr)
        return 1

    effective_locale = args.locale or args.lang or DEFAULT_LOCALE
    timeout = args.timeout if getattr(args, "timeout", None) is not None else get_settings().timeout

    try:
        result = ask_guides(
            query,
            locale=effective_locale,
            limit=limit,
            offline=bool(args.offline),
            no_cache=bool(args.no_cache),
            timeout=float(timeout),
        )
    except ValueError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1

    if args.json:
        print(json.dumps(result.model_dump(mode="json"), indent=2, ensure_ascii=False))
    else:
        print(format_ask_text(result))
    return 0


def _cmd_understand(
    args: argparse.Namespace,
    cwd: Path,
    *,
    global_env: Path | None = None,
) -> int:
    from spechatch.understand import (
        UnderstandError,
        render_understanding_report,
        understand_spec,
    )

    config_path = _resolve_config_path(getattr(args, "config", None), cwd)
    if not config_path.is_file():
        print(
            f"Error: Configuration file not found at {config_path}. Run 'spechatch init' first.",
            file=sys.stderr,
        )
        return 1
    try:
        config = load_project_config(config_path)
    except ConfigError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1

    if bool(getattr(args, "review_package", False)):
        from spechatch.repair_loop import build_review_package, render_review_package_markdown

        try:
            pkg = build_review_package(config, cwd, args.spec_id)
        except SpecError as exc:
            print(f"Error: {exc}", file=sys.stderr)
            return 1
        as_json = bool(getattr(args, "as_json", False)) or args.format == "json"
        out_text = (
            json.dumps(pkg.model_dump(mode="json"), indent=2) + "\n"
            if as_json
            else render_review_package_markdown(pkg)
        )
        out_file = getattr(args, "output", None)
        if out_file:
            target_path = Path(out_file)
            if not target_path.is_absolute():
                target_path = cwd / target_path
            target_path.parent.mkdir(parents=True, exist_ok=True)
            target_path.write_text(out_text, encoding="utf-8")
            print(f"Wrote Human Review Package to {out_file}.")
        else:
            print(out_text, end="")
        return 0

    try:
        report = understand_spec(
            config,
            cwd,
            args.spec_id,
            include_git=not bool(getattr(args, "no_git", False)),
        )
    except UnderstandError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1

    rendered = render_understanding_report(
        report,
        audience=args.audience,
        fmt=args.format,
    )
    print(rendered, end="")
    return 0


def _cmd_hatch(
    args: argparse.Namespace,
    cwd: Path,
    *,
    global_env: Path | None = None,
) -> int:
    from spechatch.hatch import (
        HatchDiscoveryError,
        discover_brownfield_surfaces,
        hatch_candidates,
        render_hatch_discovery_text,
        render_hatch_run_text,
        select_candidates_interactively,
    )
    from spechatch.wizard import StdlibAnsiPrompter

    settings = load_settings(cwd=cwd, global_env=global_env)
    cfg_path = settings.config if settings.config.is_absolute() else cwd / settings.config
    config: ProjectConfig | None = None
    if cfg_path.is_file():
        try:
            config = load_project_config(cfg_path)
        except ConfigError as exc:
            print(f"Error: {exc}", file=sys.stderr)
            return 1

    try:
        report = discover_brownfield_surfaces(
            cwd,
            paths=list(getattr(args, "paths", None) or []) or None,
            limit=getattr(args, "limit", None),
            lang_filter=getattr(args, "lang_filter", None),
            project_name=config.project if config is not None else None,
        )
    except HatchDiscoveryError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1

    write_mode = bool(
        getattr(args, "write", False)
        or getattr(args, "hatch_all", False)
        or getattr(args, "interactive", False)
    )
    as_json = bool(getattr(args, "as_json", False))
    dry_run = bool(getattr(args, "dry_run", False))

    if not write_mode:
        if as_json:
            print(json.dumps(report.model_dump(mode="json"), indent=2))
        else:
            print(render_hatch_discovery_text(report), end="")
        return 0

    if config is None:
        print(
            "Error: spechatch.project.yml not found. Run 'spechatch setup wizard' or 'spechatch init' first.",
            file=sys.stderr,
        )
        return 1

    selected = list(report.candidates)
    if bool(getattr(args, "interactive", False)) and selected:
        selected = select_candidates_interactively(selected, StdlibAnsiPrompter())

    authors = [settings.author] if settings.author else None
    run_report = hatch_candidates(
        config,
        cwd,
        selected,
        dry_run=dry_run,
        force=bool(getattr(args, "force", False)),
        epic_id=getattr(args, "epic_id", None),
        authors=authors,
        locale=getattr(args, "lang", None),
    )
    if as_json:
        print(json.dumps(run_report.model_dump(mode="json"), indent=2))
    else:
        print(render_hatch_run_text(run_report), end="")
    return 0


def _cmd_setup(
    args: argparse.Namespace,
    cwd: Path,
    *,
    global_env: Path | None = None,
) -> int:
    from spechatch.wizard import (
        DefaultsPrompter,
        StdlibAnsiPrompter,
        WizardPrompter,
        run_setup_wizard,
    )

    sub = getattr(args, "setup_command", None) or "wizard"
    if sub == "summarize":
        from spechatch.setup_summary import (
            collect_setup_summary,
            render_setup_summary_json,
            render_setup_summary_markdown,
            render_setup_summary_text,
        )

        config_path = _resolve_config_path(args.config, cwd)
        try:
            summary = collect_setup_summary(
                cwd,
                config_path=config_path,
                global_env=global_env,
                mcp_profile=str(getattr(args, "profile", "full") or "full"),
            )
        except ConfigError as exc:
            print(f"Error: {exc}", file=sys.stderr)
            return 1

        fmt = str(getattr(args, "format", "text") or "text")
        if fmt == "json":
            rendered = render_setup_summary_json(summary)
        elif fmt == "markdown":
            rendered = render_setup_summary_markdown(summary)
        else:
            rendered = render_setup_summary_text(summary)

        out_path = getattr(args, "output", None)
        if out_path:
            raw_out = Path(out_path)
            target = raw_out if raw_out.is_absolute() else (cwd / raw_out)
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text(rendered, encoding="utf-8", newline="\n")
            try:
                rel = target.resolve().relative_to(cwd.resolve()).as_posix()
            except ValueError:
                rel = target.as_posix()
            print(f"Wrote setup summary ({fmt}) to {rel}.")
        else:
            print(rendered, end="")
        return 0

    if sub == "self-update":
        from spechatch.self_update import (
            SelfUpdateError,
            build_self_update_plan,
            execute_self_update,
            render_self_update_plan_text,
        )

        settings = load_settings(cwd=cwd, global_env=global_env)
        cli_timeout = getattr(args, "timeout", None)
        eff_timeout = float(cli_timeout) if cli_timeout is not None else float(settings.timeout)
        dry_run = bool(getattr(args, "dry_run", False))
        use_yes = bool(getattr(args, "yes", False))
        check_only = bool(getattr(args, "check", False))
        as_json = bool(getattr(args, "as_json", False))

        try:
            plan = build_self_update_plan(
                current_version=_get_version(),
                timeout=eff_timeout,
                dry_run=dry_run,
            )
        except SelfUpdateError as exc:
            print(f"Error: {exc}", file=sys.stderr)
            return 1

        if check_only:
            if as_json:
                print(json.dumps(plan.model_dump(mode="json"), indent=2))
            else:
                print(render_self_update_plan_text(plan), end="")
            return 2 if plan.update_available else 0

        if not plan.update_available or dry_run:
            if as_json:
                print(json.dumps(plan.model_dump(mode="json"), indent=2))
            else:
                print(render_self_update_plan_text(plan), end="")
            return 0

        if plan.editable_checkout:
            if as_json:
                print(json.dumps(plan.model_dump(mode="json"), indent=2))
            else:
                print(render_self_update_plan_text(plan), end="", file=sys.stderr)
            return 1

        if not use_yes:
            if not bool(getattr(sys.stdin, "isatty", lambda: False)()):
                print(
                    "Error: 'spechatch setup self-update' requires an interactive terminal "
                    "(pass --yes to execute or --dry-run to preview).",
                    file=sys.stderr,
                )
                return 1
            cmd_preview = " ".join(plan.upgrade_command or [])
            confirm_prompter = StdlibAnsiPrompter()
            try:
                approved = confirm_prompter.confirm(
                    f"Upgrade spechatch {plan.current_version} -> {plan.latest_version} "
                    f"via '{cmd_preview}'?",
                    default=True,
                )
            except (KeyboardInterrupt, EOFError):
                print("\nSelf-update cancelled.", file=sys.stderr)
                return 130
            if not approved:
                print("Self-update cancelled.")
                return 0

        try:
            rc = execute_self_update(plan)
        except SelfUpdateError as exc:
            print(f"Error: {exc}", file=sys.stderr)
            return 1

        if rc != 0:
            print(
                f"Error: upgrade command exited with code {rc}.",
                file=sys.stderr,
            )
            return 1

        plan.executed = True
        if as_json:
            print(json.dumps(plan.model_dump(mode="json"), indent=2))
        else:
            print(render_self_update_plan_text(plan), end="")
        return 0

    if sub != "wizard":
        print(
            f"Error: unknown setup subcommand '{sub}'. Available: self-update, summarize, wizard.",
            file=sys.stderr,
        )
        return 1

    use_yes = bool(getattr(args, "yes", False))
    dry_run = bool(getattr(args, "dry_run", False))
    lang = getattr(args, "lang", None)

    if use_yes:
        prompter: WizardPrompter = DefaultsPrompter()
    else:
        if not bool(getattr(sys.stdin, "isatty", lambda: False)()):
            print(
                "Error: 'spechatch setup wizard' requires an interactive terminal "
                "(pass --yes for non-interactive defaults).",
                file=sys.stderr,
            )
            return 1
        prompter = StdlibAnsiPrompter()

    try:
        run_setup_wizard(
            cwd,
            prompter=prompter,
            dry_run=dry_run,
            yes=use_yes,
            lang=lang,
            global_env=global_env,
        )
    except (KeyboardInterrupt, EOFError):
        print("\nSetup cancelled.", file=sys.stderr)
        return 130
    except (ConfigError, LocaleError, SecretError, OSError, ValueError) as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1

    return 0


def _cmd_ci(
    args: argparse.Namespace,
    cwd: Path,
    *,
    global_env: Path | None = None,
) -> int:
    from spechatch.ci_init import (
        CIInitError,
        build_ci_summary,
        render_ci_summary_markdown,
        write_ci_workflow,
    )

    action = getattr(args, "ci_action", None)
    if action == "init":
        config_path = _resolve_config_path(args.config, cwd)
        config = None
        if config_path.is_file():
            try:
                config = load_project_config(config_path)
            except ConfigError as exc:
                print(f"Error: {exc}", file=sys.stderr)
                return 1

        branches = tuple(b.strip() for b in (args.branches or "").split(",") if b.strip()) or (
            "main",
            "develop",
        )
        out_path = Path(args.path) if args.path else None
        try:
            written, content = write_ci_workflow(
                cwd,
                config,
                provider=args.provider,
                path=out_path,
                branches=branches,
                python_version=args.python_version,
                with_remote=not bool(args.no_remote),
                with_pr_comment=not bool(args.no_pr_comment),
                force=bool(args.force),
                dry_run=bool(args.dry_run),
            )
        except CIInitError as exc:
            print(f"Error: {exc}", file=sys.stderr)
            return 1

        if args.dry_run:
            print(content, end="")
            return 0

        try:
            rel = written.resolve().relative_to(cwd.resolve()).as_posix()
        except ValueError:
            rel = written.as_posix()
        print(f"Wrote GitHub Actions workflow to {rel}.")
        return 0

    if action == "summary":
        config_path = _resolve_config_path(args.config, cwd)
        try:
            config = load_project_config(config_path)
        except ConfigError as exc:
            print(f"Error: {exc}", file=sys.stderr)
            return 1

        effective_locale = _resolve_active_locale(
            args,
            cwd,
            project_locale=config.locale,
            global_env=global_env,
        )
        summary = build_ci_summary(
            config,
            cwd,
            base_ref=args.base_ref,
            check_roadmap=not bool(args.no_roadmap),
            locale=effective_locale,
        )
        if args.as_json:
            output_text = json.dumps(summary.model_dump(mode="json"), indent=2) + "\n"
        else:
            output_text = render_ci_summary_markdown(summary)

        if args.output:
            raw_out = Path(args.output)
            target = raw_out if raw_out.is_absolute() else (cwd / raw_out)
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text(output_text, encoding="utf-8", newline="\n")
        else:
            print(output_text, end="")

        return 0 if summary.passed else 1

    print("Error: specify 'init' or 'summary' after 'spechatch ci'.", file=sys.stderr)
    return 1


def _cmd_changelog(args: argparse.Namespace, cwd: Path) -> int:
    config_path = _resolve_config_path(args.config, cwd)
    try:
        config = load_project_config(config_path)
    except ConfigError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1

    output_path: Path | None = None
    if args.output:
        raw_out = Path(args.output)
        output_path = raw_out if raw_out.is_absolute() else (cwd / raw_out)

    base_dir = output_path.parent if output_path is not None else cwd

    try:
        report = build_changelog(
            config,
            cwd,
            version=args.version,
            include_unreleased=bool(args.include_unreleased),
            base_dir=base_dir,
        )
    except ChangelogError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1

    if args.as_json:
        print(json.dumps(report.to_dict(), indent=2))
        return 0

    rendered = render_changelog_markdown(report, single_version=bool(args.version))
    if output_path is not None:
        write_changelog(output_path, rendered)
        try:
            rel = output_path.resolve().relative_to(cwd.resolve()).as_posix()
        except ValueError:
            rel = output_path.as_posix()
        print(f"Wrote {rel} ({len(report.versions)} release(s)).")
        return 0

    print(rendered, end="")
    return 0


def _cmd_retro(args: argparse.Namespace, cwd: Path) -> int:
    from datetime import date as _date

    from spechatch.retro import build_retro_report, render_retro_markdown, render_retro_text
    from spechatch.roadmap_summary import parse_since_window

    config_path = _resolve_config_path(args.config, cwd)
    try:
        config = load_project_config(config_path)
    except ConfigError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1

    if args.since and args.date_from:
        print("Error: --since and --from cannot be used together.", file=sys.stderr)
        return 1

    parsed_from: _date | None = None
    parsed_to: _date | None = None
    try:
        if args.since:
            parsed_from = parse_since_window(args.since)
        elif args.date_from:
            parsed_from = _date.fromisoformat(args.date_from)
        if args.date_to:
            parsed_to = _date.fromisoformat(args.date_to)
    except ValueError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1

    report = build_retro_report(
        config,
        cwd,
        date_from=parsed_from,
        date_to=parsed_to,
        epic_id=args.epic,
    )

    fmt = args.output_format
    if fmt == "json":
        rendered = report.model_dump_json(indent=2) + "\n"
    elif fmt == "text":
        rendered = render_retro_text(report)
    else:
        rendered = render_retro_markdown(report)

    if args.output:
        out_path = Path(args.output)
        if not out_path.is_absolute():
            out_path = cwd / out_path
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_text(rendered, encoding="utf-8")
        print(f"Wrote retrospective report to {out_path}")
        return 0

    print(rendered, end="")
    return 0


def _cmd_git(args: argparse.Namespace, cwd: Path) -> int:
    from spechatch.git_pr import GitPrError, generate_pr_content

    if args.git_action != "pr":
        print("Error: specify a git subcommand (e.g. 'spechatch git pr').", file=sys.stderr)
        return 1

    config_path = _resolve_config_path(args.config, cwd)
    config: ProjectConfig | None = None
    if args.config is not None or config_path.is_file():
        try:
            config = load_project_config(config_path)
        except ConfigError as exc:
            print(f"Error: {exc}", file=sys.stderr)
            return 1

    auto_check_override: bool | None = False if args.no_auto_check else None
    try:
        result = generate_pr_content(
            cwd,
            config=config,
            from_branch=args.from_branch,
            to_branch=args.to_branch,
            template_path=args.template,
            auto_check_override=auto_check_override,
            locale=getattr(args, "lang", None),
        )
    except (GitPrError, LocaleError) as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1

    if args.as_json:
        rendered = result.model_dump_json(indent=2) + "\n"
    else:
        show_title = bool(args.title) or (not args.title and not args.description)
        show_description = bool(args.description) or (not args.title and not args.description)
        if show_title and show_description:
            rendered = f"# {result.title}\n\n{result.description}"
        elif show_title:
            rendered = f"{result.title}\n"
        else:
            rendered = result.description

    if args.output:
        out_path = Path(args.output)
        if not out_path.is_absolute():
            out_path = cwd / out_path
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_text(rendered, encoding="utf-8", newline="\n")
        return 0

    sys.stdout.write(rendered)
    return 0


def _cmd_estimate(args: argparse.Namespace, cwd: Path) -> int:
    from spechatch.estimate import (
        EstimateError,
        build_calibration_anchors,
        clear_spec_estimate,
        estimate_spec_from_tasks,
        set_spec_estimate,
    )

    config_path = _resolve_config_path(args.config, cwd)
    try:
        config = load_project_config(config_path)
    except ConfigError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1

    target = args.target.strip()
    if target.lower() == "calibrate":
        report = build_calibration_anchors(config, cwd)
        if args.as_json:
            print(report.model_dump_json(indent=2))
            return 0
        if report.total_estimated_done == 0:
            print(
                "No completed specs have Fibonacci estimates yet. "
                "Record your first anchor with: spechatch estimate <SPEC_ID> <1|2|3|5|8|13|21>"
            )
            return 0
        print(f"Calibration anchors ({report.total_estimated_done} completed spec(s)):")
        for card, anchors in report.anchors_by_card.items():
            print(f"\n  [{card} pts]")
            for a in anchors:
                ver = f" (v{a.version.lstrip('v')})" if a.version else ""
                print(f"    - {a.id} ({a.kind}){ver}: {a.title}")
        return 0

    try:
        if target.lower() == "clear":
            if not args.points:
                print(
                    "Error: specify a spec ID to clear (e.g. 'spechatch estimate clear 000145').",
                    file=sys.stderr,
                )
                return 1
            result = clear_spec_estimate(config, cwd, args.points)
        elif args.clear:
            result = clear_spec_estimate(config, cwd, target)
        elif args.from_tasks:
            result = estimate_spec_from_tasks(config, cwd, target)
        else:
            if not args.points:
                print(
                    "Error: provide a Fibonacci estimate (1, 2, 3, 5, 8, 13, 21), "
                    "--from-tasks, or --clear.",
                    file=sys.stderr,
                )
                return 1
            try:
                pts = int(args.points)
            except ValueError:
                print(
                    f"Error: invalid Fibonacci estimate '{args.points}'. "
                    "Allowed deck: [1, 2, 3, 5, 8, 13, 21].",
                    file=sys.stderr,
                )
                return 1
            result = set_spec_estimate(config, cwd, target, pts)
    except EstimateError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1

    if not args.no_sync:
        sync_roadmap(config, cwd)

    if args.as_json:
        print(result.model_dump_json(indent=2))
        return 0

    if result.estimate is None:
        print(f"Cleared estimate on {result.spec_id} ({result.path}).")
    else:
        extra = f" (rolled up from {result.raw_task_sum} task pts)" if result.raw_task_sum else ""
        print(f"Set estimate on {result.spec_id} to {result.estimate} pts{extra} ({result.path}).")
        if result.split_recommended:
            print(
                f"Warning: {result.spec_id} is estimated at {result.estimate} pts (>= 13). "
                "Consider splitting it into smaller atomic specs before implementation."
            )
    return 0


def _cmd_resolve(args: argparse.Namespace, cwd: Path, *, global_env: Path | None = None) -> int:
    config_path = _resolve_config_path(args.config, cwd)
    try:
        config = load_project_config(config_path)
        active_locale = _resolve_active_locale(
            args, cwd, project_locale=config.locale, global_env=global_env
        )
    except (ConfigError, LocaleError) as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1

    try:
        report = resolve_conflicts(
            config,
            cwd,
            keep_paths=list(args.keep or []),
            dry_run=bool(args.dry_run),
            locale=active_locale,
        )
    except SpecError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1

    if args.as_json:
        print(json.dumps(report.model_dump(), indent=2))
        return 0 if report.passed else 1

    prefix = "[dry-run] " if report.dry_run else ""
    if report.clean:
        print(f"{prefix}No duplicate spec IDs or roadmap conflicts found.")
        return 0

    for action in report.renumbered:
        verb = "Would renumber" if report.dry_run else "Renumbered"
        print(
            f"{prefix}{verb} duplicate {action.old_id} -> {action.new_id} "
            f"({action.old_path} -> {action.new_path}; kept {action.kept_path})"
        )

    if report.roadmap_resolved:
        reason = "conflict markers cleared" if report.roadmap_had_conflicts else "synced"
        verb = "Would regenerate" if report.dry_run else "Regenerated"
        print(f"{prefix}{verb} {config.paths.roadmap_file} ({reason}).")

    if report.prose_conflicts:
        print(
            f"{prefix}Unresolved Git prose conflict markers found (left untouched — resolve manually):",
            file=sys.stderr,
        )
        for path in report.prose_conflicts:
            print(f"  - {path}", file=sys.stderr)
        return 1

    return 0


def _cmd_doctor(args: argparse.Namespace, cwd: Path, *, global_env: Path | None = None) -> int:
    from spechatch.doctor import DEFAULT_TOKEN_BUDGET, render_token_budget_table

    raw_budget = getattr(args, "token_budget", None)
    include_tokens = bool(getattr(args, "tokens", False)) or raw_budget is not None
    token_budget = DEFAULT_TOKEN_BUDGET if raw_budget is None else int(raw_budget)
    if token_budget < 1:
        print("Error: --token-budget must be a positive integer (>= 1).", file=sys.stderr)
        return 1

    cfg_path = _resolve_config_path(args.config, cwd) if args.config else None
    with cli_spinner(
        "Running workspace & Incubator diagnostics...",
        cwd=cwd,
        global_env=global_env,
        enabled=not bool(args.skip_remote),
    ):
        report = run_doctor(
            cwd,
            config_path=cfg_path,
            global_env=global_env,
            skip_remote=bool(args.skip_remote),
            timeout=float(args.timeout),
            strict=bool(args.strict),
            include_tokens=include_tokens,
            token_budget=token_budget,
            stdout_encoding=_ORIGINAL_STDOUT_ENCODING,
        )
    if args.as_json:
        print(json.dumps(report.model_dump(), indent=2))
        return 0 if report.passed else 1

    for check in report.checks:
        tag = {"ok": "OK  ", "warn": "WARN", "error": "FAIL"}[check.status]
        print(f"[{tag}] {check.name:13s} {check.summary}")
        if check.hint:
            print(f"       -> {check.hint}")

    if report.token_budget is not None:
        print(render_token_budget_table(report.token_budget))

    verdict = "PASSED" if report.passed else "FAILED"
    print(
        f"Doctor {verdict}: {len(report.checks)} check(s), "
        f"{report.error_count} error(s), {report.warn_count} warning(s)."
    )
    return 0 if report.passed else 1


def _cmd_mcp(args: argparse.Namespace, cwd: Path, *, global_env: Path | None = None) -> int:
    cfg_path = Path(args.config) if args.config else None
    try:
        run_mcp_server(
            cwd,
            config_path=cfg_path,
            global_env=global_env,
            transport=args.transport,
            host=args.host,
            port=args.port,
            profile=args.profile,
        )
    except MCPServerError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1
    return 0


def _cmd_healthcheck(
    args: argparse.Namespace,
    cwd: Path,
    *,
    global_env: Path | None = None,
) -> int:
    settings = load_settings(cwd=cwd, global_env=global_env)
    as_json = bool(getattr(args, "as_json", False))

    if getattr(args, "db_only", False):
        try:
            from spechatch.incubator.database import ping_database
        except ImportError:
            msg = (
                "Incubator dependencies are not installed. "
                "Install them with 'uv sync --extra incubator' or 'pip install spechatch[incubator]'."
            )
            if as_json:
                print(json.dumps({"ok": False, "mode": "db", "error": msg}, indent=2))
            else:
                print(f"Error: {msg}", file=sys.stderr)
            return 1

        with cli_spinner("Pinging Incubator database...", cwd=cwd, global_env=global_env):
            ok, latency_ms, err = ping_database(settings.effective_database_url)
        payload = {
            "ok": ok,
            "mode": "db",
            "db_status": "ok" if ok else "error",
            "db_latency_ms": latency_ms,
            "db_error": err,
        }
        if as_json:
            print(json.dumps(payload, indent=2))
        elif ok:
            print(f"[OK] Database ping succeeded ({latency_ms:.2f} ms)")
        else:
            print(f"[ERROR] Database ping failed ({latency_ms:.2f} ms): {err}", file=sys.stderr)
        return 0 if ok else 1

    client = IncubatorClient(
        base_url=settings.url,
        api_key=settings.effective_api_key,
        timeout=float(getattr(args, "timeout", 15.0)),
    )
    try:
        with cli_spinner(
            f"Checking Incubator health at {settings.url}...",
            cwd=cwd,
            global_env=global_env,
        ):
            data = client.health()
    except IncubatorClientError as exc:
        payload = {
            "ok": False,
            "mode": "http",
            "status": "unreachable",
            "url": settings.url,
            "error": str(exc),
        }
        if as_json:
            print(json.dumps(payload, indent=2))
        else:
            print(f"[UNREACHABLE] Incubator at {settings.url}: {exc}", file=sys.stderr)
        return 1

    is_ok = data.get("status") == "ok" and data.get("db_status", "ok") == "ok"
    result = {"ok": is_ok, "mode": "http", **data}
    if as_json:
        print(json.dumps(result, indent=2))
    elif is_ok:
        print(
            f"[OK] Incubator {data.get('url', settings.url)} "
            f"(v{data.get('version', '?')}, auth_enabled={data.get('auth_enabled')}, "
            f"http={data.get('http_latency_ms', 0):.2f} ms, "
            f"db={data.get('db_status', 'ok')} {data.get('db_latency_ms', 0):.2f} ms)"
        )
    else:
        print(
            f"[DEGRADED] Incubator {data.get('url', settings.url)} "
            f"(db={data.get('db_status', 'error')} {data.get('db_latency_ms', 0):.2f} ms): "
            f"{data.get('db_error') or 'database probe failed'}",
            file=sys.stderr,
        )
    return 0 if is_ok else 1


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="spechatch",
        description="Spec-Driven Development incubator CLI.",
        formatter_class=_GroupedCommandHelpFormatter,
    )
    parser.add_argument(
        "--version",
        action="version",
        version=f"%(prog)s {_get_version()}",
    )
    parser.add_argument(
        "--config",
        default=None,
        help="Path to spechatch.project.yml (overrides SPECHATCH_CONFIG).",
    )
    parser.add_argument(
        "--lang",
        default=None,
        help=(
            f"Locale for generated templates and roadmap ({', '.join(SUPPORTED_LOCALES)}; "
            "overrides SPECHATCH_LOCALE and spechatch.project.yml)."
        ),
    )
    parser.add_argument(
        "--timeout",
        dest="global_timeout",
        type=float,
        default=None,
        metavar="SECONDS",
        help="HTTP timeout in seconds for Incubator requests (overrides SPECHATCH_TIMEOUT; default: 30).",
    )

    subparsers = parser.add_subparsers(
        dest="command",
        title=argparse.SUPPRESS,
        metavar="<command>",
    )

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

    _attach_command_descriptions(parser)
    _sort_subparsers_alphabetically(parser)
    return parser


def _cmd_sandbox(
    args: argparse.Namespace,
    cwd: Path,
    *,
    global_env: Path | None = None,
) -> int:
    del global_env
    sub = getattr(args, "sandbox_subcommand", None)
    if sub == "targets":
        targets_info = list_sandbox_targets()
        if getattr(args, "as_json", False):
            print(
                json.dumps(
                    {"targets": [t.model_dump(mode="json") for t in targets_info]},
                    indent=2,
                )
            )
            return 0
        for item in targets_info:
            caps = [
                f"fs={'yes' if item.supports_filesystem else 'no'}",
                f"net-domains={'yes' if item.supports_network_domains else 'no'}",
                f"env-deny={'yes' if item.supports_env_deny else 'no'}",
            ]
            paths = ", ".join(item.output_paths)
            print(f"  {item.target:12s}  {paths}  ({', '.join(caps)})")
            print(f"                {item.notes}")
        return 0

    if sub not in ("compile", "sync"):
        print(
            "Error: specify 'compile', 'sync', or 'targets' after 'spechatch sandbox'.",
            file=sys.stderr,
        )
        return 1

    config_path = _resolve_config_path(args.config, cwd)
    try:
        config = load_project_config(config_path)
    except ConfigError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1

    check_only = bool(getattr(args, "check", False))
    dry_run = bool(getattr(args, "dry_run", False))
    include_global = bool(getattr(args, "include_global", False))
    cli_targets = list(getattr(args, "target", None) or [])

    try:
        report = compile_sandbox_policies(
            config,
            cwd,
            targets=cli_targets or None,
            dry_run=dry_run,
            check_only=check_only,
            include_global=include_global,
        )
    except SandboxError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1

    if getattr(args, "as_json", False):
        payload = {
            "enabled": report.enabled,
            "targets": list(report.targets),
            "dry_run": report.dry_run,
            "drift_count": report.drift_count,
            "warnings": list(report.warnings),
            "files": [
                {
                    "target": f.target,
                    "path": f.display_path,
                    "action": f.action,
                    "global_scope": f.global_scope,
                    "warnings": list(f.warnings),
                    "diff": f.diff,
                }
                for f in report.files
            ],
        }
        print(json.dumps(payload, indent=2))
    else:
        prefix = "[dry-run] " if (dry_run and not check_only) else ""
        if not report.files:
            for warn in report.warnings:
                print(warn)
        else:
            for compiled in report.files:
                print(f"{prefix}{compiled.action:14s} {compiled.display_path} ({compiled.target})")
                if dry_run and compiled.diff:
                    print(
                        compiled.diff,
                        end="" if compiled.diff.endswith("\n") else "\n",
                    )
            for warn in report.warnings:
                print(f"Warning: {warn}", file=sys.stderr)

    if check_only and report.drift_count > 0:
        if not getattr(args, "as_json", False):
            print(
                f"Sandbox drift detected in {report.drift_count} file(s). "
                "Run 'spechatch sandbox compile' to update.",
                file=sys.stderr,
            )
        return 1
    return 0


def _attach_command_descriptions(parser: argparse.ArgumentParser) -> None:
    """Attach rich descriptions from COMMAND_DOCS to every top-level subparser for `--help`."""
    for action in parser._actions:
        if isinstance(action, argparse._SubParsersAction) and isinstance(action.choices, dict):
            for cmd_name, sub_parser in action.choices.items():
                if isinstance(sub_parser, argparse.ArgumentParser) and cmd_name in COMMAND_DOCS:
                    if not sub_parser.description:
                        sub_parser.description = COMMAND_DOCS[cmd_name].description


def _sort_subparsers_alphabetically(parser: argparse.ArgumentParser) -> None:
    """Sort argparse subcommands alphabetically in both usage choices and help listings."""
    for action in parser._actions:
        if isinstance(action, argparse._SubParsersAction):
            if isinstance(action.choices, dict):
                sorted_choices = dict(sorted(action.choices.items(), key=lambda kv: kv[0]))
                action.choices = sorted_choices
                action._name_parser_map = sorted_choices
            action._choices_actions.sort(key=lambda item: item.dest)
            for sub in action.choices.values():
                if isinstance(sub, argparse.ArgumentParser):
                    _sort_subparsers_alphabetically(sub)


def run_cli(
    argv: Sequence[str] | None = None,
    *,
    cwd: Path | None = None,
    global_env: Path | None = None,
) -> int:
    """Execute the spechatch CLI and return an exit status code."""
    parser = build_parser()
    args = parser.parse_args(list(argv) if argv is not None else None)
    work_dir = (cwd or Path.cwd()).resolve()

    effective_timeout: float | None = getattr(args, "test_timeout", None)
    if effective_timeout is None:
        effective_timeout = getattr(args, "global_timeout", None)
    if effective_timeout is not None and effective_timeout <= 0:
        print("Error: --timeout must be a positive number of seconds.", file=sys.stderr)
        return 1

    with override_client_timeout(effective_timeout):
        return _dispatch_cli(args, parser, work_dir, global_env=global_env)


def _dispatch_cli(
    args: argparse.Namespace,
    parser: argparse.ArgumentParser,
    work_dir: Path,
    *,
    global_env: Path | None = None,
) -> int:
    """Dispatch parsed CLI arguments to the matching subcommand handler."""

    if args.command == "init":
        return _cmd_init(args, work_dir, global_env=global_env)
    if args.command == "man":
        return _cmd_man(args, parser, work_dir)
    if args.command == "completion":
        return _cmd_completion(args, parser)
    if args.command == "doctor":
        return _cmd_doctor(args, work_dir, global_env=global_env)
    if args.command == "mcp":
        return _cmd_mcp(args, work_dir, global_env=global_env)
    if args.command in ("healthcheck", "ping"):
        return _cmd_healthcheck(args, work_dir, global_env=global_env)
    if args.command == "constitute":
        return _cmd_constitute(args, work_dir, global_env=global_env)
    if args.command == "create":
        return _cmd_create(args, work_dir, global_env=global_env)
    if args.command in ("skills", "rules", "agents"):
        return _cmd_agent_group(args.command, args, work_dir)
    if args.command == "new":
        return _cmd_new(args, work_dir, global_env=global_env)
    if args.command == "link":
        return _cmd_link(args, work_dir, global_env=global_env)
    if args.command == "promote":
        return _cmd_promote(args, work_dir, global_env=global_env)
    if args.command == "step":
        return _cmd_step(args, work_dir, global_env=global_env)
    if args.command == "transition":
        return _cmd_transition(args, work_dir, global_env=global_env)
    if args.command == "install-hooks":
        return _cmd_install_hooks(args, work_dir)
    if args.command == "verify":
        return _cmd_verify(args, work_dir, global_env=global_env)
    if args.command == "attest":
        return _cmd_attest(args, work_dir)
    if args.command == "board":
        return _cmd_board(args, work_dir, global_env=global_env)
    if args.command == "version":
        return _cmd_version(args, work_dir, global_env=global_env)
    if args.command == "incubator":
        return _cmd_incubator(args, work_dir, global_env=global_env)
    if args.command == "changelog":
        return _cmd_changelog(args, work_dir)
    if args.command == "retro":
        return _cmd_retro(args, work_dir)
    if args.command == "git":
        return _cmd_git(args, work_dir)
    if args.command == "estimate":
        return _cmd_estimate(args, work_dir)
    if args.command == "ci":
        return _cmd_ci(args, work_dir, global_env=global_env)
    if args.command == "clarify":
        return _cmd_clarify(args, work_dir, global_env=global_env)
    if args.command == "inspect":
        return _cmd_inspect(args, work_dir, global_env=global_env)
    if args.command == "resolve":
        return _cmd_resolve(args, work_dir, global_env=global_env)
    if args.command == "bootstrap":
        return _cmd_bootstrap(args, work_dir, global_env=global_env)
    if args.command == "config":
        return _cmd_config(args, work_dir)
    if args.command == "serve":
        return _cmd_serve(args)
    if args.command == "admin":
        return _cmd_admin(args)
    if args.command == "approve":
        return _cmd_approve(args, work_dir, global_env=global_env)
    if args.command == "revise":
        return _cmd_revise(args, work_dir, global_env=global_env)
    if args.command == "claim":
        return _cmd_claim(args, work_dir, global_env=global_env)
    if args.command == "epic":
        return _cmd_epic(args, work_dir, global_env=global_env)
    if args.command == "context":
        return _cmd_context(args, work_dir, global_env=global_env)
    if args.command == "sync":
        return _cmd_sync(args, work_dir, global_env=global_env)
    if args.command == "test":
        return _cmd_test(args, work_dir, global_env=global_env)
    if args.command == "status":
        return _cmd_status(args, work_dir, global_env=global_env)
    if args.command == "decisions":
        return _cmd_decisions(args, work_dir, global_env=global_env)
    if args.command == "lessons":
        return _cmd_lessons(args, work_dir, global_env=global_env)
    if args.command == "revalidate":
        return _cmd_revalidate(args, work_dir)
    if args.command == "roadmap":
        return _cmd_roadmap(args, work_dir, global_env=global_env)
    if args.command == "secret":
        return _cmd_secret(args, work_dir, global_env=global_env)
    if args.command == "sandbox":
        return _cmd_sandbox(args, work_dir, global_env=global_env)
    if args.command == "security":
        return _cmd_security(args, work_dir, global_env=global_env)
    if args.command == "hatch":
        return _cmd_hatch(args, work_dir, global_env=global_env)
    if args.command == "search":
        return _cmd_search(args, work_dir)
    if args.command == "ask":
        return _cmd_ask(args)
    if args.command == "understand":
        return _cmd_understand(args, work_dir, global_env=global_env)
    if args.command == "setup":
        return _cmd_setup(args, work_dir, global_env=global_env)
    if args.command == "webhook":
        return _cmd_webhook(args, work_dir, global_env=global_env)

    parser.print_help()
    return 0


_ORIGINAL_STDOUT_ENCODING: str | None = None


def configure_windows_stdio(*, is_windows: bool | None = None) -> str | None:
    """Safely reconfigure stdout/stderr to UTF-8 on Windows while preserving original encoding."""
    global _ORIGINAL_STDOUT_ENCODING
    if _ORIGINAL_STDOUT_ENCODING is None:
        _ORIGINAL_STDOUT_ENCODING = getattr(sys.stdout, "encoding", None)
    windows = (os.name == "nt") if is_windows is None else is_windows
    if not windows:
        return _ORIGINAL_STDOUT_ENCODING
    for stream in (sys.stdout, sys.stderr):
        reconfigure = getattr(stream, "reconfigure", None)
        if callable(reconfigure):
            try:
                reconfigure(encoding="utf-8", errors="replace")
            except (AttributeError, ValueError, OSError):
                pass
    return _ORIGINAL_STDOUT_ENCODING


def main() -> None:
    """Console script entrypoint."""
    configure_windows_stdio()
    raise SystemExit(run_cli())
