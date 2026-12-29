"""Institutional memory (constitution, links, decisions, lessons, hatch) CLI handlers (000150)."""

from __future__ import annotations

import argparse
import getpass as getpass  # noqa: PLC0414
import json
import sys
from pathlib import Path
from typing import Any

from spechatch.cli._common import (
    _resolve_active_locale,
    _resolve_cli_remote,
    _resolve_config_path,
)
from spechatch.client import (
    IncubatorClient,
    IncubatorClientError,
)
from spechatch.config import ConfigError, ProjectConfig, load_project_config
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
from spechatch.i18n import LocaleError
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
    LinkError,
    add_link_to_spec_file,
    parse_external_link,
    query_local_links,
    remove_link_from_spec_file,
)
from spechatch.mcp_server import MCPServerError as MCPServerError  # noqa: PLC0414
from spechatch.mcp_server import run_mcp_server as run_mcp_server  # noqa: PLC0414
from spechatch.scanner import scan_repository
from spechatch.settings import load_settings
from spechatch.specs import (
    SpecRecord,
    discover_specs,
)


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
