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

from spechatch.changelog import sync_changelog
from spechatch.client import IncubatorClient, IncubatorClientError, make_idempotency_key
from spechatch.config import ConfigError, ProjectConfig, load_project_config
from spechatch.decisions import collect_decisions
from spechatch.doctor import run_doctor
from spechatch.epic_local import (
    LocalEpicError,
    compute_local_epic_next,
    compute_local_epic_progress,
)
from spechatch.i18n import LocaleError, resolve_locale
from spechatch.junit import (
    JUnitParseError,
    attribute_cases_to_specs,
    detect_git_commit_and_branch,
    match_failed_cases_to_lessons,
    run_configured_runners,
)
from spechatch.lessons import collect_lessons, match_lessons_for_files
from spechatch.repair_loop import DefectItem, load_run_ledger, record_attempt
from spechatch.roadmap import render_roadmap, sync_roadmap
from spechatch.search import SearchError, search_repository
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
    slugify,
    transition_spec_status,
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


def _resolve_mcp_project_root(
    cwd: Path,
    *,
    config_path: Path | None = None,
    global_env: Path | None = None,
) -> Path:
    """Resolve the repository root for an MCP server session (HF-0035).

    1. When an explicit ``config_path`` (or absolute ``SPECHATCH_CONFIG``) points to an
       existing file, use its parent directory so global pinned configs work cleanly.
    2. Otherwise walk upward from ``cwd`` looking for ``settings.config`` (default
       ``spechatch.project.yml``) so workspace plugins (e.g. ``.agents/plugins/spechatch/``)
       and monorepo subdirectories auto-discover the repository root.
    3. Stop walking at the first ``.git`` boundary if no config is found there (never
       escaping the repository into ``$HOME`` or ``/``), and fall back to ``cwd.resolve()``
       when no config exists (preserving empty-container / Glama inspection behavior).
    """
    resolved_cwd = cwd.resolve()
    if config_path is not None:
        candidate_cfg = (
            config_path.resolve()
            if config_path.is_absolute()
            else (resolved_cwd / config_path).resolve()
        )
        if candidate_cfg.is_file():
            return candidate_cfg.parent
        return resolved_cwd

    settings = load_settings(cwd=resolved_cwd, global_env=global_env)
    if settings.config.is_absolute():
        if settings.config.is_file():
            return settings.config.parent.resolve()
        return resolved_cwd

    cfg_rel = settings.config
    for candidate in (resolved_cwd, *resolved_cwd.parents):
        if (candidate / cfg_rel).is_file():
            return candidate
        if (candidate / ".git").exists():
            break
    return resolved_cwd


class SpechatchMCPToolset:
    """Local-first + optional Incubator MCP tool and resource handlers."""

    def __init__(
        self,
        cwd: Path,
        *,
        config_path: Path | None = None,
        global_env: Path | None = None,
    ) -> None:
        self.cwd = _resolve_mcp_project_root(
            cwd,
            config_path=config_path,
            global_env=global_env,
        )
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

        all_active_lessons, lesson_parse_errors = collect_lessons(config, self.cwd, status="active")
        matched_lessons = match_lessons_for_files(all_active_lessons, target_files, limit=5)
        active_lessons: list[dict[str, Any]] = [
            {
                "id": item.id,
                "title": item.title,
                "severity": item.severity,
                "source_spec": item.source_spec,
                "scope": item.scope,
                "tags": item.tags,
                "file_path": item.file_path,
                "matches_touched_files": item.matches_touched_files,
            }
            for item in matched_lessons
        ]

        stale_map = compute_upstream_invalidation(specs, depth=config.verify.invalidation_depth)
        stale_specs: list[dict[str, Any]] = [
            {"id": sid, "stale_upstream_ids": upstreams} for sid, upstreams in stale_map.items()
        ]

        result: dict[str, Any] = {
            "project": config.project,
            "mode": config.mode,
            "locale": self._resolve_locale(config),
            "constitution_file": config.paths.constitution_file,
            "constitution_hash": const_hash,
            "total_specs": len(specs),
            "active_specs": active_specs,
            "active_decisions": active_decisions,
            "active_lessons": active_lessons,
            "stale_specs": stale_specs,
            "parse_errors": [*parse_errors, *lesson_parse_errors],
        }

        from spechatch.version_check import check_for_update

        upd = check_for_update(
            allow_network=False,
            no_update_check=load_settings(cwd=self.cwd, global_env=self.global_env).no_update_check,
        )
        if upd.update_available and upd.latest:
            result["update_available"] = {
                "current": upd.current,
                "latest": upd.latest,
                "install_method": upd.install_method,
                "editable": upd.editable,
                "upgrade_hint": upd.upgrade_hint,
            }

        if matched is not None:
            matched_stale = stale_map.get(matched.id, [])
            matched_ledger = load_run_ledger(self.cwd, matched.id)
            result["spec"] = {
                "id": matched.id,
                "kind": matched.kind,
                "title": matched.title,
                "status": matched.status,
                "epic_id": matched.epic_id,
                "depends_on": matched.depends_on,
                "needs_revalidation": bool(matched_stale),
                "stale_upstream_ids": matched_stale,
                "repair_loop": matched_ledger.compact_summary()
                if matched_ledger is not None
                else None,
                "version": matched.version,
                "tasks_done": matched.tasks_done,
                "tasks_total": matched.tasks_total,
                "links": [lnk.model_dump(mode="json") for lnk in matched.links],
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
                local_les_ids = {item["id"] for item in active_lessons}
                for rles in remote_ctx.get("active_lessons") or []:
                    lid = str(rles.get("lesson_id") or "")
                    if lid and lid not in local_les_ids and len(active_lessons) < 5:
                        active_lessons.append(
                            {
                                "id": lid,
                                "title": rles.get("title", ""),
                                "severity": rles.get("severity", "medium"),
                                "source_spec": rles.get("source_spec"),
                                "scope": list(rles.get("scope") or []),
                                "tags": list(rles.get("tags") or []),
                                "file_path": rles.get("file_path"),
                                "matches_touched_files": False,
                                "source": "remote",
                            }
                        )
                        local_les_ids.add(lid)
                if is_auto:
                    result["auto_synced"] = True
            except IncubatorClientError as exc:
                if is_auto:
                    result["auto_synced"] = False
                    result["warning"] = f"Auto-sync skipped: {exc}"
                else:
                    result["remote_error"] = str(exc)

        return result

    def search_specs(
        self,
        *,
        query: str,
        kind: str | None = None,
        status: str | None = None,
        limit: int = 10,
    ) -> dict[str, Any]:
        """Search local specs and DEC-* decisions deterministically without network access."""
        try:
            config = self._load_config()
        except ConfigError as exc:
            return {"error": str(exc)}
        try:
            response = search_repository(
                config,
                self.cwd,
                query,
                kinds=kind,
                statuses=status,
                limit=limit,
            )
        except SearchError as exc:
            return {"error": str(exc)}
        return response.model_dump(mode="json")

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

    def transition(
        self,
        *,
        spec_id: str,
        status: str,
        version: str | None = None,
        force: bool = False,
        remote: bool | None = None,
    ) -> dict[str, Any]:
        """Transition a spec's lifecycle status locally, sync roadmap, and upsert to Incubator."""
        try:
            config = self._load_config()
            outcome = transition_spec_status(
                config,
                self.cwd,
                spec_id,
                status,
                version=version,
                force=force,
            )
        except (ConfigError, SpecError) as exc:
            return {"error": str(exc)}

        use_remote, is_auto = self._resolve_remote(remote)
        synced_remote = False
        warning: str | None = None
        if use_remote:
            try:
                client = self._client(config)
                client.upsert_roadmap(
                    config.project,
                    spec=outcome.spec,
                    constitution_hash=compute_constitution_hash(config, self.cwd),
                )
                synced_remote = True
            except IncubatorClientError as exc:
                if is_auto:
                    warning = f"Auto-sync skipped: {exc}"
                else:
                    return {"error": str(exc)}

        payload: dict[str, Any] = {
            "spec_id": outcome.spec.id,
            "kind": outcome.spec.kind,
            "previous_status": outcome.previous_status,
            "status": outcome.status,
            "changed": outcome.changed,
            "requires_human_approval": outcome.requires_human_approval,
            "roadmap_updated": outcome.roadmap_updated,
            "synced_remote": synced_remote,
        }
        if outcome.spec.version:
            payload["version"] = outcome.spec.version
        if is_auto:
            payload["auto_synced"] = synced_remote
        if warning:
            payload["warning"] = warning
        return payload

    def verify(
        self,
        *,
        staged: bool = False,
        diff_base: str | None = None,
        spec_id: str | None = None,
        strict_scope: bool = False,
        run_linked: bool = False,
        check_roadmap: bool = True,
        coverage: bool = False,
    ) -> dict[str, Any]:
        """Run repository spec validation, roadmap drift, and optional staged/diff drift checks."""
        try:
            config = self._load_config()
            active_locale = self._resolve_locale(config)
            report = verify_repository(
                config,
                self.cwd,
                staged=staged,
                diff_base=diff_base,
                spec_id=spec_id,
                strict_scope=strict_scope,
                run_linked=run_linked,
                check_roadmap=check_roadmap,
                locale=active_locale,
                coverage=True if coverage else None,
            )
            payload = report.model_dump(mode="json")
            if spec_id is not None:
                specs, _ = discover_specs(config, self.cwd)
                target_spec = next((s for s in specs if s.id == spec_id), None)
                if target_spec is not None:
                    defects = [
                        DefectItem(
                            code=f.code,
                            source="verify",
                            path=f.path,
                            message=f.message,
                        )
                        for f in report.findings
                        if f.severity == "error"
                    ]
                    ledger = record_attempt(config, self.cwd, target_spec, defects)
                    payload["repair_loop"] = ledger.compact_summary()
            return payload
        except (ConfigError, LocaleError, SpecError, VerifyError) as exc:
            return {"error": str(exc)}

    def roadmap_sync(
        self,
        *,
        dry_run: bool = False,
        remote: bool | None = None,
        prune: bool = False,
        locale: str | None = None,
        changelog: bool | None = None,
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

        should_sync_changelog = (
            bool(changelog) if changelog is not None else config.changelog.auto_sync
        )
        if should_sync_changelog:
            cl_res = sync_changelog(config, self.cwd, dry_run=dry_run)
            try:
                cl_rel = cl_res.path.relative_to(self.cwd).as_posix()
            except ValueError:
                cl_rel = cl_res.path.as_posix()
            result["changelog_synced"] = not cl_res.dry_run
            result["changelog_changed"] = cl_res.changed
            result["changelog_path"] = cl_rel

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
                    local_lessons, _ = collect_lessons(config, self.cwd, status="all")
                    if local_lessons or prune:
                        lesson_payloads = [
                            {
                                "lesson_id": item.id,
                                "title": item.title,
                                "status": item.status,
                                "severity": item.severity,
                                "source_spec": item.source_spec,
                                "scope": list(item.scope),
                                "tags": list(item.tags),
                                "error_signature": item.error_signature,
                                "promoted_to": item.promoted_to,
                                "version": item.version,
                                "authors": list(item.authors),
                                "file_path": item.file_path,
                            }
                            for item in local_lessons
                        ]
                        try:
                            result["lessons_synced"] = client.sync_lessons(
                                config.project,
                                lessons=lesson_payloads,
                                prune=prune,
                            )
                        except IncubatorClientError as les_exc:
                            if "404" in str(les_exc):
                                result["lessons_sync_warning"] = (
                                    "Skipped remote lessons sync: Incubator server does not yet "
                                    "expose /lessons/sync."
                                )
                            else:
                                raise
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

    def epic_status(
        self,
        *,
        epic_id: str,
        remote: bool | None = None,
    ) -> dict[str, Any]:
        """Query roll-up progress for an epic from Incubator or local disk."""
        try:
            config = self._load_config()
        except ConfigError as exc:
            return {"error": str(exc)}

        use_remote, is_auto = self._resolve_remote(remote)
        remote_warning: str | None = None
        if use_remote:
            try:
                res = dict(self._client(config).get_epic_progress(config.project, epic_id))
                res.setdefault("source", "remote")
                res.setdefault("leases_checked", True)
                return res
            except IncubatorClientError as exc:
                if not is_auto:
                    return {"error": str(exc)}
                remote_warning = str(exc)

        try:
            progress, _ = compute_local_epic_progress(config, self.cwd, epic_id)
        except LocalEpicError as exc:
            return {"error": str(exc)}
        if remote_warning is not None:
            progress["remote_warning"] = remote_warning
        return progress

    def epic_next(
        self,
        *,
        epic_id: str,
        remote: bool | None = None,
    ) -> dict[str, Any]:
        """Query unblocked child specs ready for dispatch under an epic (local or Incubator)."""
        try:
            config = self._load_config()
        except ConfigError as exc:
            return {"error": str(exc)}

        use_remote, is_auto = self._resolve_remote(remote)
        remote_warning: str | None = None
        if use_remote:
            try:
                res = dict(self._client(config).get_epic_next(config.project, epic_id))
                res.setdefault("source", "remote")
                res.setdefault("leases_checked", True)
                return res
            except IncubatorClientError as exc:
                if not is_auto:
                    return {"error": str(exc)}
                remote_warning = str(exc)

        try:
            res = compute_local_epic_next(config, self.cwd, epic_id)
        except LocalEpicError as exc:
            return {"error": str(exc)}
        if remote_warning is not None:
            res["remote_warning"] = remote_warning
        return res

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
        auto_commit, auto_branch = detect_git_commit_and_branch(self.cwd)
        commit_sha = commit or auto_commit
        branch_name = branch or auto_branch

        active_run_id: str | None = None
        remote_client: IncubatorClient | None = None
        if use_remote:
            remote_client = self._client(config)
            try:
                started = remote_client.start_test_run(
                    config.project,
                    runner=runner or (", ".join(sorted(config.tests.runners)) or "tests"),
                    branch=branch_name,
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
                cases, runner_errors, any_failed = run_configured_runners(
                    config, self.cwd, runner_filter=runner
                )
            except JUnitParseError as exc:
                return {"error": str(exc)}

            specs, _ = discover_specs(config, self.cwd)
            attributions = attribute_cases_to_specs(cases, specs)
            active_lessons, _ = collect_lessons(config, self.cwd, status="active")
            matched_lessons = match_failed_cases_to_lessons(cases, active_lessons)
            regressed = [a.spec_id for a in attributions if a.failed_count > 0]
            healthy = [
                a.spec_id for a in attributions if a.failed_count == 0 and a.executed_count > 0
            ]

            result: dict[str, Any] = {
                "passed": not (any_failed or bool(runner_errors) or bool(regressed)),
                "cases_executed": len(cases),
                "specs_attributed": len(attributions),
                "healthy_spec_ids": healthy,
                "regressed_spec_ids": regressed,
                "attributions": [a.model_dump() for a in attributions],
                "matched_lessons": [m.model_dump() for m in matched_lessons],
                "runner_errors": runner_errors,
            }

            if use_remote and attributions and remote_client is not None:
                try:
                    ingested = remote_client.ingest_tests(
                        config.project,
                        commit_sha=commit_sha,
                        branch=branch_name,
                        run_id=active_run_id,
                        results=[a.model_dump() for a in attributions],
                    )
                    ingested_ok = True
                    result["ingested"] = ingested
                    if is_auto:
                        result["auto_synced"] = True
                except IncubatorClientError as exc:
                    if is_auto:
                        result["auto_synced"] = False
                        result["warning"] = f"Auto-sync skipped: {exc}"
                    else:
                        return {"error": str(exc)}
        finally:
            if active_run_id and not ingested_ok and remote_client is not None:
                try:
                    remote_client.finish_test_run(config.project, run_id=active_run_id)
                except IncubatorClientError:
                    pass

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
        changelog: bool | None = None,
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

            try:
                proj_cfg = self._load_config()
            except ConfigError as exc:
                if changelog is True:
                    return {"error": str(exc)}
                proj_cfg = None
            if proj_cfg is not None:
                should_sync_cl = (
                    bool(changelog) if changelog is not None else proj_cfg.changelog.auto_sync
                )
                if should_sync_cl:
                    cl_res = sync_changelog(proj_cfg, self.cwd, dry_run=dry_run)
                    try:
                        cl_rel = cl_res.path.relative_to(self.cwd).as_posix()
                    except ValueError:
                        cl_rel = cl_res.path.as_posix()
                    payload["changelog_synced"] = not cl_res.dry_run
                    payload["changelog_changed"] = cl_res.changed
                    payload["changelog_path"] = cl_rel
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
            Field(description="Spec/epic ID (e.g. '000042', 'E-0001') to focus on."),
        ] = None,
        touched_files: Annotated[
            list[str] | None,
            Field(description="Repo paths to rank matching active decisions."),
        ] = None,
        remote: Annotated[
            bool | None,
            Field(description="Query Incubator (null=auto_sync, false=local)."),
        ] = None,
        list_only: Annotated[
            bool,
            Field(description="Return local spec list instead of full context."),
        ] = False,
        query: Annotated[
            str | None,
            Field(description="Search local specs and DEC-* decisions by keyword."),
        ] = None,
        kind: Annotated[
            str | None,
            Field(description="(list_only/query) Filter by kind ('spec', 'decision')."),
        ] = None,
        status: Annotated[
            str | None,
            Field(description="(list_only/query) Filter by status ('draft', 'done')."),
        ] = None,
    ) -> dict[str, Any]:
        """Read-only session orientation, spec listing (list_only=true), or BM25 keyword search across local specs and DEC-* decisions (query). Never checks drift, templates, or ambiguities. query reuses kind/status; list_only=false uses spec_id, touched_files, and remote (null=auto-sync, false=local)."""
        if query is not None:
            return toolset.search_specs(query=query, kind=kind, status=status)
        if list_only:
            return toolset.list_specs(kind=kind, status=status)
        return toolset.context(spec_id=spec_id, touched_files=touched_files, remote=remote)

    @_tool(
        annotations=_tool_annotations(
            read_only=False, destructive=False, idempotent=False, open_world=True
        )
    )
    def spechatch_new_spec(
        kind: Annotated[
            str,
            Field(description="Spec kind: spec, epic, bugfix, hotfix, brainstorm, nice-to-have."),
        ],
        title: Annotated[
            str,
            Field(description="Human-readable title (also used for slug)."),
        ],
        epic_id: Annotated[
            str | None,
            Field(description="Parent epic ID (e.g. 'E-0001') to link under."),
        ] = None,
        depends_on: Annotated[
            list[str] | None,
            Field(description="Prerequisite spec IDs (e.g. ['000010'])."),
        ] = None,
        version: Annotated[
            str | None,
            Field(description="Target release version (e.g. '1.2.0')."),
        ] = None,
        author: Annotated[
            str | None,
            Field(description="Author handle (defaults to SPECHATCH_AUTHOR)."),
        ] = None,
        offline: Annotated[
            bool,
            Field(description="Allocate offline DRAFT-YYYYMMDD-<slug> ID."),
        ] = False,
        remote: Annotated[
            bool | None,
            Field(description="Allocate/upsert on Incubator (null=auto_sync)."),
        ] = None,
        locale: Annotated[
            str | None,
            Field(description="BCP 47 locale override (en-US, it-IT, etc.)."),
        ] = None,
    ) -> dict[str, Any]:
        """Scaffold a new spec on disk from configured counters and templates (.spechatch/templates/), updating local counter state. Parameters: kind (spec|epic|bugfix|hotfix|brainstorm|nice-to-have) and title are required; offline=true allocates local DRAFT-YYYYMMDD-<slug> IDs without remote calls; optional epic_id ('E-0001'), depends_on, version ('1.2.0'), author (default SPECHATCH_AUTHOR), locale (BCP 47), and remote (null=auto-sync). Remote sync needs an API key; errors return JSON."""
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
            read_only=False, destructive=False, idempotent=True, open_world=False
        )
    )
    def spechatch_clarify(
        spec_id: Annotated[
            str,
            Field(description="Spec ID (e.g. '000042') to audit or resolve."),
        ],
        answers: Annotated[
            dict[str, str] | None,
            Field(description="1-based marker index map (e.g. {'1': '24h TTL'})."),
        ] = None,
        mark_clarified: Annotated[
            bool,
            Field(description="Set status='clarified' when zero blockers remain."),
        ] = False,
        remote: Annotated[
            bool | None,
            Field(description="Sync clarified status (null=auto_sync, false=local)."),
        ] = None,
    ) -> dict[str, Any]:
        """Drafting-phase ambiguity editor for one spec (spec_id e.g. '000042'): finds [NEEDS CLARIFICATION]/TBD blockers (read-only when answers=null) and writes 1-based answers ({'1': 'text'}) to resolve them. mark_clarified=true sets status='clarified' (updating ROADMAP.md) at 0 blockers (remote=null auto-syncs). Use spechatch_verify for CI/drift gates or spechatch_spec_lifecycle for transitions."""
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
    def spechatch_verify(
        mode: Annotated[
            Literal["verify", "inspect", "all"],
            Field(description="Mode: 'verify' (drift), 'inspect' (templates), 'all'."),
        ] = "verify",
        staged: Annotated[
            bool,
            Field(description="(verify) Check staged Git files for drift & decisions."),
        ] = False,
        diff_base: Annotated[
            str | None,
            Field(description="(verify) Git base ref for merge-base diff."),
        ] = None,
        strict_scope: Annotated[
            bool,
            Field(description="(verify) Treat spec_scope_creep as errors."),
        ] = False,
        run_linked: Annotated[
            bool,
            Field(description="(verify) Run configured tests for linked spec paths."),
        ] = False,
        check_roadmap: Annotated[
            bool,
            Field(description="(verify) Assert specs/ROADMAP.md has zero drift."),
        ] = True,
        coverage: Annotated[
            bool,
            Field(description="(verify) Detect orphan unspecced code edits."),
        ] = False,
        spec_id: Annotated[
            str | None,
            Field(description="Single spec ID for verify/inspect; omit=all."),
        ] = None,
        kind: Annotated[
            str | None,
            Field(description="(inspect) Filter by spec kind when spec_id omitted."),
        ] = None,
        active_only: Annotated[
            bool,
            Field(description="(inspect) Inspect only open/in-progress specs."),
        ] = False,
        strict: Annotated[
            bool,
            Field(description="(inspect) Treat template warnings as failures."),
        ] = False,
        locale: Annotated[
            str | None,
            Field(description="(inspect) BCP 47 locale override for headings."),
        ] = None,
    ) -> dict[str, Any]:
        """Read-only pre-commit/CI pass-fail gate: validates repo-wide drift & scope-creep (mode='verify'), template structure ('inspect'), or both ('all'). Never edits specs or resolves ambiguities (use spechatch_clarify). Verify uses staged, diff_base, strict_scope, spec_id, run_linked, check_roadmap; inspect uses spec_id, kind, active_only, strict, locale."""
        if mode == "verify":
            return toolset.verify(
                staged=staged,
                diff_base=diff_base,
                spec_id=spec_id,
                strict_scope=strict_scope,
                run_linked=run_linked,
                check_roadmap=check_roadmap,
                coverage=coverage,
            )
        if mode == "inspect":
            return toolset.inspect(
                spec_id=spec_id,
                kind=kind,
                active_only=active_only,
                strict=strict,
                locale=locale,
            )
        if mode == "all":
            verify_res = toolset.verify(
                staged=staged,
                diff_base=diff_base,
                spec_id=spec_id,
                strict_scope=strict_scope,
                run_linked=run_linked,
                check_roadmap=check_roadmap,
                coverage=coverage,
            )
            inspect_res = toolset.inspect(
                spec_id=spec_id,
                kind=kind,
                active_only=active_only,
                strict=strict,
                locale=locale,
            )
            return {
                "mode": "all",
                "passed": bool(verify_res.get("passed")) and bool(inspect_res.get("passed")),
                "verify": verify_res,
                "inspect": inspect_res,
            }
        raise ValueError(
            f"Unsupported verify mode '{mode}'. Expected 'verify', 'inspect', or 'all'."
        )

    @_tool(
        annotations=_tool_annotations(
            read_only=False, destructive=True, idempotent=True, open_world=True
        )
    )
    def spechatch_roadmap_sync(
        dry_run: Annotated[
            bool,
            Field(description="Preview roadmap/remote diffs without writing."),
        ] = False,
        remote: Annotated[
            bool | None,
            Field(description="Upsert specs to Incubator (null=auto_sync, false=local)."),
        ] = None,
        prune: Annotated[
            bool,
            Field(description="Delete orphaned remote rows and sync counters."),
        ] = False,
        locale: Annotated[
            str | None,
            Field(description="BCP 47 locale override for roadmap headings."),
        ] = None,
        changelog: Annotated[
            bool | None,
            Field(description="Sync CHANGELOG.md (null=changelog.auto_sync)."),
        ] = None,
    ) -> dict[str, Any]:
        """Repository-wide ROADMAP.md regenerator and bulk Incubator sync/prune after spec changes. Use spechatch_spec_lifecycle for single-spec state transitions. Parameters: dry_run previews diffs without writing; remote (null=auto-sync, false=local, true=upsert) requires an API key; prune deletes orphaned remote rows; locale overrides headings."""
        return toolset.roadmap_sync(
            dry_run=dry_run, remote=remote, prune=prune, locale=locale, changelog=changelog
        )

    @_tool(
        annotations=_tool_annotations(
            read_only=False, destructive=False, idempotent=False, open_world=True
        )
    )
    def spechatch_spec_lifecycle(
        action: Annotated[
            Literal["transition", "step", "claim", "release", "revise", "promote"],
            Field(description="Action: transition, step, claim, release, revise, promote."),
        ],
        spec_id: Annotated[
            str,
            Field(description="Target spec ID (e.g. '000042', 'BS-0001')."),
        ],
        status: Annotated[
            str | None,
            Field(description="(transition) Target status (e.g. 'in_progress', 'done')."),
        ] = None,
        remote: Annotated[
            bool | None,
            Field(description="(transition, step, promote) Sync Incubator (null=auto)."),
        ] = None,
        ttl_seconds: Annotated[
            int,
            Field(description="(claim) Lease TTL in seconds (default 1800)."),
        ] = 1800,
        force: Annotated[
            bool,
            Field(description="(claim, promote) Override lease or re-promote."),
        ] = False,
        summary: Annotated[
            str | None,
            Field(description="(revise, required) Summary of post-merge change."),
        ] = None,
        added: Annotated[
            list[str] | None,
            Field(description="(revise) Newly added requirements or ACs."),
        ] = None,
        modified: Annotated[
            list[str] | None,
            Field(description="(revise) Modified behaviors or contracts."),
        ] = None,
        removed: Annotated[
            list[str] | None,
            Field(description="(revise) Deprecated or removed behaviors."),
        ] = None,
        no_local_delta: Annotated[
            bool,
            Field(description="(revise) Skip local Change Delta append."),
        ] = False,
        to_kind: Annotated[
            str,
            Field(description="(promote) Target kind: 'spec' or 'epic'."),
        ] = "spec",
        title: Annotated[
            str | None,
            Field(description="(promote) Optional new title override."),
        ] = None,
        epic_id: Annotated[
            str | None,
            Field(description="(promote) Parent epic ID (e.g. 'E-0001')."),
        ] = None,
        depends_on: Annotated[
            list[str] | None,
            Field(description="(promote) Prerequisite spec IDs list."),
        ] = None,
        version: Annotated[
            str | None,
            Field(description="(promote) Target release version (e.g. '1.3.0')."),
        ] = None,
        author: Annotated[
            str | None,
            Field(description="(promote) Author handle (or SPECHATCH_AUTHOR)."),
        ] = None,
    ) -> dict[str, Any]:
        """Single-spec state transitions for one spec_id (e.g. '000042', 'BS-0001'): transition (status, force, remote), step, claim/release (ttl_seconds, force; Incubator auth), revise (summary, added/modified/removed, no_local_delta), or promote (to_kind, title, epic_id, depends_on, version, author, force, remote). Use spechatch_roadmap_sync for repo-wide roadmap regeneration."""
        if action == "transition":
            if not (status or "").strip():
                raise ValueError("Parameter 'status' is required when action='transition'.")
            return toolset.transition(
                spec_id=spec_id,
                status=(status or "").strip(),
                version=version,
                force=force,
                remote=remote,
            )
        if action == "step":
            return toolset.step(spec_id=spec_id, remote=remote)
        if action == "claim":
            return toolset.claim(
                spec_id=spec_id,
                ttl_seconds=ttl_seconds,
                force=force,
                release=False,
            )
        if action == "release":
            return toolset.claim(
                spec_id=spec_id,
                ttl_seconds=ttl_seconds,
                force=force,
                release=True,
            )
        if action == "revise":
            if not (summary or "").strip():
                raise ValueError("Parameter 'summary' is required when action='revise'.")
            return toolset.revise(
                spec_id=spec_id,
                summary=(summary or "").strip(),
                added=added,
                modified=modified,
                removed=removed,
                no_local_delta=no_local_delta,
            )
        if action == "promote":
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
        raise ValueError(
            f"Unsupported lifecycle action '{action}'. Expected step, claim, release, revise, or promote."
        )

    @_tool(
        annotations=_tool_annotations(
            read_only=True, destructive=False, idempotent=True, open_world=True
        )
    )
    def spechatch_epic(
        epic_id: Annotated[
            str,
            Field(description="Epic ID (e.g. 'E-0001') to inspect."),
        ],
        action: Annotated[
            Literal["status", "next"],
            Field(description="'status' progress or 'next' ready specs."),
        ] = "status",
        remote: Annotated[
            bool | None,
            Field(description="Use Incubator (null=auto, false=local)."),
        ] = None,
    ) -> dict[str, Any]:
        """Query epic roll-up progress (action='status', default) or ready unblocked children (action='next') for epic_id (e.g. 'E-0001'). Parameters: remote=null (default) auto-syncs with local fallback, remote=false forces local disk, and remote=true requires Incubator (needed for live multi-agent leases). Strictly read-only; never mutates files and surfaces failures in structured JSON."""
        if action == "status":
            return toolset.epic_status(epic_id=epic_id, remote=remote)
        if action == "next":
            return toolset.epic_next(epic_id=epic_id, remote=remote)
        raise ValueError(f"Unsupported epic action '{action}'. Expected 'status' or 'next'.")

    @_tool(
        annotations=_tool_annotations(
            read_only=True, destructive=False, idempotent=True, open_world=True
        )
    )
    def spechatch_doctor(
        skip_remote: Annotated[
            bool,
            Field(description="Skip Incubator checks (offline mode)."),
        ] = False,
        remote_only: Annotated[
            bool,
            Field(description="Run only Incubator /health or DB ping."),
        ] = False,
        db_only: Annotated[
            bool,
            Field(description="(remote_only) Ping database directly."),
        ] = False,
        timeout: Annotated[
            float,
            Field(description="HTTP timeout in seconds (default 5)."),
        ] = 5.0,
        strict: Annotated[
            bool,
            Field(description="Treat warnings as failing errors."),
        ] = False,
    ) -> dict[str, Any]:
        """Operational setup and connectivity diagnostics (config, constitution, hooks, runners, required env vars, Incubator/DB reachability); remote_only=true pings Incubator/DB only (db_only, timeout=5.0s). Strictly read-only without echoing secret values, and never scans code for leaks or CVEs (use spechatch_security for vulnerability scanning)."""
        if remote_only:
            return toolset.healthcheck(db_only=db_only, timeout=timeout)
        return toolset.doctor(skip_remote=skip_remote, timeout=timeout, strict=strict)

    @_tool(
        annotations=_tool_annotations(
            read_only=True, destructive=False, idempotent=True, open_world=False
        )
    )
    def spechatch_security(
        mode: Annotated[
            Literal["audit", "scan", "all"],
            Field(description="'audit' (L1), 'scan' (L2), or 'all'."),
        ] = "audit",
        category: Annotated[
            Literal["all", "secrets", "ai-rules", "workspace", "ci"],
            Field(description="(audit) Category filter (default 'all')."),
        ] = "all",
        scanners: Annotated[
            list[str] | None,
            Field(description="(scan/all) Scanner names; omit for all."),
        ] = None,
        fail_on: Annotated[
            Literal["critical", "high", "medium", "low"] | None,
            Field(description="Minimum failing severity (default high)."),
        ] = None,
        allow_missing: Annotated[
            bool,
            Field(description="(scan/all) Warn on missing binaries."),
        ] = False,
    ) -> dict[str, Any]:
        """Threat and vulnerability scanner across repo files: Layer 1 static leak/AI-rule prompt-injection/CI audit (mode='audit', category), Layer 2 external SARIF/CVE scanners ('scan', scanners, allow_missing), or both ('all'), gated by fail_on. Never checks setup or Incubator connectivity (use spechatch_doctor). Masks secret previews in JSON."""
        if mode == "audit":
            return toolset.security_audit(category=category, fail_on=fail_on or "high")
        if mode == "scan":
            return toolset.security_scan(
                scanners=scanners,
                include_audit=False,
                fail_on=fail_on,
                allow_missing=allow_missing,
            )
        if mode == "all":
            return toolset.security_scan(
                scanners=scanners,
                include_audit=True,
                fail_on=fail_on,
                allow_missing=allow_missing,
            )
        raise ValueError(f"Unsupported security mode '{mode}'. Expected 'audit', 'scan', or 'all'.")

    @_tool(
        annotations=_tool_annotations(
            read_only=False, destructive=False, idempotent=True, open_world=True
        )
    )
    def spechatch_test_run(
        runner: Annotated[
            str | None,
            Field(description="Runner name (e.g. 'pytest'); omit=all."),
        ] = None,
        commit: Annotated[
            str | None,
            Field(description="Git commit SHA (auto-detected if omitted)."),
        ] = None,
        branch: Annotated[
            str | None,
            Field(description="Git branch name (auto-detected if omitted)."),
        ] = None,
        remote: Annotated[
            bool | None,
            Field(description="Ingest JUnit to Incubator (null=auto)."),
        ] = None,
    ) -> dict[str, Any]:
        """Run configured test runners (local subprocesses), attribute JUnit XML results to owning specs, and optionally ingest into Incubator. Parameters: runner (e.g. 'pytest') defaults to null (runs all configured runners); commit (Git SHA) and branch auto-detect from HEAD when omitted; remote defaults to null (auto-sync), false=local only, true=force Incubator ingest (requires API key). Writes temporary JUnit XML and returns structured pass/error JSON."""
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
    def spechatch_version(
        action: Annotated[
            Literal["show", "bump"],
            Field(description="'show' reads version; 'bump' updates manifests."),
        ] = "show",
        target: Annotated[
            str,
            Field(description="Bump target: patch, minor, major, or 'X.Y.Z'."),
        ] = "patch",
        scheme: Annotated[
            Literal["semver", "calver"],
            Field(description="Scheme: 'semver' (X.Y.Z) or 'calver' (YYYY.MM.N)."),
        ] = "semver",
        pre: Annotated[
            str | None,
            Field(description="Optional prerelease suffix (e.g. 'rc.1')."),
        ] = None,
        files: Annotated[
            list[str] | None,
            Field(description="Manifest files to update (auto if omitted)."),
        ] = None,
        dry_run: Annotated[
            bool,
            Field(description="Preview version/file diffs without writing."),
        ] = False,
        no_lock: Annotated[
            bool,
            Field(description="Skip uv sync / lockfile refresh after bump."),
        ] = False,
        remote: Annotated[
            bool | None,
            Field(description="Sync/bump on Incubator (null=auto_sync)."),
        ] = None,
        changelog: Annotated[
            bool | None,
            Field(description="Sync CHANGELOG.md (null=changelog.auto_sync)."),
        ] = None,
    ) -> dict[str, Any]:
        """Inspect (action='show', default) or bump (action='bump') versions across pyproject.toml, uv.lock, README.md, and manifests. Parameters: target (patch|minor|major|'X.Y.Z', default 'patch'), scheme ('semver'|'calver', default 'semver'), pre (e.g. 'rc.1'), files (omit=auto-detect), dry_run, and no_lock apply when action='bump'; remote (null=auto-sync, false=local). show/dry_run are read-only; bump edits manifests and runs uv sync unless no_lock=true; errors return JSON."""
        return toolset.version(
            action=action,
            target=target,
            scheme=scheme,
            pre=pre,
            files=files,
            dry_run=dry_run,
            no_lock=no_lock,
            remote=remote,
            changelog=changelog,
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
