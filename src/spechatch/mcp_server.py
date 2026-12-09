"""Native Model Context Protocol (MCP) server and toolset for spechatch."""

from __future__ import annotations

import json
import os
import signal
import sys
import threading
from pathlib import Path
from typing import Any, Literal

from spechatch.client import IncubatorClient, IncubatorClientError, make_idempotency_key
from spechatch.config import ConfigError, ProjectConfig, load_project_config
from spechatch.decisions import collect_decisions
from spechatch.doctor import run_doctor
from spechatch.i18n import LocaleError, resolve_locale
from spechatch.junit import (
    JUnitParseError,
    attribute_cases_to_specs,
    detect_git_commit_and_branch,
    run_configured_runners,
)
from spechatch.roadmap import render_roadmap, sync_roadmap
from spechatch.settings import load_settings
from spechatch.specs import (
    SpecError,
    _resolve_effective_counter,
    append_revision_delta,
    compute_constitution_hash,
    create_spec,
    discover_specs,
    next_local_counter_value,
    promote_spec,
    slugify,
)
from spechatch.verify import VerifyError, verify_repository
from spechatch.versioning import VersionError, bump_project_version, detect_project_version


class MCPServerError(Exception):
    """Raised when MCP dependencies are missing or server configuration fails."""


class SpechatchMCPToolset:
    """Local-first + optional Incubator MCP tool and resource handlers."""

    def __init__(
        self,
        cwd: Path,
        *,
        config_path: Path | None = None,
        global_env: Path | None = None,
    ) -> None:
        self.cwd = cwd.resolve()
        self.config_path = config_path
        self.global_env = global_env

    def _load_config(self) -> ProjectConfig:
        if self.config_path is not None:
            cfg_path = (
                self.config_path
                if self.config_path.is_absolute()
                else (self.cwd / self.config_path)
            )
        else:
            settings = load_settings(cwd=self.cwd, global_env=self.global_env)
            cfg_path = (
                settings.config if settings.config.is_absolute() else (self.cwd / settings.config)
            )
        return load_project_config(cfg_path)

    def _resolve_locale(self, config: ProjectConfig, override: str | None = None) -> str:
        env_locale = load_settings(cwd=self.cwd, global_env=self.global_env).locale
        return resolve_locale(
            cli_lang=override,
            env_locale=env_locale,
            project_locale=config.locale,
        )

    def _client(self, config: ProjectConfig) -> IncubatorClient:
        return IncubatorClient.from_project(config, cwd=self.cwd, global_env=self.global_env)

    def _resolve_remote(self, remote: bool | None) -> tuple[bool, bool]:
        """Return `(use_remote, is_implicit_auto)` honoring explicit arg over SPECHATCH_INCUBATOR_AUTO_SYNC."""
        if remote is not None:
            return remote, False
        auto = bool(load_settings(cwd=self.cwd, global_env=self.global_env).incubator_auto_sync)
        return auto, auto

    # ------------------------------------------------------------------
    # Resources
    # ------------------------------------------------------------------

    def read_constitution(self) -> str:
        """Return the project's `constitution.md` contents."""
        config = self._load_config()
        const_path = self.cwd / config.paths.constitution_file
        if not const_path.is_file():
            return (
                f"Constitution file not found at '{config.paths.constitution_file}'. "
                "Run 'spechatch constitute' to create it."
            )
        return const_path.read_text(encoding="utf-8")

    def read_roadmap(self) -> str:
        """Return `specs/ROADMAP.md` (or render dynamically from specs on disk)."""
        config = self._load_config()
        roadmap_path = self.cwd / config.paths.roadmap_file
        if roadmap_path.is_file():
            return roadmap_path.read_text(encoding="utf-8")
        specs, _ = discover_specs(config, self.cwd)
        return render_roadmap(config, specs, self.cwd, locale=self._resolve_locale(config))

    def read_config(self) -> str:
        """Return normalized `spechatch.project.yml` as formatted JSON."""
        config = self._load_config()
        return json.dumps(config.model_dump(mode="json"), indent=2)

    # ------------------------------------------------------------------
    # Local-first tools
    # ------------------------------------------------------------------

    def context(
        self,
        *,
        spec_id: str | None = None,
        remote: bool | None = None,
    ) -> dict[str, Any]:
        """Return local orientation context and optional live Incubator context."""
        try:
            config = self._load_config()
        except ConfigError as exc:
            return {"error": str(exc)}

        use_remote, is_auto = self._resolve_remote(remote)
        specs, parse_errors = discover_specs(config, self.cwd)
        const_hash = compute_constitution_hash(config, self.cwd)
        active_specs = [
            {
                "id": s.id,
                "kind": s.kind,
                "title": s.title,
                "status": s.status,
                "epic_id": s.epic_id,
                "version": s.version,
                "tasks_done": s.tasks_done,
                "tasks_total": s.tasks_total,
            }
            for s in specs
            if (defn := config.statuses.definitions.get(s.status)) is None
            or defn.category in ("open", "active")
        ]

        matched = next((s for s in specs if s.id == spec_id), None) if spec_id else None
        target_files = [*matched.files, *matched.contracts] if matched is not None else None
        active_decisions_entries = collect_decisions(
            specs,
            status="active",
            target_spec_files=target_files,
        )
        active_decisions: list[dict[str, Any]] = []
        for entry in active_decisions_entries:
            dec_payload: dict[str, Any] = {
                "id": entry.id,
                "spec_id": entry.spec_id,
                "choice": entry.choice,
                "rejected": entry.rejected,
                "reason": entry.reason,
                "scope": entry.scope,
            }
            if entry.matches_spec_scope is not None:
                dec_payload["matches_spec_scope"] = entry.matches_spec_scope
            active_decisions.append(dec_payload)

        result: dict[str, Any] = {
            "project": config.project,
            "mode": config.mode,
            "locale": self._resolve_locale(config),
            "constitution_file": config.paths.constitution_file,
            "constitution_hash": const_hash,
            "total_specs": len(specs),
            "active_specs": active_specs,
            "active_decisions": active_decisions,
            "parse_errors": parse_errors,
        }

        if matched is not None:
            result["spec"] = {
                "id": matched.id,
                "kind": matched.kind,
                "title": matched.title,
                "status": matched.status,
                "epic_id": matched.epic_id,
                "depends_on": matched.depends_on,
                "version": matched.version,
                "tasks_done": matched.tasks_done,
                "tasks_total": matched.tasks_total,
                "path": str(matched.path),
            }

        if use_remote:
            try:
                client = self._client(config)
                result["remote"] = client.get_context(config.project, spec_id=spec_id)
                if is_auto:
                    result["auto_synced"] = True
            except IncubatorClientError as exc:
                if is_auto:
                    result["auto_synced"] = False
                    result["warning"] = f"Auto-sync skipped: {exc}"
                else:
                    result["remote_error"] = str(exc)

        return result

    def list_specs(
        self,
        *,
        kind: str | None = None,
        status: str | None = None,
    ) -> dict[str, Any]:
        """List discovered specs on disk, optionally filtered by kind or status."""
        try:
            config = self._load_config()
        except ConfigError as exc:
            return {"error": str(exc)}

        specs, parse_errors = discover_specs(config, self.cwd)
        filtered = [
            s
            for s in specs
            if (kind is None or s.kind == kind) and (status is None or s.status == status)
        ]
        items = []
        for s in filtered:
            try:
                rel = s.path.relative_to(self.cwd).as_posix()
            except ValueError:
                rel = s.path.as_posix()
            items.append(
                {
                    "id": s.id,
                    "kind": s.kind,
                    "title": s.title,
                    "status": s.status,
                    "epic_id": s.epic_id,
                    "depends_on": s.depends_on,
                    "version": s.version,
                    "tasks_done": s.tasks_done,
                    "tasks_total": s.tasks_total,
                    "path": rel,
                }
            )
        return {"count": len(items), "specs": items, "parse_errors": parse_errors}

    def new_spec(
        self,
        *,
        kind: str,
        title: str,
        epic_id: str | None = None,
        depends_on: list[str] | None = None,
        version: str | None = None,
        author: str | None = None,
        offline: bool = False,
        remote: bool | None = None,
        locale: str | None = None,
    ) -> dict[str, Any]:
        """Scaffold a new spec locally or with remote atomic ID allocation."""
        try:
            config = self._load_config()
            active_locale = self._resolve_locale(config, override=locale)
        except (ConfigError, LocaleError) as exc:
            return {"error": str(exc)}

        use_remote, is_auto = self._resolve_remote(remote)
        raw_author = (
            author
            if author is not None
            else load_settings(cwd=self.cwd, global_env=self.global_env).author
        )
        authors = [raw_author.strip()] if raw_author and raw_author.strip() else []
        explicit_id: str | None = None
        remote_client: IncubatorClient | None = None
        warning: str | None = None

        if use_remote and not offline:
            if kind not in config.paths.kinds:
                valid = ", ".join(config.paths.kinds.keys())
                return {"error": f"Unknown spec kind '{kind}'. Valid kinds: {valid}"}
            eff_name, counter_cfg = _resolve_effective_counter(config, kind)
            local_specs, _ = discover_specs(config, self.cwd)
            local_floor = next_local_counter_value(config, kind, local_specs)
            candidate_client = self._client(config)
            idem_key = make_idempotency_key(
                config.project,
                kind,
                slugify(title),
                authors[0] if authors else "",
            )
            try:
                alloc = candidate_client.allocate_id(
                    config.project,
                    counter_name=eff_name,
                    prefix=counter_cfg.prefix or "",
                    start=local_floor,
                    pad=counter_cfg.pad if counter_cfg.pad is not None else 6,
                    step=counter_cfg.step if counter_cfg.step is not None else 1,
                    idempotency_key=idem_key,
                )
                explicit_id = str(alloc["id"])
                remote_client = candidate_client
            except IncubatorClientError as exc:
                if is_auto:
                    warning = f"Auto-sync skipped (created locally): {exc}"
                else:
                    return {"error": str(exc)}

        try:
            record = create_spec(
                config,
                self.cwd,
                kind=kind,
                title=title,
                epic_id=epic_id,
                depends_on=depends_on,
                version=version,
                authors=authors,
                offline=offline,
                explicit_id=explicit_id,
                locale=active_locale,
            )
        except SpecError as exc:
            return {"error": str(exc)}

        synced_remote = False
        if remote_client is not None:
            try:
                remote_client.upsert_roadmap(
                    config.project,
                    spec=record,
                    constitution_hash=compute_constitution_hash(config, self.cwd),
                )
                synced_remote = True
            except IncubatorClientError as exc:
                warning = f"Created local spec but failed to upsert roadmap: {exc}"

        try:
            rel_path = record.path.relative_to(self.cwd).as_posix()
        except ValueError:
            rel_path = record.path.as_posix()

        payload: dict[str, Any] = {
            "id": record.id,
            "kind": record.kind,
            "title": record.title,
            "status": record.status,
            "locale": active_locale,
            "path": rel_path,
        }
        if is_auto and not offline:
            payload["auto_synced"] = synced_remote
        if warning:
            payload["warning"] = warning
        return payload

    def step(self, *, spec_id: str, remote: bool | None = None) -> dict[str, Any]:
        """Report tasks.md completion progress for a spec and optionally sync remotely."""
        try:
            config = self._load_config()
        except ConfigError as exc:
            return {"error": str(exc)}

        use_remote, is_auto = self._resolve_remote(remote)
        specs, _ = discover_specs(config, self.cwd)
        matched = next((s for s in specs if s.id == spec_id), None)
        if matched is None:
            return {"error": f"Spec '{spec_id}' not found."}

        synced_remote = False
        warning: str | None = None
        if use_remote:
            try:
                client = self._client(config)
                client.upsert_roadmap(
                    config.project,
                    spec=matched,
                    constitution_hash=compute_constitution_hash(config, self.cwd),
                )
                synced_remote = True
            except IncubatorClientError as exc:
                if is_auto:
                    warning = f"Auto-sync skipped: {exc}"
                else:
                    return {"error": str(exc)}

        result: dict[str, Any] = {
            "id": matched.id,
            "kind": matched.kind,
            "status": matched.status,
            "tasks_done": matched.tasks_done,
            "tasks_total": matched.tasks_total,
            "synced_remote": synced_remote,
        }
        if warning:
            result["warning"] = warning
        return result

    def verify(
        self,
        *,
        staged: bool = False,
        run_linked: bool = False,
        check_roadmap: bool = True,
    ) -> dict[str, Any]:
        """Run repository spec validation, roadmap drift, and optional staged drift checks."""
        try:
            config = self._load_config()
            active_locale = self._resolve_locale(config)
            report = verify_repository(
                config,
                self.cwd,
                staged=staged,
                run_linked=run_linked,
                check_roadmap=check_roadmap,
                locale=active_locale,
            )
            return report.model_dump(mode="json")
        except (ConfigError, LocaleError, SpecError, VerifyError) as exc:
            return {"error": str(exc)}

    def roadmap_sync(
        self,
        *,
        dry_run: bool = False,
        remote: bool | None = None,
        prune: bool = False,
        locale: str | None = None,
    ) -> dict[str, Any]:
        """Deterministically sync `specs/ROADMAP.md`, optionally upsert specs, and prune orphaned remote rows."""
        try:
            config = self._load_config()
            active_locale = self._resolve_locale(config, override=locale)
        except (ConfigError, LocaleError) as exc:
            return {"error": str(exc)}

        use_remote, is_auto = self._resolve_remote(remote)
        if prune and not use_remote:
            return {
                "error": "prune=True requires Incubator sync (pass remote=True or enable SPECHATCH_INCUBATOR_AUTO_SYNC=true)."
            }
        roadmap_path, changed, diff_text = sync_roadmap(
            config,
            self.cwd,
            dry_run=dry_run,
            locale=active_locale,
        )
        try:
            rel_path = roadmap_path.relative_to(self.cwd).as_posix()
        except ValueError:
            rel_path = roadmap_path.as_posix()

        result: dict[str, Any] = {
            "path": rel_path,
            "changed": changed,
            "dry_run": dry_run,
            "locale": active_locale,
        }
        if dry_run and diff_text:
            result["diff"] = diff_text

        if use_remote:
            specs, _ = discover_specs(config, self.cwd)
            if dry_run:
                result["would_upsert"] = len(specs)
                if prune:
                    try:
                        client = self._client(config)
                        result["reconcile"] = client.reconcile(config, specs, dry_run=True)
                    except IncubatorClientError as exc:
                        return {"error": str(exc)}
            else:
                try:
                    client = self._client(config)
                    const_hash = compute_constitution_hash(config, self.cwd)
                    bulk_res = client.upsert_roadmap_bulk(
                        config.project,
                        specs=specs,
                        constitution_hash=const_hash,
                    )
                    result["upserted"] = int(bulk_res.get("total", len(specs)))
                    result["created"] = int(bulk_res.get("created", 0))
                    result["updated"] = int(bulk_res.get("updated", 0))
                    result["unchanged"] = int(bulk_res.get("unchanged", 0))
                    if prune:
                        result["reconcile"] = client.reconcile(config, specs, dry_run=False)
                    if is_auto:
                        result["auto_synced"] = True
                except IncubatorClientError as exc:
                    if is_auto and not prune:
                        result["auto_synced"] = False
                        result["warning"] = f"Auto-sync skipped: {exc}"
                    else:
                        return {"error": str(exc)}

        return result

    # ------------------------------------------------------------------
    # Remote Incubator coordination tools
    # ------------------------------------------------------------------

    def claim(
        self,
        *,
        spec_id: str,
        ttl_seconds: int = 1800,
        force: bool = False,
        release: bool = False,
    ) -> dict[str, Any]:
        """Acquire, renew, or release a soft TTL lease for a spec on the Incubator."""
        try:
            config = self._load_config()
            client = self._client(config)
            if release:
                return client.release_claim(config.project, spec_id)
            return client.claim_spec(
                config.project,
                spec_id,
                ttl_seconds=ttl_seconds,
                force=force,
            )
        except (ConfigError, IncubatorClientError) as exc:
            return {"error": str(exc)}

    def revise(
        self,
        *,
        spec_id: str,
        summary: str,
        added: list[str] | None = None,
        modified: list[str] | None = None,
        removed: list[str] | None = None,
        no_local_delta: bool = False,
    ) -> dict[str, Any]:
        """Open a living revision with a Change Delta on the Incubator."""
        try:
            config = self._load_config()
            client = self._client(config)
            res = client.revise_spec(
                config.project,
                spec_id,
                summary=summary,
                added=added or [],
                modified=modified or [],
                removed=removed or [],
            )
        except (ConfigError, IncubatorClientError) as exc:
            return {"error": str(exc)}

        if not no_local_delta:
            specs, _ = discover_specs(config, self.cwd)
            matched = next((s for s in specs if s.id == spec_id), None)
            if matched is not None:
                append_revision_delta(
                    matched,
                    rev=int(res["rev"]),
                    summary=summary,
                    added=added or [],
                    modified=modified or [],
                    removed=removed or [],
                )
        return res

    def epic_status(self, *, epic_id: str) -> dict[str, Any]:
        """Query live roll-up progress for an epic from the Incubator."""
        try:
            config = self._load_config()
            return self._client(config).get_epic_progress(config.project, epic_id)
        except (ConfigError, IncubatorClientError) as exc:
            return {"error": str(exc)}

    def epic_next(self, *, epic_id: str) -> dict[str, Any]:
        """Query unblocked, unleased child specs ready for dispatch under an epic."""
        try:
            config = self._load_config()
            return self._client(config).get_epic_next(config.project, epic_id)
        except (ConfigError, IncubatorClientError) as exc:
            return {"error": str(exc)}

    def healthcheck(
        self,
        *,
        db_only: bool = False,
        timeout: float = 15.0,
    ) -> dict[str, Any]:
        """Probe Incubator HTTP health (server + DB) or ping the database directly."""
        settings = load_settings(cwd=self.cwd, global_env=self.global_env)
        if db_only:
            try:
                from spechatch.incubator.database import ping_database
            except ImportError:
                return {
                    "ok": False,
                    "mode": "db",
                    "error": (
                        "Incubator dependencies are not installed. "
                        "Install them with 'uv sync --extra incubator' or 'pip install spechatch[incubator]'."
                    ),
                }
            ok, latency_ms, err = ping_database(settings.effective_database_url)
            return {
                "ok": ok,
                "mode": "db",
                "db_status": "ok" if ok else "error",
                "db_latency_ms": latency_ms,
                "db_error": err,
            }

        client = IncubatorClient(
            base_url=settings.url,
            api_key=settings.effective_api_key,
            timeout=timeout,
        )
        try:
            data = client.health()
            is_ok = data.get("status") == "ok" and data.get("db_status", "ok") == "ok"
            return {"ok": is_ok, "mode": "http", **data}
        except IncubatorClientError as exc:
            return {
                "ok": False,
                "mode": "http",
                "status": "unreachable",
                "url": settings.url,
                "error": str(exc),
            }

    def test_run(
        self,
        *,
        runner: str | None = None,
        commit: str | None = None,
        branch: str | None = None,
        remote: bool | None = None,
    ) -> dict[str, Any]:
        """Run configured test runners into JUnit XML, attribute to specs, and optionally ingest health."""
        try:
            config = self._load_config()
        except ConfigError as exc:
            return {"error": str(exc)}

        use_remote, is_auto = self._resolve_remote(remote)
        try:
            cases, runner_errors, any_failed = run_configured_runners(
                config, self.cwd, runner_filter=runner
            )
        except JUnitParseError as exc:
            return {"error": str(exc)}

        specs, _ = discover_specs(config, self.cwd)
        attributions = attribute_cases_to_specs(cases, specs)
        regressed = [a.spec_id for a in attributions if a.failed_count > 0]
        healthy = [a.spec_id for a in attributions if a.failed_count == 0 and a.executed_count > 0]

        result: dict[str, Any] = {
            "passed": not (any_failed or bool(runner_errors) or bool(regressed)),
            "cases_executed": len(cases),
            "specs_attributed": len(attributions),
            "healthy_spec_ids": healthy,
            "regressed_spec_ids": regressed,
            "attributions": [a.model_dump() for a in attributions],
            "runner_errors": runner_errors,
        }

        if use_remote and attributions:
            auto_commit, auto_branch = detect_git_commit_and_branch(self.cwd)
            commit_sha = commit or auto_commit
            branch_name = branch or auto_branch
            try:
                client = self._client(config)
                ingested = client.ingest_tests(
                    config.project,
                    commit_sha=commit_sha,
                    branch=branch_name,
                    results=[a.model_dump() for a in attributions],
                )
                result["ingested"] = ingested
                if is_auto:
                    result["auto_synced"] = True
            except IncubatorClientError as exc:
                if is_auto:
                    result["auto_synced"] = False
                    result["warning"] = f"Auto-sync skipped: {exc}"
                else:
                    return {"error": str(exc)}

        return result

    def promote(
        self,
        *,
        spec_id: str,
        to_kind: str = "spec",
        title: str | None = None,
        epic_id: str | None = None,
        depends_on: list[str] | None = None,
        version: str | None = None,
        author: str | None = None,
        force: bool = False,
        remote: bool | None = None,
    ) -> dict[str, Any]:
        """Promote a brainstorm or nice-to-have spec to a full spec or epic."""
        try:
            config = self._load_config()
            locale = self._resolve_locale(config)
        except (ConfigError, LocaleError) as exc:
            return {"error": str(exc)}

        use_remote, is_auto = self._resolve_remote(remote)
        settings = load_settings(cwd=self.cwd, global_env=self.global_env)
        effective_author = author or settings.author
        authors = [effective_author] if effective_author else None

        explicit_id: str | None = None
        remote_client: IncubatorClient | None = None
        remote_warning: str | None = None
        if use_remote:
            remote_client = self._client(config)
            counter_name, counter_cfg = _resolve_effective_counter(config, to_kind)
            prefix = counter_cfg.prefix if counter_cfg.prefix is not None else ""
            pad = counter_cfg.pad if counter_cfg.pad is not None else 6
            step = counter_cfg.step if counter_cfg.step is not None else 1
            local_specs, _ = discover_specs(config, self.cwd)
            start = next_local_counter_value(config, to_kind, local_specs)
            idem_key = make_idempotency_key(
                config.project, f"promote-{to_kind}", spec_id, title or ""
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
                    remote_warning = f"Auto-sync skipped remote ID allocation: {exc}"
                    remote_client = None
                else:
                    return {"error": f"Failed to allocate remote ID: {exc}"}

        try:
            source, target = promote_spec(
                config,
                self.cwd,
                spec_id,
                to_kind=to_kind,
                title=title,
                epic_id=epic_id,
                depends_on=depends_on,
                version=version,
                authors=authors,
                explicit_id=explicit_id,
                force=force,
                locale=locale,
            )
        except SpecError as exc:
            return {"error": str(exc)}

        sync_roadmap(config, self.cwd, dry_run=False, locale=locale)

        remote_synced = False
        if remote_client is not None:
            try:
                remote_client.upsert_roadmap(config.project, spec=source)
                remote_client.upsert_roadmap(config.project, spec=target)
                remote_synced = True
            except IncubatorClientError as exc:
                remote_warning = f"Promoted locally but failed to sync to incubator: {exc}"

        try:
            rel_path = target.path.relative_to(self.cwd).as_posix()
        except ValueError:
            rel_path = str(target.path)

        payload: dict[str, Any] = {
            "source_id": source.id,
            "source_status": source.status,
            "id": target.id,
            "kind": target.kind,
            "title": target.title,
            "status": target.status,
            "path": rel_path,
            "remote_synced": remote_synced,
        }
        if remote_warning:
            payload["warning"] = remote_warning
        return payload

    def doctor(
        self,
        *,
        skip_remote: bool = False,
        timeout: float = 5.0,
        strict: bool = False,
    ) -> dict[str, Any]:
        """Run a full workspace diagnostic audit (config, specs, hooks, agents, secrets, incubator)."""
        report = run_doctor(
            self.cwd,
            config_path=self.config_path,
            global_env=self.global_env,
            skip_remote=skip_remote,
            timeout=timeout,
            strict=strict,
        )
        return report.model_dump()

    def version(
        self,
        *,
        action: Literal["show", "bump"] = "show",
        target: str = "patch",
        scheme: Literal["semver", "calver"] = "semver",
        pre: str | None = None,
        files: list[str] | None = None,
        dry_run: bool = False,
        no_lock: bool = False,
        remote: bool | None = None,
    ) -> dict[str, Any]:
        """Inspect or bump the project's version locally or atomically via the Incubator."""
        use_remote, is_auto = self._resolve_remote(remote)

        if action == "show":
            try:
                info = detect_project_version(self.cwd, extra_files=files)
            except VersionError as exc:
                return {"error": str(exc)}

            out: dict[str, Any] = info.to_dict()
            if use_remote:
                try:
                    config = self._load_config()
                    client = self._client(config)
                    rem = client.get_project_version(config.project)
                    remote_ver = rem.get("current_version")
                    out["remote_version"] = remote_ver
                    out["drifted"] = bool(remote_ver and remote_ver != info.version)
                    if is_auto:
                        out["auto_synced"] = True
                except (ConfigError, IncubatorClientError) as exc:
                    if is_auto:
                        out["auto_synced"] = False
                        out["warning"] = f"Auto-sync skipped: {exc}"
                    else:
                        return {"error": str(exc)}
            return out

        if action == "bump":
            allocated_remote: str | None = None
            remote_reused = False
            warning: str | None = None

            if use_remote and not dry_run:
                try:
                    local_info = detect_project_version(self.cwd, extra_files=files)
                except VersionError as exc:
                    return {"error": str(exc)}
                try:
                    config = self._load_config()
                    client = self._client(config)
                    rem_bump = client.bump_project_version(
                        config.project,
                        target=target,
                        scheme=scheme,
                        pre=pre,
                        local_version=local_info.version,
                    )
                    allocated_remote = str(rem_bump["current"])
                    remote_reused = bool(rem_bump.get("reused", False))
                except (ConfigError, IncubatorClientError) as exc:
                    if is_auto:
                        warning = f"Auto-sync skipped (bumped locally): {exc}"
                    else:
                        return {"error": str(exc)}

            effective_target = allocated_remote if allocated_remote is not None else target
            effective_pre = None if allocated_remote is not None else pre
            try:
                res = bump_project_version(
                    self.cwd,
                    target=effective_target,
                    scheme=scheme,
                    pre=effective_pre,
                    extra_files=files,
                    dry_run=dry_run,
                    no_lock=no_lock,
                )
            except VersionError as exc:
                return {"error": str(exc)}

            payload = res.to_dict()
            payload["remote_allocated"] = allocated_remote is not None
            if allocated_remote is not None:
                payload["reused"] = remote_reused
            if is_auto and not dry_run:
                payload["auto_synced"] = allocated_remote is not None
            if warning:
                payload["warning"] = warning
            return payload

        return {"error": f"Unknown action '{action}'. Expected 'show' or 'bump'."}

    def clarify(
        self,
        spec_id: str,
        *,
        answers: dict[str, str] | None = None,
        mark_clarified: bool = False,
        remote: bool | None = None,
    ) -> dict[str, Any]:
        """Audit a spec for ambiguities, optionally resolve markers, and promote to clarified."""
        from spechatch.clarify import ClarifyError, apply_clarifications, audit_spec_clarity

        try:
            config = self._load_config()
        except ConfigError as exc:
            return {"error": str(exc)}

        parsed_answers: dict[int, str] = {}
        if answers:
            for k, v in answers.items():
                try:
                    parsed_answers[int(k)] = str(v)
                except ValueError:
                    return {"error": f"Invalid marker key '{k}'; expected 1-based integer string."}

        try:
            if parsed_answers or mark_clarified:
                report = apply_clarifications(
                    config,
                    self.cwd,
                    spec_id,
                    answers=parsed_answers,
                    mark_clarified=mark_clarified,
                )
            else:
                report = audit_spec_clarity(config, self.cwd, spec_id)
        except ClarifyError as exc:
            return {"error": str(exc)}

        payload = report.model_dump(mode="json")
        if report.transitioned_to_clarified:
            sync_roadmap(config, self.cwd, locale=self._resolve_locale(config))
            use_remote, is_auto = self._resolve_remote(remote)
            if use_remote:
                try:
                    client = self._client(config)
                    specs, _ = discover_specs(config, self.cwd)
                    target = next((s for s in specs if s.id == report.spec_id), None)
                    if target is not None:
                        client.upsert_roadmap(config.project, spec=target)
                    if is_auto:
                        payload["auto_synced"] = True
                except IncubatorClientError as exc:
                    if is_auto:
                        payload["auto_synced"] = False
                        payload["warning"] = f"Auto-sync skipped: {exc}"
                    else:
                        return {"error": str(exc)}
        return payload

    def security_audit(
        self,
        *,
        category: Literal["all", "secrets", "ai-rules", "workspace", "ci"] = "all",
        fail_on: Literal["critical", "high", "medium", "low"] = "high",
    ) -> dict[str, Any]:
        """Run deterministic Layer 1 SDD & AI-agent security audit across the workspace."""
        from spechatch.security_audit import ALL_CATEGORIES, Category, run_security_audit

        try:
            config = self._load_config()
        except ConfigError as exc:
            return {"error": str(exc)}

        categories: list[Category] = list(ALL_CATEGORIES) if category == "all" else [category]
        report = run_security_audit(
            config,
            self.cwd,
            categories=categories,
            fail_on=fail_on,
            global_env=self.global_env,
        )
        return report.model_dump(mode="json")

    def security_scan(
        self,
        *,
        scanners: list[str] | None = None,
        include_audit: bool = False,
        fail_on: Literal["critical", "high", "medium", "low"] | None = None,
        allow_missing: bool = False,
    ) -> dict[str, Any]:
        """Run configured external security scanners from spechatch.project.yml."""
        from spechatch.security_scan import SecurityScanError, run_security_scan

        try:
            config = self._load_config()
        except ConfigError as exc:
            return {"error": str(exc)}

        try:
            report = run_security_scan(
                config,
                self.cwd,
                scanner_names=scanners,
                include_audit=include_audit,
                fail_on=fail_on,
                allow_missing=allow_missing,
                global_env=self.global_env,
            )
        except SecurityScanError as exc:
            return {"error": str(exc)}
        return report.model_dump(mode="json")

    def inspect(
        self,
        *,
        spec_id: str | None = None,
        kind: str | None = None,
        active_only: bool = False,
        strict: bool = False,
        locale: str | None = None,
    ) -> dict[str, Any]:
        """Inspect one or all specs for structural conformance against configured templates."""
        from spechatch.inspect_specs import InspectError, inspect_specs

        try:
            config = self._load_config()
            effective_locale = self._resolve_locale(config, locale)
            report = inspect_specs(
                config,
                self.cwd,
                spec_id=spec_id,
                kind=kind,
                active_only=active_only,
                strict=strict,
                locale=effective_locale,
            )
        except (ConfigError, InspectError, LocaleError) as exc:
            return {"error": str(exc)}
        return report.model_dump(mode="json")


def _load_mcp_server_class() -> type[Any]:
    """Import MCPServer (mcp>=2) with fallback to FastMCP (mcp 1.x)."""
    try:
        from mcp.server.mcpserver import MCPServer

        return MCPServer
    except ImportError:
        pass
    try:
        from mcp.server.fastmcp import FastMCP  # type: ignore[attr-defined]

        return FastMCP  # type: ignore[no-any-return]
    except ImportError as exc:
        raise MCPServerError(
            "MCP server dependencies are not installed. "
            "Install them with 'uv sync --extra mcp' or 'pip install spechatch[mcp]'."
        ) from exc


def _tool_annotations(
    *,
    read_only: bool,
    destructive: bool,
    idempotent: bool,
    open_world: bool,
) -> Any:
    """Build an MCP `ToolAnnotations` object with all four explicit boolean hints (mcp 1.x & 2.x safe)."""
    from mcp.types import ToolAnnotations

    return ToolAnnotations.model_validate(
        {
            "readOnlyHint": read_only,
            "destructiveHint": destructive,
            "idempotentHint": idempotent,
            "openWorldHint": open_world,
        }
    )


def create_mcp_server(
    cwd: Path,
    *,
    config_path: Path | None = None,
    global_env: Path | None = None,
) -> Any:
    """Create and configure an MCP server exposing spechatch resources and tools."""
    server_cls = _load_mcp_server_class()
    toolset = SpechatchMCPToolset(cwd, config_path=config_path, global_env=global_env)
    mcp = server_cls("spechatch")

    @mcp.resource("spechatch://constitution")
    def resource_constitution() -> str:
        """Read the project's Phase 0 constitution.md guardrails."""
        return toolset.read_constitution()

    @mcp.resource("spechatch://roadmap")
    def resource_roadmap() -> str:
        """Read the deterministic specs/ROADMAP.md table."""
        return toolset.read_roadmap()

    @mcp.resource("spechatch://config")
    def resource_config() -> str:
        """Read normalized spechatch.project.yml configuration as JSON."""
        return toolset.read_config()

    @mcp.tool(
        annotations=_tool_annotations(
            read_only=True, destructive=False, idempotent=True, open_world=True
        )
    )
    def spechatch_context(spec_id: str | None = None, remote: bool | None = None) -> dict[str, Any]:
        """Get SDD project orientation context, constitution hash, and active specs."""
        return toolset.context(spec_id=spec_id, remote=remote)

    @mcp.tool(
        annotations=_tool_annotations(
            read_only=True, destructive=False, idempotent=True, open_world=False
        )
    )
    def spechatch_list_specs(kind: str | None = None, status: str | None = None) -> dict[str, Any]:
        """List local specifications, optionally filtered by kind or status."""
        return toolset.list_specs(kind=kind, status=status)

    @mcp.tool(
        annotations=_tool_annotations(
            read_only=False, destructive=False, idempotent=False, open_world=True
        )
    )
    def spechatch_new_spec(
        kind: str,
        title: str,
        epic_id: str | None = None,
        depends_on: list[str] | None = None,
        version: str | None = None,
        author: str | None = None,
        offline: bool = False,
        remote: bool | None = None,
        locale: str | None = None,
    ) -> dict[str, Any]:
        """Scaffold a new specification using configured counters and templates."""
        return toolset.new_spec(
            kind=kind,
            title=title,
            epic_id=epic_id,
            depends_on=depends_on,
            version=version,
            author=author,
            offline=offline,
            remote=remote,
            locale=locale,
        )

    @mcp.tool(
        annotations=_tool_annotations(
            read_only=False, destructive=False, idempotent=True, open_world=True
        )
    )
    def spechatch_step(spec_id: str, remote: bool | None = None) -> dict[str, Any]:
        """Report tasks.md progress for a spec and optionally sync to the Incubator."""
        return toolset.step(spec_id=spec_id, remote=remote)

    @mcp.tool(
        annotations=_tool_annotations(
            read_only=True, destructive=False, idempotent=True, open_world=False
        )
    )
    def spechatch_verify(
        staged: bool = False,
        run_linked: bool = False,
        check_roadmap: bool = True,
    ) -> dict[str, Any]:
        """Validate specs, roadmap drift, and optional staged spec-implementation drift."""
        return toolset.verify(
            staged=staged,
            run_linked=run_linked,
            check_roadmap=check_roadmap,
        )

    @mcp.tool(
        annotations=_tool_annotations(
            read_only=False, destructive=True, idempotent=True, open_world=True
        )
    )
    def spechatch_roadmap_sync(
        dry_run: bool = False,
        remote: bool | None = None,
        prune: bool = False,
        locale: str | None = None,
    ) -> dict[str, Any]:
        """Sync deterministic specs/ROADMAP.md, optionally upsert specs, and prune orphaned remote rows."""
        return toolset.roadmap_sync(dry_run=dry_run, remote=remote, prune=prune, locale=locale)

    @mcp.tool(
        annotations=_tool_annotations(
            read_only=False, destructive=False, idempotent=True, open_world=True
        )
    )
    def spechatch_claim(
        spec_id: str,
        ttl_seconds: int = 1800,
        force: bool = False,
        release: bool = False,
    ) -> dict[str, Any]:
        """Acquire, renew, or release a soft advisory TTL lease on the Incubator."""
        return toolset.claim(
            spec_id=spec_id,
            ttl_seconds=ttl_seconds,
            force=force,
            release=release,
        )

    @mcp.tool(
        annotations=_tool_annotations(
            read_only=False, destructive=False, idempotent=False, open_world=True
        )
    )
    def spechatch_revise(
        spec_id: str,
        summary: str,
        added: list[str] | None = None,
        modified: list[str] | None = None,
        removed: list[str] | None = None,
        no_local_delta: bool = False,
    ) -> dict[str, Any]:
        """Open a living revision with a Change Delta on the Incubator."""
        return toolset.revise(
            spec_id=spec_id,
            summary=summary,
            added=added,
            modified=modified,
            removed=removed,
            no_local_delta=no_local_delta,
        )

    @mcp.tool(
        annotations=_tool_annotations(
            read_only=True, destructive=False, idempotent=True, open_world=True
        )
    )
    def spechatch_epic_status(epic_id: str) -> dict[str, Any]:
        """Query live roll-up progress for an epic from the Incubator."""
        return toolset.epic_status(epic_id=epic_id)

    @mcp.tool(
        annotations=_tool_annotations(
            read_only=True, destructive=False, idempotent=True, open_world=True
        )
    )
    def spechatch_epic_next(epic_id: str) -> dict[str, Any]:
        """List unblocked, unleased child specs ready for parallel dispatch under an epic."""
        return toolset.epic_next(epic_id=epic_id)

    @mcp.tool(
        annotations=_tool_annotations(
            read_only=True, destructive=False, idempotent=True, open_world=True
        )
    )
    def spechatch_healthcheck(db_only: bool = False, timeout: float = 15.0) -> dict[str, Any]:
        """Check Incubator server & DB health (or ping SPECHATCH_DATABASE_URL directly)."""
        return toolset.healthcheck(db_only=db_only, timeout=timeout)

    @mcp.tool(
        annotations=_tool_annotations(
            read_only=False, destructive=False, idempotent=True, open_world=True
        )
    )
    def spechatch_test_run(
        runner: str | None = None,
        commit: str | None = None,
        branch: str | None = None,
        remote: bool | None = None,
    ) -> dict[str, Any]:
        """Run configured test runners, attribute JUnit results to specs, and optionally ingest health."""
        return toolset.test_run(
            runner=runner,
            commit=commit,
            branch=branch,
            remote=remote,
        )

    @mcp.tool(
        annotations=_tool_annotations(
            read_only=False, destructive=False, idempotent=False, open_world=True
        )
    )
    def spechatch_promote(
        spec_id: str,
        to_kind: str = "spec",
        title: str | None = None,
        epic_id: str | None = None,
        depends_on: list[str] | None = None,
        version: str | None = None,
        author: str | None = None,
        force: bool = False,
        remote: bool | None = None,
    ) -> dict[str, Any]:
        """Promote a brainstorm (BS-*) or nice-to-have (NTH-*) spec to a full spec or epic."""
        return toolset.promote(
            spec_id=spec_id,
            to_kind=to_kind,
            title=title,
            epic_id=epic_id,
            depends_on=depends_on,
            version=version,
            author=author,
            force=force,
            remote=remote,
        )

    @mcp.tool(
        annotations=_tool_annotations(
            read_only=True, destructive=False, idempotent=True, open_world=True
        )
    )
    def spechatch_doctor(
        skip_remote: bool = False,
        timeout: float = 5.0,
        strict: bool = False,
    ) -> dict[str, Any]:
        """Run a single-command health and configuration audit of this spechatch workspace."""
        return toolset.doctor(skip_remote=skip_remote, timeout=timeout, strict=strict)

    @mcp.tool(
        annotations=_tool_annotations(
            read_only=False, destructive=False, idempotent=False, open_world=True
        )
    )
    def spechatch_version(
        action: Literal["show", "bump"] = "show",
        target: str = "patch",
        scheme: Literal["semver", "calver"] = "semver",
        pre: str | None = None,
        files: list[str] | None = None,
        dry_run: bool = False,
        no_lock: bool = False,
        remote: bool | None = None,
    ) -> dict[str, Any]:
        """Inspect or bump the project's version across manifests (locally or atomically via Incubator)."""
        return toolset.version(
            action=action,
            target=target,
            scheme=scheme,
            pre=pre,
            files=files,
            dry_run=dry_run,
            no_lock=no_lock,
            remote=remote,
        )

    @mcp.tool(
        annotations=_tool_annotations(
            read_only=False, destructive=False, idempotent=True, open_world=False
        )
    )
    def spechatch_clarify(
        spec_id: str,
        answers: dict[str, str] | None = None,
        mark_clarified: bool = False,
        remote: bool | None = None,
    ) -> dict[str, Any]:
        """Audit a spec for ambiguities, optionally resolve numbered [NEEDS CLARIFICATION] markers, and promote to clarified."""
        return toolset.clarify(
            spec_id=spec_id,
            answers=answers,
            mark_clarified=mark_clarified,
            remote=remote,
        )

    @mcp.tool(
        annotations=_tool_annotations(
            read_only=True, destructive=False, idempotent=True, open_world=False
        )
    )
    def spechatch_security_audit(
        category: Literal["all", "secrets", "ai-rules", "workspace", "ci"] = "all",
        fail_on: Literal["critical", "high", "medium", "low"] = "high",
    ) -> dict[str, Any]:
        """Run deterministic Layer 1 SDD & AI-agent security audit (secrets, ai-rules, workspace, ci)."""
        return toolset.security_audit(category=category, fail_on=fail_on)

    @mcp.tool(
        annotations=_tool_annotations(
            read_only=True, destructive=False, idempotent=True, open_world=False
        )
    )
    def spechatch_security_scan(
        scanners: list[str] | None = None,
        include_audit: bool = False,
        fail_on: Literal["critical", "high", "medium", "low"] | None = None,
        allow_missing: bool = False,
    ) -> dict[str, Any]:
        """Run Layer 2 configured external security scanners from spechatch.project.yml."""
        return toolset.security_scan(
            scanners=scanners,
            include_audit=include_audit,
            fail_on=fail_on,
            allow_missing=allow_missing,
        )

    @mcp.tool(
        annotations=_tool_annotations(
            read_only=True, destructive=False, idempotent=True, open_world=False
        )
    )
    def spechatch_inspect(
        spec_id: str | None = None,
        kind: str | None = None,
        active_only: bool = False,
        strict: bool = False,
        locale: str | None = None,
    ) -> dict[str, Any]:
        """Inspect one or all specs for structural conformance against configured templates."""
        return toolset.inspect(
            spec_id=spec_id,
            kind=kind,
            active_only=active_only,
            strict=strict,
            locale=locale,
        )

    return mcp


def run_mcp_server(
    cwd: Path,
    *,
    config_path: Path | None = None,
    global_env: Path | None = None,
    transport: Literal["stdio", "streamable-http"] = "stdio",
    host: str = "127.0.0.1",
    port: int = 8788,
) -> None:
    """Start the spechatch MCP server over stdio or streamable-http."""
    mcp = create_mcp_server(
        cwd,
        config_path=config_path,
        global_env=global_env,
    )
    is_tty = sys.stdin is not None and sys.stdin.isatty()
    if transport == "stdio" and is_tty:
        print(
            "spechatch MCP server listening on stdio (waiting for MCP client; press Ctrl+C to exit).\n"
            "Tip: configure 'spechatch mcp' in your IDE's MCP config, or pass '--transport streamable-http'.",
            file=sys.stderr,
            flush=True,
        )

    prev_sigint: Any = None
    installed_sigint = False
    if transport == "stdio" and threading.current_thread() is threading.main_thread():

        def _handle_sigint(_signum: int, _frame: Any) -> None:
            if is_tty:
                print("\nspechatch MCP server stopped.", file=sys.stderr, flush=True)
            os._exit(0)

        prev_sigint = signal.signal(signal.SIGINT, _handle_sigint)
        installed_sigint = True

    try:
        if transport == "streamable-http":
            mcp.run(transport=transport, host=host, port=port)
        else:
            mcp.run(transport=transport)
    except KeyboardInterrupt:
        if is_tty:
            print("\nspechatch MCP server stopped.", file=sys.stderr, flush=True)
    finally:
        if installed_sigint:
            signal.signal(signal.SIGINT, prev_sigint)
