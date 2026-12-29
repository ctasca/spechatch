"""Roadmap, reporting, versioning, changelog, retro, and estimation CLI handlers (000151)."""

from __future__ import annotations

import argparse
import getpass as getpass  # noqa: PLC0414
import json
import os
import sys
from pathlib import Path
from typing import Any, Literal

from spechatch.attest import AttestError, build_truth_bundle, verify_truth_bundle
from spechatch.changelog import (
    ChangelogError,
    build_changelog,
    render_changelog_markdown,
    sync_changelog,
    write_changelog,
)
from spechatch.cli._common import (
    _cli_spinner,
    _resolve_active_locale,
    _resolve_cli_remote,
    _resolve_config_path,
)
from spechatch.cli.memory import _lesson_to_sync_payload, _sync_decisions_to_incubator
from spechatch.client import IncubatorClient, IncubatorClientError
from spechatch.config import ConfigError, ProjectConfig, load_project_config
from spechatch.decisions import collect_decisions
from spechatch.i18n import LocaleError
from spechatch.lessons import collect_lessons
from spechatch.mcp_server import MCPServerError as MCPServerError  # noqa: PLC0414
from spechatch.mcp_server import run_mcp_server as run_mcp_server  # noqa: PLC0414
from spechatch.roadmap import diff_roadmap, sync_roadmap
from spechatch.settings import load_settings
from spechatch.specs import (
    SpecError,
    compute_constitution_hash,
    discover_specs,
)
from spechatch.status_view import (
    build_status_snapshot,
    render_status_board,
    render_status_cockpit,
    render_status_graph,
    should_use_color,
    should_use_unicode,
)
from spechatch.verify import VerifyError
from spechatch.versioning import VersionError, bump_project_version, detect_project_version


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
            with _cli_spinner(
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
                with _cli_spinner(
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
