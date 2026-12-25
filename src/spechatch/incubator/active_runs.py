"""Thread-safe ephemeral in-memory registry of active per-user test runs for the Live Spec Board."""

from __future__ import annotations

import threading
from datetime import UTC, datetime, timedelta
from typing import Literal

from pydantic import BaseModel, Field

from spechatch.incubator.crypto import new_id

TestRunMode = Literal["standard", "regression"]


class ActiveTestRun(BaseModel):
    """In-flight test runner session tracked per project and actor."""

    run_id: str
    project_slug: str
    actor: str
    runner: str | None = None
    branch: str | None = None
    commit_sha: str | None = None
    mode: TestRunMode = "standard"
    target_spec_ids: list[str] = Field(default_factory=list)
    started_at: datetime
    expires_at: datetime


class ActiveTestRunRegistry:
    """Thread-safe per-project registry with automatic TTL expiration (no zombie spinners)."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._runs: dict[str, dict[str, ActiveTestRun]] = {}

    def _prune_locked(self, project_slug: str, now: datetime) -> dict[str, ActiveTestRun]:
        bucket = self._runs.get(project_slug)
        if not bucket:
            return {}
        expired = [rid for rid, run in bucket.items() if run.expires_at <= now]
        for rid in expired:
            bucket.pop(rid, None)
        if not bucket:
            self._runs.pop(project_slug, None)
            return {}
        return bucket

    def start(
        self,
        project_slug: str,
        *,
        actor: str,
        run_id: str | None = None,
        runner: str | None = None,
        branch: str | None = None,
        commit_sha: str | None = None,
        mode: TestRunMode = "standard",
        target_spec_ids: list[str] | None = None,
        ttl_seconds: int = 600,
        now: datetime | None = None,
    ) -> ActiveTestRun:
        """Register or refresh an active test run for `(project_slug, actor)`."""
        ts = now if now is not None else datetime.now(UTC)
        rid = (run_id or "").strip() or new_id("run")
        entry = ActiveTestRun(
            run_id=rid,
            project_slug=project_slug,
            actor=actor,
            runner=runner,
            branch=branch,
            commit_sha=commit_sha,
            mode=mode,
            target_spec_ids=list(dict.fromkeys(target_spec_ids or [])),
            started_at=ts,
            expires_at=ts + timedelta(seconds=max(10, min(int(ttl_seconds), 3600))),
        )
        with self._lock:
            self._prune_locked(project_slug, ts)
            bucket = self._runs.setdefault(project_slug, {})
            bucket[rid] = entry
        return entry

    def finish(
        self,
        project_slug: str,
        *,
        run_id: str | None = None,
        actor: str | None = None,
        runner: str | None = None,
        branch: str | None = None,
        now: datetime | None = None,
    ) -> list[ActiveTestRun]:
        """Remove matching active test run(s) without disturbing other users' concurrent runs."""
        ts = now if now is not None else datetime.now(UTC)
        removed: list[ActiveTestRun] = []
        with self._lock:
            bucket = self._prune_locked(project_slug, ts)
            if not bucket:
                return []
            if run_id:
                found = bucket.pop(run_id, None)
                if found is not None:
                    removed.append(found)
            elif actor:
                matching_ids = [
                    rid
                    for rid, item in bucket.items()
                    if item.actor == actor
                    and (runner is None or item.runner == runner)
                    and (branch is None or item.branch == branch)
                ]
                for rid in matching_ids:
                    removed.append(bucket.pop(rid))
            if not bucket:
                self._runs.pop(project_slug, None)
        return removed

    def list_active(
        self,
        project_slug: str,
        *,
        now: datetime | None = None,
    ) -> list[ActiveTestRun]:
        """Return all non-expired active test runs for `project_slug` ordered by `started_at`."""
        ts = now if now is not None else datetime.now(UTC)
        with self._lock:
            bucket = self._prune_locked(project_slug, ts)
            items = list(bucket.values())
        items.sort(key=lambda item: (item.started_at, item.run_id))
        return items

    def clear(self) -> None:
        """Clear all tracked runs (used in test teardown)."""
        with self._lock:
            self._runs.clear()


_ACTIVE_TEST_RUNS = ActiveTestRunRegistry()


def get_active_test_run_registry() -> ActiveTestRunRegistry:
    """Return the global in-process active test-run registry."""
    return _ACTIVE_TEST_RUNS
