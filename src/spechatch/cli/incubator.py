"""Incubator, board, server, auth, secrets, webhooks, and MCP CLI handlers (000149)."""

from __future__ import annotations

import argparse
import getpass
import json
import os
import sys
from pathlib import Path
from typing import Any

from spechatch.cli._common import (
    _cli_spinner,
    _get_version,
    _resolve_config_path,
)
from spechatch.client import (
    IncubatorClient,
    IncubatorClientError,
)
from spechatch.config import (
    ConfigError,
    ProjectConfig,
    load_project_config,
)
from spechatch.incubator_init import IncubatorInitError, init_incubator_docker
from spechatch.mcp_server import MCPServerError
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
from spechatch.settings import get_settings, load_settings

_LOOPBACK_HOSTS: frozenset[str] = frozenset({"127.0.0.1", "localhost", "::1"})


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
            import spechatch.cli as _cli_facade

            server = _cli_facade._build_incubator_server(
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


def _cmd_mcp(args: argparse.Namespace, cwd: Path, *, global_env: Path | None = None) -> int:
    cfg_path = Path(args.config) if args.config else None
    try:
        import spechatch.cli as _cli_facade

        _cli_facade.run_mcp_server(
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

        with _cli_spinner("Pinging Incubator database...", cwd=cwd, global_env=global_env):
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
        with _cli_spinner(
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
