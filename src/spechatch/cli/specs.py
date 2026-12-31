"""Core SDD spec lifecycle CLI handlers (000150)."""

from __future__ import annotations

import argparse
import getpass as getpass  # noqa: PLC0414
import json
import sys
from pathlib import Path
from typing import Any

from spechatch.blueprint import BlueprintError, create_blueprint
from spechatch.cli._common import (
    _cli_spinner,
    _resolve_active_locale,
    _resolve_cli_remote,
    _resolve_config_path,
)
from spechatch.cli.memory import _sync_decisions_to_incubator
from spechatch.client import (
    IncubatorClient,
    IncubatorClientError,
    make_idempotency_key,
)
from spechatch.config import ConfigError, load_project_config
from spechatch.decisions import (
    collect_decisions,
)
from spechatch.epic_local import (
    LocalEpicError,
    compute_local_epic_next,
    compute_local_epic_progress,
)
from spechatch.hooks import HookError, HookPayload, run_hooks
from spechatch.i18n import LocaleError
from spechatch.justfile_gen import JustfileGenError, create_justfile
from spechatch.links import (
    LinkError,
    add_link_to_spec_file,
    parse_external_link,
)
from spechatch.makefile_gen import MakefileGenError, create_makefile
from spechatch.mcp_server import MCPServerError as MCPServerError  # noqa: PLC0414
from spechatch.mcp_server import run_mcp_server as run_mcp_server  # noqa: PLC0414
from spechatch.resolve import resolve_conflicts
from spechatch.roadmap import sync_roadmap
from spechatch.settings import load_settings
from spechatch.specs import (
    SpecError,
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
            version=getattr(args, "version", None),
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
            with _cli_spinner(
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
