"""Zero-dependency stdlib HTTP client for communicating with a spechatch incubator server."""

from __future__ import annotations

import hashlib
import http.client
import json
import time
import urllib.error
import urllib.request
from collections.abc import Iterator
from contextlib import contextmanager
from contextvars import ContextVar
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from spechatch.config import ProjectConfig
from spechatch.settings import load_settings
from spechatch.specs import SpecRecord, _resolve_effective_counter


class IncubatorClientError(Exception):
    """Raised when an HTTP request to the spechatch incubator fails."""

    def __init__(self, message: str, *, status_code: int | None = None) -> None:
        super().__init__(message)
        self.status_code = status_code


def make_idempotency_key(project: str, kind: str, slug: str, actor: str = "") -> str:
    """Derive a deterministic Idempotency-Key for retried `POST /ids` calls."""
    raw = f"{project}:{kind}:{slug}:{actor}".encode()
    return hashlib.sha256(raw).hexdigest()[:32]


DEFAULT_CLIENT_TIMEOUT: float = 30.0
_cli_timeout_override: ContextVar[float | None] = ContextVar(
    "spechatch_cli_timeout_override",
    default=None,
)


@contextmanager
def override_client_timeout(timeout: float | None) -> Iterator[None]:
    """Temporarily override the default IncubatorClient HTTP timeout for the current context."""
    if timeout is None:
        yield
        return
    token = _cli_timeout_override.set(timeout)
    try:
        yield
    finally:
        _cli_timeout_override.reset(token)


class IncubatorClient:
    """Thin stdlib `urllib.request` client for the spechatch incubator HTTP API."""

    def __init__(
        self,
        *,
        base_url: str,
        api_key: str | None = None,
        timeout: float | None = None,
    ) -> None:
        self.base_url = base_url.rstrip("/")
        self.api_key = api_key
        if timeout is not None:
            self.timeout = timeout
        else:
            cli_override = _cli_timeout_override.get()
            self.timeout = cli_override if cli_override is not None else DEFAULT_CLIENT_TIMEOUT

    @classmethod
    def from_project(
        cls,
        config: ProjectConfig,
        *,
        cwd: Path | None = None,
        global_env: Path | None = None,
        timeout: float | None = None,
    ) -> IncubatorClient:
        """Construct an IncubatorClient using project-prefixed > shared settings."""
        settings = load_settings(
            cwd=cwd,
            global_env=global_env,
            secret_prefix=config.secret_prefix,
        )
        effective_timeout = (
            timeout
            if timeout is not None
            else (
                _cli_timeout_override.get()
                if _cli_timeout_override.get() is not None
                else settings.timeout
            )
        )
        return cls(
            base_url=settings.url,
            api_key=settings.effective_api_key,
            timeout=effective_timeout,
        )

    def _request(
        self,
        method: str,
        path: str,
        *,
        payload: dict[str, Any] | None = None,
        extra_headers: dict[str, str] | None = None,
    ) -> Any:
        url = f"{self.base_url}{path}"
        headers: dict[str, str] = {"Accept": "application/json"}
        if self.api_key:
            headers["Authorization"] = f"Bearer {self.api_key}"
        if extra_headers:
            headers.update(extra_headers)

        data: bytes | None = None
        if payload is not None:
            data = json.dumps(payload).encode("utf-8")
            headers["Content-Type"] = "application/json"

        req = urllib.request.Request(url, data=data, headers=headers, method=method)
        try:
            with urllib.request.urlopen(req, timeout=self.timeout) as resp:
                body = resp.read().decode("utf-8")
                return json.loads(body) if body else None
        except urllib.error.HTTPError as exc:
            detail = exc.read().decode("utf-8", errors="replace")
            raise IncubatorClientError(
                f"Incubator HTTP {exc.code} on {method} {path}: {detail}",
                status_code=exc.code,
            ) from exc
        except urllib.error.URLError as exc:
            if isinstance(exc.reason, TimeoutError):
                raise IncubatorClientError(
                    f"Incubator request timed out after {self.timeout:g}s on {method} {path} "
                    f"({self.base_url}). Try increasing SPECHATCH_TIMEOUT or passing --timeout."
                ) from exc
            raise IncubatorClientError(
                f"Could not reach incubator at {self.base_url}: {exc.reason}"
            ) from exc
        except TimeoutError as exc:
            raise IncubatorClientError(
                f"Incubator request timed out after {self.timeout:g}s on {method} {path} "
                f"({self.base_url}). Try increasing SPECHATCH_TIMEOUT or passing --timeout."
            ) from exc
        except (http.client.HTTPException, OSError) as exc:
            raise IncubatorClientError(
                f"Incubator connection failed on {method} {path} ({self.base_url}): {exc}"
            ) from exc

    def health(self) -> dict[str, Any]:
        """Probe `/api/spechatch/v1/health`, returning server + DB health and HTTP latency."""
        start = time.perf_counter()
        try:
            result: dict[str, Any] = self._request("GET", "/api/spechatch/v1/health")
            elapsed_ms = round((time.perf_counter() - start) * 1000.0, 2)
            result.setdefault("status", "ok")
            result["http_status"] = 200
            result["http_latency_ms"] = elapsed_ms
            result["url"] = self.base_url
            return result
        except IncubatorClientError as exc:
            elapsed_ms = round((time.perf_counter() - start) * 1000.0, 2)
            if exc.status_code == 503:
                # Parse structured degraded health payload when server returned 503
                marker = ": "
                raw_detail = str(exc).split(marker, 1)[-1]
                try:
                    parsed = json.loads(raw_detail)
                    if isinstance(parsed, dict):
                        parsed.setdefault("status", "degraded")
                        parsed["http_status"] = 503
                        parsed["http_latency_ms"] = elapsed_ms
                        parsed["url"] = self.base_url
                        return parsed
                except json.JSONDecodeError:
                    pass
            raise

    def auth_me(self) -> dict[str, Any]:
        """Probe `/api/spechatch/v1/auth/me` to verify the active API key and return caller identity."""
        result: dict[str, Any] = self._request("GET", "/api/spechatch/v1/auth/me")
        return result

    def allocate_id(
        self,
        project_slug: str,
        *,
        counter_name: str,
        prefix: str = "",
        start: int = 1,
        pad: int = 6,
        step: int = 1,
        idempotency_key: str,
    ) -> dict[str, Any]:
        result: dict[str, Any] = self._request(
            "POST",
            f"/api/spechatch/v1/projects/{project_slug}/ids",
            payload={
                "counter_name": counter_name,
                "prefix": prefix,
                "start": start,
                "pad": pad,
                "step": step,
            },
            extra_headers={"Idempotency-Key": idempotency_key},
        )
        return result

    @staticmethod
    def _parse_spec_timestamp(raw: str | None) -> str | None:
        """Normalize frontmatter created/updated timestamp into a UTC ISO-8601 string."""
        if not raw or not isinstance(raw, str):
            return None
        text = raw.strip()
        if not text:
            return None
        for fmt in ("%Y-%m-%d %H:%M:%S", "%Y-%m-%d %H:%M", "%Y-%m-%d"):
            try:
                dt = datetime.strptime(text, fmt).replace(tzinfo=UTC)
                return dt.isoformat()
            except ValueError:
                continue
        try:
            dt = datetime.fromisoformat(text.replace("Z", "+00:00"))
            dt = dt.replace(tzinfo=UTC) if dt.tzinfo is None else dt.astimezone(UTC)
            return dt.isoformat()
        except ValueError:
            return None

    @staticmethod
    def _spec_to_roadmap_payload(
        spec: SpecRecord,
        *,
        owner: str | None = None,
        constitution_hash: str | None = None,
    ) -> dict[str, Any]:
        payload: dict[str, Any] = {
            "spec_id": spec.id,
            "kind": spec.kind,
            "title": spec.title,
            "status": spec.status,
            "epic_id": spec.epic_id,
            "depends_on": spec.depends_on,
            "version": spec.version,
            "owner": owner or (spec.authors[0] if spec.authors else None),
            "content_hash": spec.content_hash,
            "constitution_hash": constitution_hash,
            "tasks_done": spec.tasks_done,
            "tasks_total": spec.tasks_total,
            "estimate": spec.estimate,
            "closed_reason": spec.closed_reason,
            "links": [lnk.to_frontmatter_dict() for lnk in spec.links],
        }
        created_iso = IncubatorClient._parse_spec_timestamp(spec.created)
        updated_iso = IncubatorClient._parse_spec_timestamp(spec.updated)
        if created_iso is not None:
            payload["created_at"] = created_iso
        if updated_iso is not None:
            payload["updated_at"] = updated_iso
        return payload

    def upsert_roadmap(
        self,
        project_slug: str,
        *,
        spec: SpecRecord,
        owner: str | None = None,
        constitution_hash: str | None = None,
    ) -> dict[str, Any]:
        result: dict[str, Any] = self._request(
            "POST",
            f"/api/spechatch/v1/projects/{project_slug}/roadmap",
            payload=self._spec_to_roadmap_payload(
                spec, owner=owner, constitution_hash=constitution_hash
            ),
        )
        return result

    def upsert_roadmap_bulk(
        self,
        project_slug: str,
        *,
        specs: list[SpecRecord],
        owner: str | None = None,
        constitution_hash: str | None = None,
    ) -> dict[str, Any]:
        """Bulk-upsert specs in a single request, falling back to per-spec POST on older servers (404/405)."""
        items = [
            self._spec_to_roadmap_payload(spec, owner=owner, constitution_hash=constitution_hash)
            for spec in specs
        ]
        try:
            result: dict[str, Any] = self._request(
                "POST",
                f"/api/spechatch/v1/projects/{project_slug}/roadmap/bulk",
                payload={"specs": items},
            )
            return result
        except IncubatorClientError as exc:
            if exc.status_code not in (404, 405):
                raise
            for spec in specs:
                self.upsert_roadmap(
                    project_slug,
                    spec=spec,
                    owner=owner,
                    constitution_hash=constitution_hash,
                )
            return {
                "project_slug": project_slug,
                "total": len(specs),
                "created": 0,
                "updated": len(specs),
                "unchanged": 0,
                "fallback": True,
            }

    def get_roadmap(self, project_slug: str) -> list[dict[str, Any]]:
        result: list[dict[str, Any]] = self._request(
            "GET",
            f"/api/spechatch/v1/projects/{project_slug}/roadmap",
        )
        return result

    def record_test(
        self,
        project_slug: str,
        spec_id: str,
        *,
        result_status: str,
        content_hash: str | None = None,
        commit_sha: str | None = None,
        executed_count: int = 0,
        failed_count: int = 0,
    ) -> dict[str, Any]:
        result: dict[str, Any] = self._request(
            "POST",
            f"/api/spechatch/v1/projects/{project_slug}/specs/{spec_id}/tests",
            payload={
                "result": result_status,
                "content_hash": content_hash,
                "commit_sha": commit_sha,
                "executed_count": executed_count,
                "failed_count": failed_count,
            },
        )
        return result

    def abandon_spec(self, project_slug: str, spec_id: str) -> dict[str, Any]:
        result: dict[str, Any] = self._request(
            "POST",
            f"/api/spechatch/v1/projects/{project_slug}/specs/{spec_id}/abandon",
            payload={},
        )
        return result

    @staticmethod
    def _build_counters_payload(
        config: ProjectConfig,
        specs: list[SpecRecord],
    ) -> list[dict[str, Any]]:
        counter_max: dict[str, int] = {}
        counter_meta: dict[str, tuple[str, int, int, int]] = {}

        for kind in config.paths.kinds:
            eff_name, cfg = _resolve_effective_counter(config, kind)
            prefix = cfg.prefix or ""
            start = cfg.start if cfg.start is not None else 1
            pad = cfg.pad if cfg.pad is not None else 6
            step = cfg.step if cfg.step is not None else 1
            counter_meta[eff_name] = (prefix, start, pad, step)

        for spec in specs:
            eff_name, cfg = _resolve_effective_counter(config, spec.kind)
            prefix = cfg.prefix or ""
            if prefix and not spec.id.startswith(prefix):
                continue
            num_part = spec.id[len(prefix) :]
            if num_part.isdigit():
                val = int(num_part)
                if eff_name not in counter_max or val > counter_max[eff_name]:
                    counter_max[eff_name] = val

        counters_payload: list[dict[str, Any]] = []
        for eff_name, (prefix, start, pad, step) in sorted(counter_meta.items()):
            highest = counter_max.get(eff_name)
            next_val = start if highest is None else max(start, highest + step)
            counters_payload.append(
                {
                    "counter_name": eff_name,
                    "prefix": prefix,
                    "next_value": next_val,
                    "pad": pad,
                    "step": step,
                }
            )
        return counters_payload

    def bootstrap(
        self,
        config: ProjectConfig,
        specs: list[SpecRecord],
    ) -> dict[str, Any]:
        """Compute highest existing counter values from `specs` and seed the incubator."""
        counters_payload = self._build_counters_payload(config, specs)

        specs_payload = [
            {
                "spec_id": s.id,
                "kind": s.kind,
                "title": s.title,
                "status": s.status,
                "epic_id": s.epic_id,
                "depends_on": s.depends_on,
                "version": s.version,
                "owner": s.authors[0] if s.authors else None,
                "content_hash": s.content_hash,
                "tasks_done": s.tasks_done,
                "tasks_total": s.tasks_total,
            }
            for s in specs
        ]

        result: dict[str, Any] = self._request(
            "POST",
            f"/api/spechatch/v1/projects/{config.project}/bootstrap",
            payload={"counters": counters_payload, "specs": specs_payload},
        )
        return result

    def reconcile(
        self,
        config: ProjectConfig,
        specs: list[SpecRecord],
        *,
        dry_run: bool = False,
    ) -> dict[str, Any]:
        """Prune orphaned ledger rows and reconcile Incubator SpecCounters against Git."""
        counters_payload = self._build_counters_payload(config, specs)
        valid_ids = [s.id for s in specs]
        result: dict[str, Any] = self._request(
            "POST",
            f"/api/spechatch/v1/projects/{config.project}/reconcile",
            payload={
                "valid_spec_ids": valid_ids,
                "counters": counters_payload,
                "dry_run": dry_run,
            },
        )
        return result

    def approve_spec(
        self,
        project_slug: str,
        spec_id: str,
        *,
        phase: str,
        content_hash: str | None = None,
        constitution_hash: str | None = None,
        comment: str | None = None,
    ) -> dict[str, Any]:
        result: dict[str, Any] = self._request(
            "POST",
            f"/api/spechatch/v1/projects/{project_slug}/specs/{spec_id}/approvals",
            payload={
                "phase": phase,
                "content_hash": content_hash,
                "constitution_hash": constitution_hash,
                "comment": comment,
            },
        )
        return result

    def list_approvals(self, project_slug: str, spec_id: str) -> list[dict[str, Any]]:
        result: list[dict[str, Any]] = self._request(
            "GET",
            f"/api/spechatch/v1/projects/{project_slug}/specs/{spec_id}/approvals",
        )
        return result

    def revise_spec(
        self,
        project_slug: str,
        spec_id: str,
        *,
        summary: str,
        added: list[str] | None = None,
        modified: list[str] | None = None,
        removed: list[str] | None = None,
    ) -> dict[str, Any]:
        result: dict[str, Any] = self._request(
            "POST",
            f"/api/spechatch/v1/projects/{project_slug}/specs/{spec_id}/revise",
            payload={
                "summary": summary,
                "added": added or [],
                "modified": modified or [],
                "removed": removed or [],
            },
        )
        return result

    def claim_spec(
        self,
        project_slug: str,
        spec_id: str,
        *,
        ttl_seconds: int = 1800,
        force: bool = False,
    ) -> dict[str, Any]:
        result: dict[str, Any] = self._request(
            "POST",
            f"/api/spechatch/v1/projects/{project_slug}/specs/{spec_id}/claim",
            payload={"ttl_seconds": ttl_seconds, "force": force},
        )
        return result

    def release_claim(self, project_slug: str, spec_id: str) -> dict[str, Any]:
        result: dict[str, Any] = self._request(
            "DELETE",
            f"/api/spechatch/v1/projects/{project_slug}/specs/{spec_id}/claim",
        )
        return result

    def get_epic_progress(self, project_slug: str, epic_id: str) -> dict[str, Any]:
        result: dict[str, Any] = self._request(
            "GET",
            f"/api/spechatch/v1/projects/{project_slug}/epics/{epic_id}",
        )
        return result

    def get_epic_next(self, project_slug: str, epic_id: str) -> dict[str, Any]:
        result: dict[str, Any] = self._request(
            "GET",
            f"/api/spechatch/v1/projects/{project_slug}/epics/{epic_id}/next",
        )
        return result

    def get_context(
        self,
        project_slug: str,
        *,
        spec_id: str | None = None,
    ) -> dict[str, Any]:
        path = f"/api/spechatch/v1/projects/{project_slug}/context"
        if spec_id:
            path = f"{path}?spec_id={spec_id}"
        result: dict[str, Any] = self._request("GET", path)
        return result

    def start_test_run(
        self,
        project_slug: str,
        *,
        run_id: str | None = None,
        runner: str | None = None,
        branch: str | None = None,
        commit_sha: str | None = None,
        mode: str = "auto",
        target_spec_ids: list[str] | None = None,
        ttl_seconds: int = 600,
    ) -> dict[str, Any]:
        payload: dict[str, Any] = {
            "run_id": run_id,
            "runner": runner,
            "branch": branch,
            "commit_sha": commit_sha,
            "mode": mode,
            "target_spec_ids": target_spec_ids or [],
            "ttl_seconds": ttl_seconds,
        }
        result: dict[str, Any] = self._request(
            "POST",
            f"/api/spechatch/v1/projects/{project_slug}/tests/start",
            payload=payload,
        )
        return result

    def finish_test_run(
        self,
        project_slug: str,
        *,
        run_id: str | None = None,
        runner: str | None = None,
        branch: str | None = None,
    ) -> dict[str, Any]:
        result: dict[str, Any] = self._request(
            "POST",
            f"/api/spechatch/v1/projects/{project_slug}/tests/finish",
            payload={
                "run_id": run_id,
                "runner": runner,
                "branch": branch,
            },
        )
        return result

    def ingest_tests(
        self,
        project_slug: str,
        *,
        results: list[dict[str, Any]],
        commit_sha: str | None = None,
        branch: str | None = None,
        run_id: str | None = None,
    ) -> dict[str, Any]:
        payload: dict[str, Any] = {
            "commit_sha": commit_sha,
            "branch": branch,
            "results": results,
        }
        if run_id is not None:
            payload["run_id"] = run_id
        result: dict[str, Any] = self._request(
            "POST",
            f"/api/spechatch/v1/projects/{project_slug}/tests/ingest",
            payload=payload,
        )
        return result

    def create_webhook(
        self,
        project_slug: str,
        *,
        url: str,
        events: list[str] | None = None,
        payload_format: str = "json",
        payload_template: str | None = None,
        secret: str | None = None,
    ) -> dict[str, Any]:
        payload: dict[str, Any] = {
            "url": url,
            "events": events or [],
            "payload_format": payload_format,
            "secret": secret,
        }
        if payload_template is not None:
            payload["payload_template"] = payload_template
        result: dict[str, Any] = self._request(
            "POST",
            f"/api/spechatch/v1/projects/{project_slug}/webhooks",
            payload=payload,
        )
        return result

    def list_webhooks(self, project_slug: str) -> list[dict[str, Any]]:
        result: list[dict[str, Any]] = self._request(
            "GET",
            f"/api/spechatch/v1/projects/{project_slug}/webhooks",
        )
        return result

    def update_webhook(
        self,
        project_slug: str,
        webhook_id: str,
        *,
        events: list[str] | None = None,
        payload_format: str | None = None,
        payload_template: str | None = None,
        clear_template: bool = False,
        is_active: bool | None = None,
    ) -> dict[str, Any]:
        body: dict[str, Any] = {}
        if events is not None:
            body["events"] = events
        if payload_format is not None:
            body["payload_format"] = payload_format
        if payload_template is not None:
            body["payload_template"] = payload_template
        if clear_template:
            body["clear_template"] = True
        if is_active is not None:
            body["is_active"] = is_active
        result: dict[str, Any] = self._request(
            "PATCH",
            f"/api/spechatch/v1/projects/{project_slug}/webhooks/{webhook_id}",
            payload=body,
        )
        return result

    def test_webhook(self, project_slug: str, webhook_id: str) -> dict[str, Any]:
        result: dict[str, Any] = self._request(
            "POST",
            f"/api/spechatch/v1/projects/{project_slug}/webhooks/{webhook_id}/test",
        )
        return result

    def list_webhook_deliveries(
        self,
        project_slug: str,
        webhook_id: str,
        *,
        limit: int = 20,
    ) -> list[dict[str, Any]]:
        result: list[dict[str, Any]] = self._request(
            "GET",
            f"/api/spechatch/v1/projects/{project_slug}/webhooks/{webhook_id}/deliveries?limit={limit}",
        )
        return result

    def delete_webhook(self, project_slug: str, webhook_id: str) -> dict[str, Any]:
        result: dict[str, Any] = self._request(
            "DELETE",
            f"/api/spechatch/v1/projects/{project_slug}/webhooks/{webhook_id}",
        )
        return result

    def notify_roadmap_summary(
        self,
        project_slug: str,
        summary_data: dict[str, Any],
        *,
        webhook_id: str | None = None,
    ) -> dict[str, Any]:
        body = dict(summary_data)
        if webhook_id is not None:
            body["webhook_id"] = webhook_id
        result: dict[str, Any] = self._request(
            "POST",
            f"/api/spechatch/v1/projects/{project_slug}/roadmap/summarize/notify",
            payload=body,
        )
        return result

    def get_project_settings(self, project_slug: str) -> dict[str, Any]:
        result: dict[str, Any] = self._request(
            "GET",
            f"/api/spechatch/v1/projects/{project_slug}/settings",
        )
        return result

    def update_project_settings(
        self,
        project_slug: str,
        *,
        updates: dict[str, Any],
    ) -> dict[str, Any]:
        result: dict[str, Any] = self._request(
            "PATCH",
            f"/api/spechatch/v1/projects/{project_slug}/settings",
            payload=updates,
        )
        return result

    def get_project_version(self, project_slug: str) -> dict[str, Any]:
        result: dict[str, Any] = self._request(
            "GET",
            f"/api/spechatch/v1/projects/{project_slug}/version",
        )
        return result

    def bump_project_version(
        self,
        project_slug: str,
        *,
        target: str = "patch",
        scheme: str = "semver",
        pre: str | None = None,
        local_version: str | None = None,
        idempotency_key: str | None = None,
    ) -> dict[str, Any]:
        payload: dict[str, Any] = {
            "target": target,
            "scheme": scheme,
        }
        if pre is not None:
            payload["pre"] = pre
        if local_version is not None:
            payload["local_version"] = local_version
        extra_headers = {"Idempotency-Key": idempotency_key} if idempotency_key else None
        result: dict[str, Any] = self._request(
            "POST",
            f"/api/spechatch/v1/projects/{project_slug}/version/bump",
            payload=payload,
            extra_headers=extra_headers,
        )
        return result

    # --- User, API Key, Project, Member & Audit Management ---

    def list_users(self) -> list[dict[str, Any]]:
        result: list[dict[str, Any]] = self._request("GET", "/api/spechatch/v1/users")
        return result

    def create_user(
        self,
        *,
        username: str,
        password: str,
        full_name: str | None = None,
        role: str = "member",
    ) -> dict[str, Any]:
        payload: dict[str, Any] = {
            "username": username,
            "password": password,
            "role": role,
        }
        if full_name is not None:
            payload["full_name"] = full_name
        result: dict[str, Any] = self._request("POST", "/api/spechatch/v1/users", payload=payload)
        return result

    def update_user(
        self,
        user_id: str,
        *,
        full_name: str | None = None,
        role: str | None = None,
        is_active: bool | None = None,
    ) -> dict[str, Any]:
        payload: dict[str, Any] = {}
        if full_name is not None:
            payload["full_name"] = full_name
        if role is not None:
            payload["role"] = role
        if is_active is not None:
            payload["is_active"] = is_active
        result: dict[str, Any] = self._request(
            "PATCH", f"/api/spechatch/v1/users/{user_id}", payload=payload
        )
        return result

    def resolve_user_id(self, identifier: str) -> str:
        """Resolve a username or `usr_*` ID to a canonical user ID via `GET /users`."""
        cleaned = identifier.strip()
        if cleaned.startswith("usr_"):
            return cleaned
        users = self.list_users()
        for u in users:
            if u.get("username") == cleaned or u.get("id") == cleaned:
                return str(u["id"])
        raise IncubatorClientError(f"User '{identifier}' not found.")

    def list_api_keys(self, user_id: str) -> list[dict[str, Any]]:
        result: list[dict[str, Any]] = self._request(
            "GET", f"/api/spechatch/v1/users/{user_id}/api-keys"
        )
        return result

    def create_api_key(
        self,
        user_id: str,
        *,
        name: str,
        actor_type: str = "human",
        scopes: list[str] | None = None,
        expires_in_days: int | None = None,
    ) -> dict[str, Any]:
        payload: dict[str, Any] = {
            "name": name,
            "actor_type": actor_type,
        }
        if scopes is not None:
            payload["scopes"] = scopes
        if expires_in_days is not None:
            payload["expires_in_days"] = expires_in_days
        result: dict[str, Any] = self._request(
            "POST", f"/api/spechatch/v1/users/{user_id}/api-keys", payload=payload
        )
        return result

    def revoke_api_key(self, key_id: str) -> None:
        self._request("DELETE", f"/api/spechatch/v1/api-keys/{key_id}")

    def list_projects(self) -> list[dict[str, Any]]:
        result: list[dict[str, Any]] = self._request("GET", "/api/spechatch/v1/projects")
        return result

    def get_project(self, slug: str) -> dict[str, Any]:
        result: dict[str, Any] = self._request("GET", f"/api/spechatch/v1/projects/{slug}")
        return result

    def create_project(
        self,
        *,
        slug: str,
        name: str,
        description: str | None = None,
    ) -> dict[str, Any]:
        payload: dict[str, Any] = {"slug": slug, "name": name}
        if description is not None:
            payload["description"] = description
        result: dict[str, Any] = self._request(
            "POST", "/api/spechatch/v1/projects", payload=payload
        )
        return result

    def update_project(
        self,
        slug: str,
        *,
        name: str | None = None,
        description: str | None = None,
        is_active: bool | None = None,
    ) -> dict[str, Any]:
        payload: dict[str, Any] = {}
        if name is not None:
            payload["name"] = name
        if description is not None:
            payload["description"] = description
        if is_active is not None:
            payload["is_active"] = is_active
        result: dict[str, Any] = self._request(
            "PATCH", f"/api/spechatch/v1/projects/{slug}", payload=payload
        )
        return result

    def list_project_members(self, slug: str) -> list[dict[str, Any]]:
        result: list[dict[str, Any]] = self._request(
            "GET", f"/api/spechatch/v1/projects/{slug}/members"
        )
        return result

    def add_project_member(self, slug: str, *, user_id: str, role: str) -> dict[str, Any]:
        result: dict[str, Any] = self._request(
            "POST",
            f"/api/spechatch/v1/projects/{slug}/members",
            payload={"user_id": user_id, "role": role},
        )
        return result

    def remove_project_member(self, slug: str, *, user_id: str) -> None:
        self._request("DELETE", f"/api/spechatch/v1/projects/{slug}/members/{user_id}")

    def list_audit_events(self, *, limit: int = 50) -> list[dict[str, Any]]:
        result: list[dict[str, Any]] = self._request(
            "GET", f"/api/spechatch/v1/audit?limit={limit}"
        )
        return result

    # ------------------------------------------------------------------
    # Org Agent Pack Registry (E-0003 Phase D / 000063)
    # ------------------------------------------------------------------

    def publish_org_pack(
        self,
        *,
        name: str,
        version: str,
        files: dict[str, str],
        description: str = "",
    ) -> dict[str, Any]:
        result: dict[str, Any] = self._request(
            "POST",
            "/api/spechatch/v1/orgs/packs",
            payload={
                "name": name,
                "version": version,
                "description": description,
                "files": files,
            },
        )
        return result

    def list_org_packs(self, *, all_versions: bool = False) -> list[dict[str, Any]]:
        suffix = "?all_versions=true" if all_versions else ""
        result: list[dict[str, Any]] = self._request("GET", f"/api/spechatch/v1/orgs/packs{suffix}")
        return result

    def get_org_pack(self, name: str, *, version: str | None = None) -> dict[str, Any]:
        suffix = f"?version={version}" if version else ""
        result: dict[str, Any] = self._request(
            "GET", f"/api/spechatch/v1/orgs/packs/{name}{suffix}"
        )
        return result

    def delete_org_pack(self, name: str, version: str) -> dict[str, Any]:
        result: dict[str, Any] = self._request(
            "DELETE", f"/api/spechatch/v1/orgs/packs/{name}/{version}"
        )
        return result

    # ------------------------------------------------------------------
    # Architectural Decisions Ledger & Atomic Counters (E-0004 / 000074)
    # ------------------------------------------------------------------

    def allocate_decision_id(
        self,
        project_slug: str,
        *,
        prefix: str = "DEC-",
        start: int = 1,
        pad: int = 4,
        step: int = 1,
        local_floor: int = 0,
        idempotency_key: str | None = None,
    ) -> dict[str, Any]:
        extra_headers = {"Idempotency-Key": idempotency_key} if idempotency_key else None
        result: dict[str, Any] = self._request(
            "POST",
            f"/api/spechatch/v1/projects/{project_slug}/decisions/allocate",
            payload={
                "prefix": prefix,
                "start": start,
                "pad": pad,
                "step": step,
                "local_floor": local_floor,
            },
            extra_headers=extra_headers,
        )
        return result

    def sync_decisions(
        self,
        project_slug: str,
        *,
        decisions: list[dict[str, Any]],
        prefix: str = "DEC-",
        pad: int = 4,
        step: int = 1,
    ) -> dict[str, Any]:
        result: dict[str, Any] = self._request(
            "POST",
            f"/api/spechatch/v1/projects/{project_slug}/decisions/sync",
            payload={
                "decisions": decisions,
                "prefix": prefix,
                "pad": pad,
                "step": step,
            },
        )
        return result

    def list_decisions(
        self,
        project_slug: str,
        *,
        status: str = "active",
    ) -> list[dict[str, Any]]:
        result: list[dict[str, Any]] = self._request(
            "GET",
            f"/api/spechatch/v1/projects/{project_slug}/decisions?status={status}",
        )
        return result

    def sync_lessons(
        self,
        project_slug: str,
        *,
        lessons: list[dict[str, Any]],
        prune: bool = False,
    ) -> dict[str, Any]:
        result: dict[str, Any] = self._request(
            "POST",
            f"/api/spechatch/v1/projects/{project_slug}/lessons/sync",
            payload={
                "lessons": lessons,
                "prune": prune,
            },
        )
        return result

    def upsert_lesson(
        self,
        project_slug: str,
        lesson_id: str,
        *,
        lesson: dict[str, Any],
    ) -> dict[str, Any]:
        result: dict[str, Any] = self._request(
            "PUT",
            f"/api/spechatch/v1/projects/{project_slug}/lessons/{lesson_id}",
            payload=lesson,
        )
        return result

    def list_lessons(
        self,
        project_slug: str,
        *,
        status: str = "active",
        severity: str | None = None,
        tag: str | None = None,
    ) -> list[dict[str, Any]]:
        params: list[str] = [f"status={status}"]
        if severity:
            params.append(f"severity={severity}")
        if tag:
            params.append(f"tag={tag}")
        query = "&".join(params)
        result: list[dict[str, Any]] = self._request(
            "GET",
            f"/api/spechatch/v1/projects/{project_slug}/lessons?{query}",
        )
        return result

    def upsert_spec_link(
        self,
        project_slug: str,
        spec_id: str,
        *,
        provider: str,
        kind: str,
        ref: str,
        url: str,
        title: str | None = None,
        relation: str = "tracks",
    ) -> dict[str, Any]:
        payload: dict[str, Any] = {
            "provider": provider,
            "kind": kind,
            "ref": ref,
            "url": url,
            "relation": relation,
        }
        if title is not None:
            payload["title"] = title
        result: dict[str, Any] = self._request(
            "POST",
            f"/api/spechatch/v1/projects/{project_slug}/specs/{spec_id}/links",
            payload=payload,
        )
        return result

    def list_spec_links(
        self,
        project_slug: str,
        spec_id: str,
    ) -> dict[str, Any]:
        result: dict[str, Any] = self._request(
            "GET",
            f"/api/spechatch/v1/projects/{project_slug}/specs/{spec_id}/links",
        )
        return result

    def delete_spec_link(
        self,
        project_slug: str,
        spec_id: str,
        link_id: str,
    ) -> dict[str, Any]:
        result: dict[str, Any] = self._request(
            "DELETE",
            f"/api/spechatch/v1/projects/{project_slug}/specs/{spec_id}/links/{link_id}",
        )
        return result

    def create_board_session(
        self,
        project_slug: str,
        *,
        ttl_seconds: int = 7200,
        view: str = "board",
    ) -> dict[str, Any]:
        result: dict[str, Any] = self._request(
            "POST",
            f"/api/spechatch/v1/projects/{project_slug}/board/session",
            payload={"ttl_seconds": ttl_seconds, "view": view},
        )
        return result

    def list_project_links(self, project_slug: str) -> dict[str, Any]:
        result: dict[str, Any] = self._request(
            "GET",
            f"/api/spechatch/v1/projects/{project_slug}/links",
        )
        return result

    def query_project_links(
        self,
        project_slug: str,
        *,
        ref: str | None = None,
        provider: str | None = None,
        kind: str | None = None,
        spec_id: str | None = None,
        url: str | None = None,
    ) -> dict[str, Any]:
        payload: dict[str, Any] = {}
        if ref is not None:
            payload["ref"] = ref
        if provider is not None:
            payload["provider"] = provider
        if kind is not None:
            payload["kind"] = kind
        if spec_id is not None:
            payload["spec_id"] = spec_id
        if url is not None:
            payload["url"] = url
        result: dict[str, Any] = self._request(
            "POST",
            f"/api/spechatch/v1/projects/{project_slug}/links/query",
            payload=payload,
        )
        return result
