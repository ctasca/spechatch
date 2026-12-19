"""Local-disk epic progress roll-up and DAG-readiness computation (offline fallback)."""

from __future__ import annotations

from pathlib import Path
from typing import Any, Literal

from spechatch.config import ProjectConfig
from spechatch.specs import SpecRecord, discover_specs

_COMPLETE_STATUSES = frozenset({"done", "shipped", "promoted"})
_CLOSED_STATUSES = frozenset(
    {"deferred", "abandoned", "wont_fix", "superseded", "cancelled", "rejected", "wontfix"}
)
_ACTIVE_STATUSES = frozenset({"in_progress", "in-progress", "in_review", "in-review", "blocked"})


class LocalEpicError(Exception):
    """Raised when an epic cannot be resolved from local spec files."""


def _epic_status_category(
    config: ProjectConfig,
    status_name: str,
) -> Literal["complete", "closed", "active", "open"]:
    """Map a spec status to Incubator-compatible epic roll-up buckets."""
    lowered = status_name.strip().lower()
    if lowered in _CLOSED_STATUSES:
        return "closed"

    defn = config.statuses.definitions.get(status_name)
    if defn is not None:
        if defn.category == "complete":
            return "complete"
        if defn.category == "active":
            return "active"
        return "open"

    if lowered in _COMPLETE_STATUSES:
        return "complete"
    if lowered in _ACTIVE_STATUSES:
        return "active"
    return "open"


def _spec_to_local_child_view(spec: SpecRecord) -> dict[str, Any]:
    """Serialize a local `SpecRecord` into a child-row dict matching Incubator's schema."""
    return {
        "spec_id": spec.id,
        "kind": spec.kind,
        "title": spec.title,
        "status": spec.status,
        "epic_id": spec.epic_id,
        "version": spec.version,
        "tasks_done": spec.tasks_done,
        "tasks_total": spec.tasks_total,
        "depends_on": list(spec.depends_on),
        "claimed_by": None,
        "lease_expires_at": None,
        "lease_active": False,
    }


def compute_local_epic_progress(
    config: ProjectConfig,
    cwd: Path,
    epic_id: str,
) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    """Compute local-disk epic roll-up progress and dependency-unblocked ready specs.

    Mirrors `spechatch.incubator.routes_coordination._compute_epic_progress` without
    requiring an Incubator server. Because local Git cannot observe cross-branch soft
    leases, responses always include ``source="local"`` and ``leases_checked=False``.
    """
    specs, _ = discover_specs(config, cwd)
    by_id: dict[str, SpecRecord] = {s.id: s for s in specs}

    epic_spec = by_id.get(epic_id)
    if epic_spec is None:
        raise LocalEpicError(f"Epic '{epic_id}' not found in local specs.")
    if epic_spec.kind != "epic":
        raise LocalEpicError(f"Spec '{epic_id}' has kind '{epic_spec.kind}', expected 'epic'.")

    children = sorted(
        (s for s in specs if s.epic_id == epic_id),
        key=lambda s: s.id,
    )

    done_count = 0
    active_count = 0
    open_count = 0
    closed_count = 0
    blocked_count = 0
    ready_items: list[dict[str, Any]] = []

    for child in children:
        cat = _epic_status_category(config, child.status)
        if cat == "complete":
            done_count += 1
        elif cat == "closed":
            closed_count += 1
        elif cat == "active":
            active_count += 1
            if child.status.strip().lower() == "blocked":
                blocked_count += 1
        else:
            open_count += 1
            deps_satisfied = all(
                (dep in by_id and _epic_status_category(config, by_id[dep].status) == "complete")
                for dep in child.depends_on
            )
            if deps_satisfied:
                ready_items.append(_spec_to_local_child_view(child))
            else:
                blocked_count += 1

    required_total = len(children) - closed_count
    if required_total > 0 and done_count == required_total:
        derived_status = "ready_to_close"
    elif active_count > 0 or done_count > 0:
        derived_status = "in_progress"
    else:
        derived_status = "draft"

    progress: dict[str, Any] = {
        "epic_id": epic_spec.id,
        "title": epic_spec.title,
        "status": epic_spec.status,
        "derived_status": derived_status,
        "total": len(children),
        "done": done_count,
        "active": active_count,
        "open": open_count,
        "closed": closed_count,
        "ready": len(ready_items),
        "blocked": blocked_count,
        "children": [_spec_to_local_child_view(c) for c in children],
        "source": "local",
        "leases_checked": False,
    }
    return progress, ready_items


def compute_local_epic_next(
    config: ProjectConfig,
    cwd: Path,
    epic_id: str,
) -> dict[str, Any]:
    """Return dependency-unblocked open child specs for an epic from local disk."""
    _, ready_items = compute_local_epic_progress(config, cwd, epic_id)
    return {
        "epic_id": epic_id,
        "ready": ready_items,
        "source": "local",
        "leases_checked": False,
    }
