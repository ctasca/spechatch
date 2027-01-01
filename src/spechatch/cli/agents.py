"""Project init, setup, config, agents, manpage, completion, ask, and hooks CLI handlers (000149)."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any, Literal

from spechatch.agent_compiler import (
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
    install_global_skills,
    list_catalog,
    list_rules,
    list_skills,
    remove_agent_packs,
    sync_rules,
    sync_skills,
)
from spechatch.cli._common import (
    INCUBATOR_COMMANDS,
    LOCAL_COMMANDS,
    _cli_spinner,
    _get_version,
    _print_asset_statuses,
    _print_config_mutation,
    _print_sync_report,
    _resolve_active_locale,
    _resolve_config_path,
)
from spechatch.client import (
    IncubatorClient,
    IncubatorClientError,
)
from spechatch.completion import (
    CompletionError,
    completion_install_tip,
    install_completion,
    render_completion_script,
)
from spechatch.config import (
    ConfigError,
    default_project_config,
    load_project_config,
    render_project_config_yaml,
)
from spechatch.config_ops import (
    add_config_list_values,
    get_config_value,
    remove_config_list_values,
    set_config_value,
    unset_config_value,
    validate_config_file,
)
from spechatch.hooks import (
    HookError,
    install_git_hooks,
    uninstall_git_hooks,
)
from spechatch.i18n import LocaleError
from spechatch.manpage import (
    ManPageError,
    install_manpages,
    render_command_manpage,
    render_markdown_reference,
    render_root_manpage,
    view_manpage,
)
from spechatch.scanner import build_config_from_scan, recommended_rule_packs, scan_repository
from spechatch.secrets import (
    SecretError,
)
from spechatch.settings import get_settings, load_settings
from spechatch.specs import (
    discover_specs,
)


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
            with _cli_spinner(f"Listing skills in {args.source}...", cwd=cwd):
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
            with _cli_spinner(f"Searching {source_label} for '{args.query}'...", cwd=cwd):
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
            with _cli_spinner(f"Installing skill '{skill_label}' from {args.source}...", cwd=cwd):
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
        with _cli_spinner("Updating installed marketplace skills...", cwd=cwd):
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

    if action == "add" and bool(getattr(args, "install_global", False)):
        if group == "rules":
            print(
                "Error: --global is supported for bundled skills only "
                "(use 'spechatch skills add <name> --global').",
                file=sys.stderr,
            )
            return 1
        raw_ide = str(getattr(args, "ide", "auto") or "auto")
        targets = tuple(t.strip() for t in raw_ide.split(",") if t.strip()) or ("auto",)
        raw_target_dir = getattr(args, "target_dir", None)
        target_dir = Path(raw_target_dir).expanduser() if raw_target_dir else None
        try:
            active_locale = _resolve_active_locale(args, cwd)
            report = install_global_skills(
                list(args.names),
                targets=targets,
                target_dir=target_dir,
                locale=active_locale,
                force=bool(getattr(args, "force", False)),
                dry_run=bool(getattr(args, "dry_run", False)),
            )
        except (AgentSyncError, LocaleError) as exc:
            print(f"Error: {exc}", file=sys.stderr)
            return 1
        _print_sync_report(report, cwd, dry_run=bool(getattr(args, "dry_run", False)))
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
