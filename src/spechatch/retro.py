"""Offline-first evidence-based sprint, release, and epic retrospectives (`spechatch retro`)."""

from __future__ import annotations

import re
from datetime import date
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, Field

from spechatch.config import ProjectConfig
from spechatch.decisions import collect_decisions
from spechatch.lessons import collect_lessons
from spechatch.repair_loop import load_run_ledger
from spechatch.specs import SpecRecord, compute_upstream_invalidation, discover_specs

_DATE_PREFIX_RE = re.compile(r"^(\d{4}-\d{2}-\d{2})")
_CHANGE_DELTA_RE = re.compile(r"^#{1,3}\s+Change\s+Delta\b", re.IGNORECASE | re.MULTILINE)


class RetroSpecItem(BaseModel):
    """Compact summary of a spec included in a retrospective window."""

    id: str
    kind: str
    title: str
    status: str
    version: str | None = None
    epic_id: str | None = None
    estimate: int | None = None
    updated: str | None = None
    tasks_done: int = 0
    tasks_total: int = 0


class PointTierCalibration(BaseModel):
    """Friction calibration metrics aggregated for a single Fibonacci point tier."""

    points: int
    shipped_count: int = 0
    avg_repair_attempts: float = 0.0
    stall_rate_pct: float = 0.0
    revision_rate_pct: float = 0.0


class VelocitySummary(BaseModel):
    """Fibonacci velocity and calibration summary for a retrospective window."""

    total_points_delivered: int = 0
    estimated_shipped_count: int = 0
    unestimated_shipped_count: int = 0
    tiers: list[PointTierCalibration] = Field(default_factory=list)


class RetroFrictionItem(BaseModel):
    """Evidence-backed friction hotspot detected during a retrospective window."""

    spec_id: str
    kind: str
    title: str
    category: Literal[
        "defect",
        "repair_loop",
        "post_merge_revision",
        "blocked",
        "stale_dependency",
    ]
    detail: str


class RetroMemorySummary(BaseModel):
    """Architectural decisions and retrospective lessons captured in the window."""

    decisions_recorded: list[str] = Field(default_factory=list)
    lessons_recorded: list[str] = Field(default_factory=list)
    defects_without_lessons: list[str] = Field(default_factory=list)


class RetroDeliveryMetrics(BaseModel):
    """Aggregated delivery and defect-ratio metrics for the retrospective window."""

    total_in_window: int = 0
    shipped_count: int = 0
    active_count: int = 0
    open_count: int = 0
    closed_count: int = 0
    specs_shipped: int = 0
    epics_shipped: int = 0
    bugfixes_shipped: int = 0
    hotfixes_shipped: int = 0
    defect_ratio_pct: float = 0.0
    shipped_items: list[RetroSpecItem] = Field(default_factory=list)


class RetroReport(BaseModel):
    """Complete deterministic retrospective report emitted by `spechatch retro`."""

    project: str
    date_from: str | None = None
    date_to: str | None = None
    epic_filter: str | None = None
    delivery: RetroDeliveryMetrics = Field(default_factory=RetroDeliveryMetrics)
    velocity: VelocitySummary = Field(default_factory=VelocitySummary)
    friction_hotspots: list[RetroFrictionItem] = Field(default_factory=list)
    memory: RetroMemorySummary = Field(default_factory=RetroMemorySummary)
    action_items: list[str] = Field(default_factory=list)


def _extract_iso_date(raw: str | None) -> date | None:
    if not raw:
        return None
    match = _DATE_PREFIX_RE.match(raw.strip())
    if not match:
        return None
    try:
        return date.fromisoformat(match.group(1))
    except ValueError:
        return None


def _in_date_window(
    candidate: date | None,
    *,
    date_from: date | None,
    date_to: date | None,
) -> bool:
    if date_from is None and date_to is None:
        return True
    if candidate is None:
        return False
    if date_from is not None and candidate < date_from:
        return False
    return not (date_to is not None and candidate > date_to)


def _spec_date(spec: SpecRecord) -> date | None:
    return _extract_iso_date(spec.updated) or _extract_iso_date(spec.created)


def _has_change_delta(spec: SpecRecord) -> bool:
    try:
        text = spec.primary_file.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return False
    return bool(_CHANGE_DELTA_RE.search(text))


def build_retro_report(
    config: ProjectConfig,
    cwd: Path,
    *,
    date_from: date | None = None,
    date_to: date | None = None,
    epic_id: str | None = None,
) -> RetroReport:
    """Build an offline-first, evidence-backed retrospective report from local SDD artifacts."""
    all_specs, _parse_errors = discover_specs(config, cwd)
    stale_map = compute_upstream_invalidation(all_specs, depth=config.verify.invalidation_depth)

    epic_upper = epic_id.strip().upper() if epic_id else None
    window_specs: list[SpecRecord] = []
    for spec in all_specs:
        if epic_upper is not None:
            if spec.id.upper() != epic_upper and (spec.epic_id or "").upper() != epic_upper:
                continue
        if not _in_date_window(_spec_date(spec), date_from=date_from, date_to=date_to):
            continue
        window_specs.append(spec)

    window_ids = {s.id for s in window_specs}

    shipped_items: list[RetroSpecItem] = []
    active_count = 0
    open_count = 0
    closed_count = 0
    specs_shipped = 0
    epics_shipped = 0
    bugfixes_shipped = 0
    hotfixes_shipped = 0
    shipped_defect_ids: list[str] = []

    friction: list[RetroFrictionItem] = []
    # Per-tier calibration accumulators: points -> [shipped, attempts_sum, stalled_count, revised_count]
    tier_stats: dict[int, list[int]] = {}
    total_points_delivered = 0
    estimated_shipped_count = 0
    unestimated_shipped_count = 0

    for spec in sorted(window_specs, key=lambda s: (s.updated or s.created or "", s.id)):
        defn = config.statuses.definitions.get(spec.status)
        cat = defn.category if defn is not None else "open"

        has_delta = _has_change_delta(spec)
        ledger = load_run_ledger(cwd, spec.id)
        attempts = 0
        stalled = False
        if ledger is not None:
            summary = ledger.compact_summary()
            raw_attempt = summary.get("attempt")
            attempts = raw_attempt if isinstance(raw_attempt, int) else 0
            verdict = str(summary.get("verdict") or "")
            needs_human = bool(summary.get("needs_human"))
            stalled = needs_human or verdict in ("blocked", "exhausted")

        if cat == "complete":
            shipped_items.append(
                RetroSpecItem(
                    id=spec.id,
                    kind=spec.kind,
                    title=spec.title,
                    status=spec.status,
                    version=spec.version,
                    epic_id=spec.epic_id,
                    estimate=spec.estimate,
                    updated=spec.updated or spec.created,
                    tasks_done=spec.tasks_done,
                    tasks_total=spec.tasks_total,
                )
            )
            if spec.estimate is not None:
                total_points_delivered += spec.estimate
                estimated_shipped_count += 1
                bucket = tier_stats.setdefault(spec.estimate, [0, 0, 0, 0])
                bucket[0] += 1
                bucket[1] += max(attempts, 1) if attempts > 0 else 0
                if stalled:
                    bucket[2] += 1
                if has_delta:
                    bucket[3] += 1
            else:
                unestimated_shipped_count += 1
            if spec.kind == "spec":
                specs_shipped += 1
            elif spec.kind == "epic":
                epics_shipped += 1
            elif spec.kind == "bugfix":
                bugfixes_shipped += 1
                shipped_defect_ids.append(spec.id)
                friction.append(
                    RetroFrictionItem(
                        spec_id=spec.id,
                        kind=spec.kind,
                        title=spec.title,
                        category="defect",
                        detail="Shipped bugfix in window",
                    )
                )
            elif spec.kind == "hotfix":
                hotfixes_shipped += 1
                shipped_defect_ids.append(spec.id)
                friction.append(
                    RetroFrictionItem(
                        spec_id=spec.id,
                        kind=spec.kind,
                        title=spec.title,
                        category="defect",
                        detail="Shipped hotfix in window",
                    )
                )
        elif cat == "active":
            active_count += 1
        elif cat == "closed":
            closed_count += 1
        else:
            open_count += 1

        if spec.status == "blocked":
            friction.append(
                RetroFrictionItem(
                    spec_id=spec.id,
                    kind=spec.kind,
                    title=spec.title,
                    category="blocked",
                    detail="Spec is currently blocked",
                )
            )

        if spec.id in stale_map:
            friction.append(
                RetroFrictionItem(
                    spec_id=spec.id,
                    kind=spec.kind,
                    title=spec.title,
                    category="stale_dependency",
                    detail=f"Stale upstream dependency: {', '.join(stale_map[spec.id])}",
                )
            )

        if has_delta:
            friction.append(
                RetroFrictionItem(
                    spec_id=spec.id,
                    kind=spec.kind,
                    title=spec.title,
                    category="post_merge_revision",
                    detail="Spec required post-merge Change Delta revision",
                )
            )

        if ledger is not None:
            summary = ledger.compact_summary()
            verdict = str(summary.get("verdict") or "")
            needs_human = bool(summary.get("needs_human"))
            if needs_human or verdict in ("blocked", "exhausted") or attempts > 1:
                friction.append(
                    RetroFrictionItem(
                        spec_id=spec.id,
                        kind=spec.kind,
                        title=spec.title,
                        category="repair_loop",
                        detail=f"Repair loop: attempt={attempts}, verdict={verdict}, needs_human={needs_human}",
                    )
                )

    delivery_denom = specs_shipped + bugfixes_shipped + hotfixes_shipped
    defect_ratio = (
        round(((bugfixes_shipped + hotfixes_shipped) / delivery_denom) * 100.0, 1)
        if delivery_denom > 0
        else 0.0
    )

    # Architectural decisions & lessons learned in window
    all_decisions = collect_decisions(all_specs, status="all", config=config, cwd=cwd)
    decisions_recorded: list[str] = []
    for dec in all_decisions:
        linked_in_window = bool(set(dec.specs) & window_ids) or (
            dec.spec_id in window_ids if dec.spec_id else False
        )
        if linked_in_window or (date_from is None and date_to is None and epic_upper is None):
            decisions_recorded.append(f"{dec.id}: {dec.choice}")

    all_lessons, _les_errors = collect_lessons(config, cwd, status="all")
    lessons_recorded: list[str] = []
    lesson_source_specs: set[str] = set()
    for les in all_lessons:
        if les.source_spec:
            lesson_source_specs.add(les.source_spec.strip().upper())
        les_date = _extract_iso_date(les.updated) or _extract_iso_date(les.created)
        linked_in_window = bool(les.source_spec and les.source_spec in window_ids)
        if linked_in_window or _in_date_window(les_date, date_from=date_from, date_to=date_to):
            lessons_recorded.append(f"{les.id} [{les.severity}]: {les.title}")

    defects_without_lessons = [
        did for did in shipped_defect_ids if did.strip().upper() not in lesson_source_specs
    ]

    # Deterministic action items
    action_items: list[str] = []
    for did in defects_without_lessons:
        action_items.append(
            f"Capture a retrospective lesson for {did}: "
            f'`spechatch lessons add --source-spec {did} --title "..." --severity high`'
        )
    repair_ids = [f.spec_id for f in friction if f.category == "repair_loop"]
    if repair_ids:
        action_items.append(
            f"Review acceptance criteria & test clarity for repair-loop hotspot(s): "
            f"{', '.join(dict.fromkeys(repair_ids))}."
        )
    revised_ids = [f.spec_id for f in friction if f.category == "post_merge_revision"]
    if revised_ids:
        action_items.append(
            f"Tighten Phase 2 clarification (`spechatch clarify`) to reduce post-merge revisions "
            f"(observed on: {', '.join(dict.fromkeys(revised_ids))})."
        )
    blocked_ids = [f.spec_id for f in friction if f.category == "blocked"]
    if blocked_ids:
        action_items.append(
            f"Unblock or re-scope blocked spec(s): {', '.join(dict.fromkeys(blocked_ids))}."
        )
    if not action_items and shipped_items:
        action_items.append(
            "Smooth delivery window with zero unaddressed defects or friction hotspots."
        )

    tiers: list[PointTierCalibration] = []
    for pts in sorted(tier_stats.keys()):
        count, att_sum, stall_cnt, rev_cnt = tier_stats[pts]
        tiers.append(
            PointTierCalibration(
                points=pts,
                shipped_count=count,
                avg_repair_attempts=round(att_sum / count, 2) if count else 0.0,
                stall_rate_pct=round((stall_cnt / count) * 100.0, 1) if count else 0.0,
                revision_rate_pct=round((rev_cnt / count) * 100.0, 1) if count else 0.0,
            )
        )

    return RetroReport(
        project=config.project,
        date_from=date_from.isoformat() if date_from else None,
        date_to=date_to.isoformat() if date_to else None,
        epic_filter=epic_upper,
        delivery=RetroDeliveryMetrics(
            total_in_window=len(window_specs),
            shipped_count=len(shipped_items),
            active_count=active_count,
            open_count=open_count,
            closed_count=closed_count,
            specs_shipped=specs_shipped,
            epics_shipped=epics_shipped,
            bugfixes_shipped=bugfixes_shipped,
            hotfixes_shipped=hotfixes_shipped,
            defect_ratio_pct=defect_ratio,
            shipped_items=shipped_items,
        ),
        velocity=VelocitySummary(
            total_points_delivered=total_points_delivered,
            estimated_shipped_count=estimated_shipped_count,
            unestimated_shipped_count=unestimated_shipped_count,
            tiers=tiers,
        ),
        friction_hotspots=friction,
        memory=RetroMemorySummary(
            decisions_recorded=decisions_recorded,
            lessons_recorded=lessons_recorded,
            defects_without_lessons=defects_without_lessons,
        ),
        action_items=action_items,
    )


def render_retro_markdown(report: RetroReport) -> str:
    """Render a `RetroReport` as structured GitHub-Flavored Markdown."""
    window_parts: list[str] = []
    if report.date_from or report.date_to:
        window_parts.append(f"{report.date_from or 'start'} .. {report.date_to or 'now'}")
    else:
        window_parts.append("all time")
    if report.epic_filter:
        window_parts.append(f"epic {report.epic_filter}")
    window_label = " · ".join(window_parts)

    d = report.delivery
    lines: list[str] = [
        f"# Retrospective — `{report.project}` ({window_label})",
        "",
        "## 1. Delivery & Defect Mix",
        "",
        f"- **Total in window:** {d.total_in_window} ({d.shipped_count} shipped, {d.active_count} active, {d.open_count} open, {d.closed_count} closed)",
        f"- **Shipped breakdown:** {d.specs_shipped} spec(s), {d.epics_shipped} epic(s), {d.bugfixes_shipped} bugfix(es), {d.hotfixes_shipped} hotfix(es)",
        f"- **Defect ratio:** {d.defect_ratio_pct:.1f}%",
        "",
    ]

    if not d.shipped_items:
        lines.append("*No specs shipped in this window.*")
    else:
        lines.append("### Shipped")
        for item in d.shipped_items:
            ver = f" (`v{item.version}`)" if item.version else ""
            pts = f" [{item.estimate} pts]" if item.estimate is not None else ""
            lines.append(f"- **{item.id}** ({item.kind}){ver}{pts}: {item.title}")
    lines.append("")

    v = report.velocity
    if v.estimated_shipped_count > 0:
        lines.extend(
            [
                "### Velocity & Fibonacci Calibration",
                "",
                f"- **Points delivered:** {v.total_points_delivered} pts across {v.estimated_shipped_count} estimated spec(s) ({v.unestimated_shipped_count} unestimated)",
                "",
                "| Points | Shipped | Avg Repair Attempts | Stall Rate | Revision Rate |",
                "| :--- | :--- | :--- | :--- | :--- |",
            ]
        )
        for tier in v.tiers:
            lines.append(
                f"| `{tier.points}` | {tier.shipped_count} | {tier.avg_repair_attempts:.2f} "
                f"| {tier.stall_rate_pct:.1f}% | {tier.revision_rate_pct:.1f}% |"
            )
        lines.append("")

    lines.append(f"## 2. Friction Hotspots ({len(report.friction_hotspots)})")
    lines.append("")
    if not report.friction_hotspots:
        lines.append("- None detected in this window.")
    else:
        for fitem in report.friction_hotspots:
            lines.append(
                f"- **[{fitem.category}] {fitem.spec_id}** ({fitem.title}): {fitem.detail}"
            )
    lines.append("")

    lines.append("## 3. Captured Memory (`DEC-*` & `LL-*`)")
    lines.append("")
    lines.append(f"- **Decisions (`DEC-*`):** {len(report.memory.decisions_recorded)}")
    for dec in report.memory.decisions_recorded[:10]:
        lines.append(f"  - {dec}")
    lines.append(f"- **Lessons Learned (`LL-*`):** {len(report.memory.lessons_recorded)}")
    for les in report.memory.lessons_recorded[:10]:
        lines.append(f"  - {les}")
    if report.memory.defects_without_lessons:
        lines.append(
            f"- **Defects missing `LL-*` lessons:** {', '.join(report.memory.defects_without_lessons)}"
        )
    lines.append("")

    lines.append("## 4. Suggested Action Items")
    lines.append("")
    if not report.action_items:
        lines.append("- No action items.")
    else:
        for act in report.action_items:
            lines.append(f"- [ ] {act}")

    return "\n".join(lines) + "\n"


def render_retro_text(report: RetroReport) -> str:
    """Render a concise plain-text retrospective report."""
    d = report.delivery
    lines: list[str] = [
        f"Retrospective: {report.project}",
        f"Window: {report.date_from or 'start'} .. {report.date_to or 'now'}"
        + (f" (epic {report.epic_filter})" if report.epic_filter else ""),
        (
            f"Delivery: {d.shipped_count} shipped "
            f"({d.specs_shipped} specs, {d.bugfixes_shipped} bugfixes, {d.hotfixes_shipped} hotfixes) "
            f"| defect ratio {d.defect_ratio_pct:.1f}%"
        ),
        *(
            [
                f"Velocity: {report.velocity.total_points_delivered} pts "
                f"({report.velocity.estimated_shipped_count} estimated, "
                f"{report.velocity.unestimated_shipped_count} unestimated)"
            ]
            if report.velocity.estimated_shipped_count > 0
            else []
        ),
        f"Friction hotspots: {len(report.friction_hotspots)}",
    ]
    for item in report.friction_hotspots:
        lines.append(f"  - [{item.category}] {item.spec_id}: {item.detail}")
    lines.append(
        f"Memory: {len(report.memory.decisions_recorded)} decision(s), "
        f"{len(report.memory.lessons_recorded)} lesson(s), "
        f"{len(report.memory.defects_without_lessons)} defect(s) missing lessons"
    )
    if report.action_items:
        lines.append("Action items:")
        for act in report.action_items:
            lines.append(f"  * {act}")
    return "\n".join(lines) + "\n"
