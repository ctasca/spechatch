"""Native Model Context Protocol (MCP) server and toolset for spechatch."""

from __future__ import annotations

import json
import os
import signal
import sys
import threading
from collections.abc import Callable
from pathlib import Path
from typing import Annotated, Any, Literal

from pydantic import Field, ValidationError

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


MCPProfile = Literal["full", "core"]
VALID_MCP_PROFILES: tuple[MCPProfile, ...] = ("full", "core")
MCP_CORE_TOOLS: frozenset[str] = frozenset(
    {
        "spechatch_context",
        "spechatch_new_spec",
        "spechatch_clarify",
        "spechatch_verify",
        "spechatch_roadmap_sync",
    }
)


def _resolve_mcp_profile(
    profile: str | None,
    *,
    cwd: Path,
    global_env: Path | None = None,
) -> MCPProfile:
    """Resolve and validate the active MCP profile (explicit arg > SPECHATCH_MCP_PROFILE > 'full')."""
    if profile is not None:
        normalized = profile.strip().lower()
        if normalized not in VALID_MCP_PROFILES:
            valid = ", ".join(VALID_MCP_PROFILES)
            raise MCPServerError(f"Invalid MCP profile '{profile}'. Expected one of: {valid}.")
        return normalized  # type: ignore[return-value]
    try:
        return load_settings(cwd=cwd, global_env=global_env).mcp_profile
    except ValidationError as exc:
        valid = ", ".join(VALID_MCP_PROFILES)
        raise MCPServerError(
            f"Invalid SPECHATCH_MCP_PROFILE setting. Expected one of: {valid}. ({exc})"
        ) from exc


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
        touched_files: list[str] | None = None,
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
        cleaned_touched = [p.strip() for p in (touched_files or []) if p and p.strip()]
        target_files: list[str] | None
        if matched is not None or cleaned_touched:
            raw_targets: list[str] = []
            if matched is not None:
                raw_targets.extend(matched.files)
                raw_targets.extend(matched.contracts)
            raw_targets.extend(cleaned_touched)
            target_files = list(dict.fromkeys(raw_targets))
        else:
            target_files = None
        active_decisions_entries = collect_decisions(
            specs,
            status="active",
            target_spec_files=target_files,
            config=config,
            cwd=self.cwd,
        )
        active_decisions: list[dict[str, Any]] = []
        for entry in active_decisions_entries:
            dec_payload: dict[str, Any] = {
                "id": entry.id,
                "source": entry.source,
                "spec_id": entry.spec_id,
                "specs": entry.specs,
                "version": entry.version,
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
                remote_ctx = client.get_context(config.project, spec_id=spec_id)
                result["remote"] = remote_ctx
                local_dec_ids = {d["id"] for d in active_decisions}
                for rdec in remote_ctx.get("active_decisions") or []:
                    did = str(rdec.get("decision_id") or "")
                    if did and did not in local_dec_ids:
                        active_decisions.append(
                            {
                                "id": did,
                                "source": "remote",
                                "spec_id": (rdec.get("specs") or [None])[0],
                                "specs": list(rdec.get("specs") or []),
                                "version": rdec.get("version"),
                                "choice": rdec.get("choice", ""),
                                "rejected": list(rdec.get("rejected") or []),
                                "reason": rdec.get("reason", ""),
                                "scope": list(rdec.get("scope") or []),
                            }
                        )
                        local_dec_ids.add(did)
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
    profile: MCPProfile | None = None,
) -> Any:
    """Create and configure an MCP server exposing spechatch resources and tools."""
    active_profile = _resolve_mcp_profile(profile, cwd=cwd, global_env=global_env)
    server_cls = _load_mcp_server_class()
    toolset = SpechatchMCPToolset(cwd, config_path=config_path, global_env=global_env)
    mcp = server_cls("spechatch")

    def _tool(
        *,
        annotations: Any,
    ) -> Callable[[Callable[..., Any]], Callable[..., Any]]:
        def _decorator(fn: Callable[..., Any]) -> Callable[..., Any]:
            if active_profile == "full" or fn.__name__ in MCP_CORE_TOOLS:
                return mcp.tool(annotations=annotations)(fn)  # type: ignore[no-any-return]
            return fn

        return _decorator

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

    @_tool(
        annotations=_tool_annotations(
            read_only=True, destructive=False, idempotent=True, open_world=True
        )
    )
    def spechatch_context(
        spec_id: Annotated[
            str | None,
            Field(
                description=(
                    "Optional spec or epic ID (e.g. '000042' or 'E-0001') to include detailed "
                    "metadata and prioritize scope-matching active architectural decisions."
                )
            ),
        ] = None,
        touched_files: Annotated[
            list[str] | None,
            Field(
                description=(
                    "Optional list of repository-relative file paths the agent is reading or "
                    "editing (e.g. ['src/auth/login.py']). Merged with any `spec_id` "
                    "files/contracts to annotate `matches_spec_scope` and sort scope-matching "
                    "active architectural decisions first."
                )
            ),
        ] = None,
        remote: Annotated[
            bool | None,
            Field(
                description=(
                    "Query the Incubator server for live remote context. Omit (null) to honor "
                    "SPECHATCH_INCUBATOR_AUTO_SYNC; set false for strictly local offline context."
                )
            ),
        ] = None,
    ) -> dict[str, Any]:
        """Orient an AI agent at the start of a session before authoring or editing code.

        Reads local `spechatch.project.yml`, constitution hash, active specs, and active
        architectural decisions (`active_decisions`, excluding superseded/deprecated entries).
        When `spec_id` or `touched_files` is supplied, annotates each active decision with
        `matches_spec_scope` and sorts relevant decisions first. Read-only; optionally fetches
        remote Incubator state. Returns JSON with `project`, `mode`, `constitution_file`,
        `constitution_hash`, `active_specs`, `active_decisions`, `parse_errors`, and optional
        `spec` / `remote` data.
        """
        return toolset.context(spec_id=spec_id, touched_files=touched_files, remote=remote)

    @_tool(
        annotations=_tool_annotations(
            read_only=True, destructive=False, idempotent=True, open_world=False
        )
    )
    def spechatch_list_specs(
        kind: Annotated[
            str | None,
            Field(
                description=(
                    "Optional spec kind filter (e.g. 'spec', 'epic', 'bugfix', 'hotfix', "
                    "'brainstorm', 'nice-to-have', 'code-review'). Omit to list all kinds."
                )
            ),
        ] = None,
        status: Annotated[
            str | None,
            Field(
                description=(
                    "Optional lifecycle status filter (e.g. 'draft', 'clarified', 'approved', "
                    "'in_progress', 'done'). Omit to list all statuses."
                )
            ),
        ] = None,
    ) -> dict[str, Any]:
        """List local specifications discovered on disk, optionally filtered by kind or status.

        Use this read-only tool to inspect the local backlog, find spec IDs, or check task
        completion counts without modifying any files or contacting the Incubator server.
        Returns JSON containing `count`, `specs` (id, kind, title, status, epic_id, version,
        tasks_done, tasks_total, path), and `parse_errors`.
        """
        return toolset.list_specs(kind=kind, status=status)

    @_tool(
        annotations=_tool_annotations(
            read_only=False, destructive=False, idempotent=False, open_world=True
        )
    )
    def spechatch_new_spec(
        kind: Annotated[
            str,
            Field(
                description=(
                    "Configured spec kind to scaffold: 'spec', 'epic', 'bugfix', 'hotfix', "
                    "'brainstorm', 'nice-to-have', or 'code-review'."
                )
            ),
        ],
        title: Annotated[
            str,
            Field(
                description=(
                    "Human-readable title for the new specification (used for heading and "
                    "kebab-case directory/file slug)."
                )
            ),
        ],
        epic_id: Annotated[
            str | None,
            Field(
                description=(
                    "Optional parent epic ID (e.g. 'E-0001') to link this spec under an epic."
                )
            ),
        ] = None,
        depends_on: Annotated[
            list[str] | None,
            Field(
                description=(
                    "Optional list of prerequisite spec IDs (e.g. ['000010', '000011']) that "
                    "must complete before this spec starts."
                )
            ),
        ] = None,
        version: Annotated[
            str | None,
            Field(
                description=(
                    "Optional target release version string (e.g. '1.2.0') recorded in YAML "
                    "frontmatter."
                )
            ),
        ] = None,
        author: Annotated[
            str | None,
            Field(
                description=(
                    "Optional author handle recorded in frontmatter `authors:` (falls back to "
                    "SPECHATCH_AUTHOR when omitted)."
                )
            ),
        ] = None,
        offline: Annotated[
            bool,
            Field(
                description=(
                    "Set true to allocate an offline DRAFT-YYYYMMDD-<slug> ID instead of a "
                    "sequential counter ID (useful when disconnected from a team Incubator)."
                )
            ),
        ] = False,
        remote: Annotated[
            bool | None,
            Field(
                description=(
                    "Allocate the ID atomically from the Incubator server and upsert to the "
                    "remote ledger. Omit to follow SPECHATCH_INCUBATOR_AUTO_SYNC."
                )
            ),
        ] = None,
        locale: Annotated[
            str | None,
            Field(
                description=(
                    "Optional BCP 47 template locale override ('en-US', 'es-ES', 'it-IT', "
                    "'fr-FR', 'de-DE'). Defaults to project/env locale."
                )
            ),
        ] = None,
    ) -> dict[str, Any]:
        """Scaffold a new specification on disk using configured counters and Markdown templates.

        Creates the spec directory or single file under `paths.specs_dir` (e.g. `specification.md`,
        `plan.md`, `tasks.md`), honoring project-local overrides in `.spechatch/templates/`.
        Mutates local filesystem and optionally allocates IDs remotely on the Incubator.
        Returns JSON with allocated `id`, `kind`, `title`, `status`, `locale`, and `path`.
        """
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

    @_tool(
        annotations=_tool_annotations(
            read_only=False, destructive=False, idempotent=True, open_world=True
        )
    )
    def spechatch_step(
        spec_id: Annotated[
            str,
            Field(
                description=(
                    "Spec ID (e.g. '000042') whose `tasks.md` checklist progress should be "
                    "evaluated and reported."
                )
            ),
        ],
        remote: Annotated[
            bool | None,
            Field(
                description=(
                    "Push updated task progress to the Incubator server. Omit to follow "
                    "SPECHATCH_INCUBATOR_AUTO_SYNC; set false for local-only reporting."
                )
            ),
        ] = None,
    ) -> dict[str, Any]:
        """Compute `tasks.md` completion progress for a spec and optionally sync to the Incubator.

        Call this after checking off tasks during implementation to track progress and trigger
        configured `on_step` hooks. When `remote` is enabled, upserts task counts and content hash
        to the Incubator ledger. Returns JSON with `spec_id`, `status`, `tasks_done`,
        `tasks_total`, and sync status.
        """
        return toolset.step(spec_id=spec_id, remote=remote)

    @_tool(
        annotations=_tool_annotations(
            read_only=True, destructive=False, idempotent=True, open_world=False
        )
    )
    def spechatch_verify(
        staged: Annotated[
            bool,
            Field(
                description=(
                    "When true, inspect currently staged Git files to detect undocumented code "
                    "drift on completed specs and emit active decision scope reminders."
                )
            ),
        ] = False,
        run_linked: Annotated[
            bool,
            Field(
                description=(
                    "When true, execute configured test runners for each spec's linked test "
                    "targets in addition to static validation (runs local test subprocesses)."
                )
            ),
        ] = False,
        check_roadmap: Annotated[
            bool,
            Field(
                description=(
                    "When true (default), verify that `specs/ROADMAP.md` matches specs on disk "
                    "with zero drift."
                )
            ),
        ] = True,
    ) -> dict[str, Any]:
        """Validate all repository specs, roadmap sync, decision integrity, and staged drift.

        Run before committing or closing a spec to catch dead test links, roadmap drift,
        duplicate/dangling decision IDs, agent compiler drift, and (with `staged=true`)
        undocumented edits to files owned by completed specs. Does not modify repository files.
        Returns JSON with `passed` (bool), `mode`, `specs_checked`, `staged_files`, and `findings`.
        """
        return toolset.verify(
            staged=staged,
            run_linked=run_linked,
            check_roadmap=check_roadmap,
        )

    @_tool(
        annotations=_tool_annotations(
            read_only=False, destructive=True, idempotent=True, open_world=True
        )
    )
    def spechatch_roadmap_sync(
        dry_run: Annotated[
            bool,
            Field(
                description=(
                    "When true, preview roadmap changes and remote prune/reconcile diffs without "
                    "writing `specs/ROADMAP.md` or mutating remote state."
                )
            ),
        ] = False,
        remote: Annotated[
            bool | None,
            Field(
                description=(
                    "Also bulk-upsert all local specs to the Incubator database ledger. Omit to "
                    "honor SPECHATCH_INCUBATOR_AUTO_SYNC; set false for local ROADMAP.md only."
                )
            ),
        ] = None,
        prune: Annotated[
            bool,
            Field(
                description=(
                    "Destructive remote cleanup (requires maintainer+ Incubator key and remote "
                    "sync): deletes orphaned remote ledger rows missing from Git and reconciles "
                    "Incubator counters to match Git."
                )
            ),
        ] = False,
        locale: Annotated[
            str | None,
            Field(
                description=(
                    "Optional BCP 47 locale override for generated roadmap headings and labels "
                    "('en-US', 'es-ES', 'it-IT', 'fr-FR', 'de-DE')."
                )
            ),
        ] = None,
    ) -> dict[str, Any]:
        """Deterministically regenerate `specs/ROADMAP.md` from disk and optionally sync remotely.

        Call after creating, updating, or completing specs so the roadmap table stays in sync and
        passes `spechatch_verify`. Writes `specs/ROADMAP.md` locally; with `remote=true` upserts
        to the Incubator, and with `prune=true` removes orphaned remote rows. Returns JSON with
        `path`, `changed`, `dry_run`, `upserted`, `created`, `updated`, and `unchanged` counts.
        """
        return toolset.roadmap_sync(dry_run=dry_run, remote=remote, prune=prune, locale=locale)

    @_tool(
        annotations=_tool_annotations(
            read_only=False, destructive=False, idempotent=True, open_world=True
        )
    )
    def spechatch_claim(
        spec_id: Annotated[
            str,
            Field(
                description=(
                    "Spec ID (e.g. '000042') to claim, renew, or release on the Incubator."
                )
            ),
        ],
        ttl_seconds: Annotated[
            int,
            Field(
                description=(
                    "Advisory lease duration in seconds (default 1800 = 30 minutes). Ignored "
                    "when `release=true`."
                )
            ),
        ] = 1800,
        force: Annotated[
            bool,
            Field(
                description=(
                    "Set true to override an active lease held by another developer or agent."
                )
            ),
        ] = False,
        release: Annotated[
            bool,
            Field(
                description=(
                    "Set true to release an existing lease early instead of acquiring or renewing."
                )
            ),
        ] = False,
    ) -> dict[str, Any]:
        """Acquire, renew, or release an advisory TTL lease on a spec via the Incubator server.

        Use in multi-developer or multi-agent teams before starting implementation to signal
        active ownership and prevent duplicate work across branches. Requires a reachable
        Incubator server (`SPECHATCH_URL`). Returns JSON with lease holder, expiry, and status.
        """
        return toolset.claim(
            spec_id=spec_id,
            ttl_seconds=ttl_seconds,
            force=force,
            release=release,
        )

    @_tool(
        annotations=_tool_annotations(
            read_only=False, destructive=False, idempotent=False, open_world=True
        )
    )
    def spechatch_revise(
        spec_id: Annotated[
            str,
            Field(
                description=(
                    "Completed spec ID (e.g. '000042') to open a living post-merge revision on."
                )
            ),
        ],
        summary: Annotated[
            str,
            Field(
                description=("Concise summary explaining why the shipped spec is being revised.")
            ),
        ],
        added: Annotated[
            list[str] | None,
            Field(
                description=("Optional list of newly added requirements or acceptance criteria.")
            ),
        ] = None,
        modified: Annotated[
            list[str] | None,
            Field(description=("Optional list of modified behaviors or updated contracts.")),
        ] = None,
        removed: Annotated[
            list[str] | None,
            Field(description=("Optional list of deprecated or removed behaviors.")),
        ] = None,
        no_local_delta: Annotated[
            bool,
            Field(
                description=(
                    "When true, record the revision only on the Incubator without appending a "
                    "`## Change Delta` section to the local Markdown spec file."
                )
            ),
        ] = False,
    ) -> dict[str, Any]:
        """Open a living revision with a structured Change Delta on a completed specification.

        Use for post-merge behavioral changes so specs stay aligned with code. Records the
        revision on the Incubator server and (unless `no_local_delta=true`) appends a dated
        Change Delta section to the local spec file. Returns JSON with revision metadata.
        """
        return toolset.revise(
            spec_id=spec_id,
            summary=summary,
            added=added,
            modified=modified,
            removed=removed,
            no_local_delta=no_local_delta,
        )

    @_tool(
        annotations=_tool_annotations(
            read_only=True, destructive=False, idempotent=True, open_world=True
        )
    )
    def spechatch_epic_status(
        epic_id: Annotated[
            str,
            Field(
                description=("Epic ID (e.g. 'E-0001') to inspect roll-up completion progress for.")
            ),
        ],
    ) -> dict[str, Any]:
        """Query live roll-up completion progress for an epic from the Incubator server.

        Use to check overall epic health, child spec statuses, and completion percentage across
        parallel branches. Read-only; requires a reachable Incubator server (`SPECHATCH_URL`).
        Returns JSON with epic progress totals and child spec breakdown.
        """
        return toolset.epic_status(epic_id=epic_id)

    @_tool(
        annotations=_tool_annotations(
            read_only=True, destructive=False, idempotent=True, open_world=True
        )
    )
    def spechatch_epic_next(
        epic_id: Annotated[
            str,
            Field(
                description=("Epic ID (e.g. 'E-0001') to find ready, unblocked child specs under.")
            ),
        ],
    ) -> dict[str, Any]:
        """List unblocked, unleased child specs ready for parallel dispatch under an epic.

        Use when orchestrating multiple developers or AI agents to pick the next child spec whose
        `depends_on` prerequisites are satisfied and that has no active lease. Read-only; requires
        a reachable Incubator server. Returns JSON listing ready child specs.
        """
        return toolset.epic_next(epic_id=epic_id)

    @_tool(
        annotations=_tool_annotations(
            read_only=True, destructive=False, idempotent=True, open_world=True
        )
    )
    def spechatch_healthcheck(
        db_only: Annotated[
            bool,
            Field(
                description=(
                    "When true, ping SPECHATCH_DATABASE_URL directly instead of calling the "
                    "Incubator HTTP `/health` endpoint."
                )
            ),
        ] = False,
        timeout: Annotated[
            float,
            Field(
                description=(
                    "HTTP request timeout in seconds when checking the Incubator `/health` "
                    "endpoint (default 15.0)."
                )
            ),
        ] = 15.0,
    ) -> dict[str, Any]:
        """Check Incubator server and database connectivity, schema status, and latency.

        Use to diagnose connectivity before running remote sync, claim, or test ingestion tools.
        Read-only; performs either an HTTP health check against `SPECHATCH_URL` or a direct DB
        ping when `db_only=true`. Returns JSON with `ok`, `mode`, status, and latency/error info.
        """
        return toolset.healthcheck(db_only=db_only, timeout=timeout)

    @_tool(
        annotations=_tool_annotations(
            read_only=False, destructive=False, idempotent=True, open_world=True
        )
    )
    def spechatch_test_run(
        runner: Annotated[
            str | None,
            Field(
                description=(
                    "Optional configured test runner name from `spechatch.project.yml` (e.g. "
                    "'pytest', 'vitest'). Omit to execute all configured runners."
                )
            ),
        ] = None,
        commit: Annotated[
            str | None,
            Field(
                description=(
                    "Optional Git commit SHA to attach to ingested test results (auto-detected "
                    "from current HEAD when omitted)."
                )
            ),
        ] = None,
        branch: Annotated[
            str | None,
            Field(
                description=(
                    "Optional Git branch name to attach to ingested test results (auto-detected "
                    "when omitted)."
                )
            ),
        ] = None,
        remote: Annotated[
            bool | None,
            Field(
                description=(
                    "Ingest attributed JUnit test results to the Incubator server for regression "
                    "tracking. Omit to honor SPECHATCH_INCUBATOR_AUTO_SYNC."
                )
            ),
        ] = None,
    ) -> dict[str, Any]:
        """Execute configured test runners, attribute JUnit results to specs, and sync health.

        Runs the test commands declared in `spechatch.project.yml` (`tests.runners`), parses JUnit
        XML output, maps pass/fail counts to owning specs via linked test paths, and optionally
        ingests results into the Incubator. Executes local test subprocesses. Returns JSON with
        per-spec attribution, regressed spec IDs, and runner errors.
        """
        return toolset.test_run(
            runner=runner,
            commit=commit,
            branch=branch,
            remote=remote,
        )

    @_tool(
        annotations=_tool_annotations(
            read_only=False, destructive=False, idempotent=False, open_world=True
        )
    )
    def spechatch_promote(
        spec_id: Annotated[
            str,
            Field(
                description=(
                    "Source brainstorm or nice-to-have spec ID (e.g. 'BS-0001' or 'NTH-0003') "
                    "to promote."
                )
            ),
        ],
        to_kind: Annotated[
            str,
            Field(description=("Target specification kind: 'spec' (default) or 'epic'.")),
        ] = "spec",
        title: Annotated[
            str | None,
            Field(
                description=(
                    "Optional new title for the promoted spec (defaults to source spec title)."
                )
            ),
        ] = None,
        epic_id: Annotated[
            str | None,
            Field(
                description=(
                    "Optional parent epic ID (e.g. 'E-0001') to attach the promoted spec to."
                )
            ),
        ] = None,
        depends_on: Annotated[
            list[str] | None,
            Field(description=("Optional list of prerequisite spec IDs for the promoted spec.")),
        ] = None,
        version: Annotated[
            str | None,
            Field(
                description=(
                    "Optional target release version string (e.g. '1.3.0') for the promoted spec."
                )
            ),
        ] = None,
        author: Annotated[
            str | None,
            Field(
                description=(
                    "Optional author handle for the promoted spec (falls back to SPECHATCH_AUTHOR)."
                )
            ),
        ] = None,
        force: Annotated[
            bool,
            Field(
                description=(
                    "Set true to allow promoting a source document that was already promoted."
                )
            ),
        ] = False,
        remote: Annotated[
            bool | None,
            Field(
                description=(
                    "Allocate the new ID and sync both source and promoted specs with the "
                    "Incubator. Omit to follow SPECHATCH_INCUBATOR_AUTO_SYNC."
                )
            ),
        ] = None,
    ) -> dict[str, Any]:
        """Promote a brainstorm (`BS-*`) or nice-to-have (`NTH-*`) into a formal `spec` or `epic`.

        Allocates a new ID, scaffolds the target artifacts carrying over prose context, and marks
        the source document `promoted` with a cross-link. Mutates local spec files and optionally
        syncs to the Incubator. Returns JSON with source ID, new ID, target path, and sync status.
        """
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

    @_tool(
        annotations=_tool_annotations(
            read_only=True, destructive=False, idempotent=True, open_world=True
        )
    )
    def spechatch_doctor(
        skip_remote: Annotated[
            bool,
            Field(
                description=(
                    "When true, skip Incubator HTTP connectivity and authentication checks for "
                    "strictly offline workspace diagnostics."
                )
            ),
        ] = False,
        timeout: Annotated[
            float,
            Field(
                description=(
                    "HTTP timeout in seconds for optional remote Incubator checks (default 5.0)."
                )
            ),
        ] = 5.0,
        strict: Annotated[
            bool,
            Field(
                description=(
                    "When true, treat warnings as errors when computing the overall `passed` flag."
                )
            ),
        ] = False,
    ) -> dict[str, Any]:
        """Run a comprehensive configuration and workspace health audit for this repository.

        Checks `spechatch.project.yml` validity, `specs/constitution.md`, Git hooks, test runner
        commands, environment secrets precedence, and optional Incubator reachability. Read-only.
        Returns JSON with `passed`, `error_count`, `warn_count`, and per-check `checks` details.
        """
        return toolset.doctor(skip_remote=skip_remote, timeout=timeout, strict=strict)

    @_tool(
        annotations=_tool_annotations(
            read_only=False, destructive=False, idempotent=False, open_world=True
        )
    )
    def spechatch_version(
        action: Annotated[
            Literal["show", "bump"],
            Field(
                description=(
                    "Operation to perform: 'show' inspects current manifest versions (read-only), "
                    "'bump' increments and synchronizes versions across project manifests."
                )
            ),
        ] = "show",
        target: Annotated[
            str,
            Field(
                description=(
                    "Bump target when `action='bump'`: 'patch', 'minor', 'major', or an explicit "
                    "version string (e.g. '1.2.0')."
                )
            ),
        ] = "patch",
        scheme: Annotated[
            Literal["semver", "calver"],
            Field(
                description=(
                    "Versioning scheme: 'semver' (default, X.Y.Z) or 'calver' (YYYY.MM.N)."
                )
            ),
        ] = "semver",
        pre: Annotated[
            str | None,
            Field(
                description=("Optional prerelease suffix (e.g. 'rc.1', 'alpha.1') when bumping.")
            ),
        ] = None,
        files: Annotated[
            list[str] | None,
            Field(
                description=(
                    "Optional explicit list of manifest files to update (auto-detects "
                    "`pyproject.toml`, `package.json`, `README.md`, etc. when omitted)."
                )
            ),
        ] = None,
        dry_run: Annotated[
            bool,
            Field(
                description=(
                    "When true, compute and preview the next version and affected manifests "
                    "without writing to disk or updating remote state."
                )
            ),
        ] = False,
        no_lock: Annotated[
            bool,
            Field(
                description=("When true, skip running `uv sync` / lockfile refresh after bumping.")
            ),
        ] = False,
        remote: Annotated[
            bool | None,
            Field(
                description=(
                    "Compare or atomically bump the version against the Incubator server. Omit "
                    "to follow SPECHATCH_INCUBATOR_AUTO_SYNC."
                )
            ),
        ] = None,
    ) -> dict[str, Any]:
        """Inspect or synchronize project version numbers across manifests (SemVer or CalVer).

        Use `action='show'` to read the current version or `action='bump'` before committing a
        release to update `pyproject.toml`, `uv.lock`, `README.md`, and configured manifests in
        lockstep. Writes manifest files when `action='bump'` and `dry_run=false`. Returns JSON
        with `previous_version`, `version`, `updated_files`, and optional remote drift/sync info.
        """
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

    @_tool(
        annotations=_tool_annotations(
            read_only=False, destructive=False, idempotent=True, open_world=False
        )
    )
    def spechatch_clarify(
        spec_id: Annotated[
            str,
            Field(
                description=(
                    "Spec ID (e.g. '000042' or 'HF-0009') to audit for ambiguities and "
                    "unresolved clarification markers."
                )
            ),
        ],
        answers: Annotated[
            dict[str, str] | None,
            Field(
                description=(
                    "Optional mapping of 1-based marker index strings to resolved answers "
                    "(e.g. {'1': 'Expire keys after 24 hours'}) to rewrite markers in place."
                )
            ),
        ] = None,
        mark_clarified: Annotated[
            bool,
            Field(
                description=(
                    "When true and zero blocking markers/errors remain, transition the spec's "
                    "frontmatter status to 'clarified' and sync ROADMAP.md."
                )
            ),
        ] = False,
        remote: Annotated[
            bool | None,
            Field(
                description=(
                    "Sync the updated clarified status to the Incubator server when "
                    "`mark_clarified=true`. Omit to follow SPECHATCH_INCUBATOR_AUTO_SYNC."
                )
            ),
        ] = None,
    ) -> dict[str, Any]:
        """Audit a spec for ambiguities, resolve `[NEEDS CLARIFICATION]` markers, and promote it.

        Call before writing implementation code to detect `[NEEDS CLARIFICATION]` markers, TBD
        placeholders, missing BDD GIVEN/WHEN/THEN clauses, or missing out-of-scope sections.
        Read-only unless `answers` or `mark_clarified=true` is passed. Returns JSON with
        `ready_for_clarified`, `markers`, `findings`, `resolved_count`, and transition status.
        """
        return toolset.clarify(
            spec_id=spec_id,
            answers=answers,
            mark_clarified=mark_clarified,
            remote=remote,
        )

    @_tool(
        annotations=_tool_annotations(
            read_only=True, destructive=False, idempotent=True, open_world=False
        )
    )
    def spechatch_security_audit(
        category: Annotated[
            Literal["all", "secrets", "ai-rules", "workspace", "ci"],
            Field(
                description=(
                    "Audit scope: 'all' (default), 'secrets' (hardcoded credentials), 'ai-rules' "
                    "(prompt injection & hidden Unicode in rules/skills), 'workspace' (.gitignore "
                    "& file permissions), or 'ci' (unpinned GitHub Actions)."
                )
            ),
        ] = "all",
        fail_on: Annotated[
            Literal["critical", "high", "medium", "low"],
            Field(
                description=(
                    "Minimum severity threshold that causes `passed` to be false (default 'high')."
                )
            ),
        ] = "high",
    ) -> dict[str, Any]:
        """Run deterministic Layer 1 SDD & AI-agent static security audit on the repository.

        Pure-Python, zero-subprocess static scan detecting leaked secrets, hidden Unicode /
        prompt-injection attacks in AI agent rule/skill files, insecure workspace permissions, and
        CI supply-chain hygiene issues. Strictly read-only. Returns JSON with `passed`,
        `scanned_files`, `summary_by_severity`, and structured `findings` with remediation hints.
        """
        return toolset.security_audit(category=category, fail_on=fail_on)

    @_tool(
        annotations=_tool_annotations(
            read_only=True, destructive=False, idempotent=True, open_world=False
        )
    )
    def spechatch_security_scan(
        scanners: Annotated[
            list[str] | None,
            Field(
                description=(
                    "Optional list of configured external scanner names from "
                    "`spechatch.project.yml` (e.g. ['bandit', 'semgrep']). Omit to run all."
                )
            ),
        ] = None,
        include_audit: Annotated[
            bool,
            Field(
                description=(
                    "When true, combine built-in Layer 1 static audit findings with Layer 2 "
                    "external scanner results."
                )
            ),
        ] = False,
        fail_on: Annotated[
            Literal["critical", "high", "medium", "low"] | None,
            Field(
                description=(
                    "Optional minimum severity threshold to fail the scan (overrides config "
                    "default when set)."
                )
            ),
        ] = None,
        allow_missing: Annotated[
            bool,
            Field(
                description=(
                    "When true, treat missing scanner binaries as skipped warnings instead of "
                    "failing the scan."
                )
            ),
        ] = False,
    ) -> dict[str, Any]:
        """Run Layer 2 configured external security scanners declared in `spechatch.project.yml`.

        Executes configured external scanner subprocesses (e.g. Bandit, Semgrep, TruffleHog,
        Trivy) and normalizes findings into unified severities. Does not edit repository files.
        Returns JSON with `passed`, per-scanner execution status, `summary_by_severity`, and
        `findings`.
        """
        return toolset.security_scan(
            scanners=scanners,
            include_audit=include_audit,
            fail_on=fail_on,
            allow_missing=allow_missing,
        )

    @_tool(
        annotations=_tool_annotations(
            read_only=True, destructive=False, idempotent=True, open_world=False
        )
    )
    def spechatch_inspect(
        spec_id: Annotated[
            str | None,
            Field(
                description=(
                    "Optional spec ID (e.g. '000042') to inspect a single specification. Omit to "
                    "inspect all specs matching the other filters."
                )
            ),
        ] = None,
        kind: Annotated[
            str | None,
            Field(
                description=(
                    "Optional spec kind filter (e.g. 'spec', 'epic', 'bugfix', 'hotfix') when "
                    "`spec_id` is omitted."
                )
            ),
        ] = None,
        active_only: Annotated[
            bool,
            Field(
                description=(
                    "When true, inspect only open/in-progress specs and skip completed ones."
                )
            ),
        ] = False,
        strict: Annotated[
            bool,
            Field(description=("When true, treat template conformance warnings as failures.")),
        ] = False,
        locale: Annotated[
            str | None,
            Field(
                description=(
                    "Optional BCP 47 locale override for expected template section headings."
                )
            ),
        ] = None,
    ) -> dict[str, Any]:
        """Inspect one or all specs for structural conformance against configured templates.

        Verifies required YAML frontmatter fields, expected Markdown headings, and artifact files
        (`specification.md`, `plan.md`, `tasks.md`) against built-in or project-local templates.
        Strictly read-only. Returns JSON with `passed`, `specs_inspected`, and per-spec findings.
        """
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
    profile: MCPProfile | None = None,
) -> None:
    """Start the spechatch MCP server over stdio or streamable-http."""
    mcp = create_mcp_server(
        cwd,
        config_path=config_path,
        global_env=global_env,
        profile=profile,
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
