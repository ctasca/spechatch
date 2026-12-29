"""Shared zero-LLM Board Reports Hub engine for Local and Incubator Spec Boards (E-0014 / 000152).

Generates deterministic, schema-identical reports (`roadmap_summary`, `retro`, `changelog`,
`estimate_calibrate`) from either local filesystem specs (`generate_local_board_report`)
or Incubator SQL ledger rows (`generate_incubator_board_report`), reusing the canonical
Markdown renderers in `roadmap_summary.py`, `retro.py`, and `changelog.py`.
"""

from __future__ import annotations

import json
from datetime import UTC, date, datetime, timedelta
from pathlib import Path
from typing import TYPE_CHECKING, Any, Literal

from pydantic import BaseModel, ConfigDict, Field, ValidationError, model_validator

from spechatch.changelog import (
    ChangelogEntry,
    ChangelogError,
    ChangelogRelease,
    ChangelogReport,
    _section_for_kind,
    build_changelog,
    parse_semver_key,
    render_changelog_markdown,
)
from spechatch.config import ProjectConfig
from spechatch.estimate import (
    FIBONACCI_DECK,
    CalibrationAnchor,
    CalibrationReport,
    build_calibration_anchors,
)
from spechatch.retro import (
    PointTierCalibration,
    RetroDeliveryMetrics,
    RetroFrictionItem,
    RetroMemorySummary,
    RetroReport,
    RetroSpecItem,
    VelocitySummary,
    build_retro_report,
    render_retro_markdown,
)
from spechatch.roadmap_summary import (
    RoadmapSummaryError,
    RoadmapSummaryReport,
    SummaryAudience,
    SummaryDecision,
    SummaryItem,
    SummaryMetrics,
    build_roadmap_summary,
    parse_iso_date,
    render_summary_markdown,
)
from spechatch.specs import ExternalLink
from spechatch.understand import (
    ChildSpecSummary,
    UnderstandError,
    UnderstandingReport,
    render_understanding_report,
    understand_spec,
)

if TYPE_CHECKING:
    from spechatch.incubator.models import (
        DecisionLedgerRow,
        LessonLedgerRow,
        Project,
        SpecLedgerRow,
        SpecLink,
    )

BoardReportType = Literal[
    "roadmap_summary",
    "retro",
    "changelog",
    "estimate_calibrate",
    "understand",
]
BoardReportWindow = Literal["7d", "14d", "30d", "90d", "all"]
BriefAudience = Literal["technical", "non-technical"]

_WINDOW_DAYS: dict[str, int] = {
    "7d": 7,
    "14d": 14,
    "30d": 30,
    "90d": 90,
}

_COMPLETE_STATUSES: frozenset[str] = frozenset({"done"})
_ACTIVE_STATUSES: frozenset[str] = frozenset({"in_progress", "in_review"})
_CLOSED_STATUSES: frozenset[str] = frozenset({"wont_fix", "deferred", "abandoned"})
_DEFECT_KINDS: frozenset[str] = frozenset({"bugfix", "hotfix"})


class BoardReportError(ValueError):
    """Raised when a board report request cannot be fulfilled (mapped to HTTP 422)."""


class BoardReportRequest(BaseModel):
    """Strict Pydantic request body for `POST /api/spechatch/v1/projects/{slug}/board/reports`."""

    model_config = ConfigDict(extra="forbid")

    report_type: BoardReportType
    audience: SummaryAudience = "stakeholders"
    window: BoardReportWindow | None = None
    date_from: str | None = None
    date_to: str | None = None
    epic_id: str | None = None
    version: str | None = None
    include_unreleased: bool = False
    limit_per_card: int = Field(default=3, ge=1, le=20)
    spec_id: str | None = None
    brief_audience: BriefAudience = "non-technical"

    @model_validator(mode="after")
    def _validate_dates(self) -> BoardReportRequest:
        if self.report_type == "understand" and not (self.spec_id and self.spec_id.strip()):
            raise ValueError("spec_id is required when report_type is 'understand'.")
        parsed_from: date | None = None
        parsed_to: date | None = None
        if self.date_from:
            try:
                parsed_from = parse_iso_date(self.date_from, "date_from")
            except RoadmapSummaryError as exc:
                raise ValueError(str(exc)) from exc
        if self.date_to:
            try:
                parsed_to = parse_iso_date(self.date_to, "date_to")
            except RoadmapSummaryError as exc:
                raise ValueError(str(exc)) from exc
        if parsed_from and parsed_to and parsed_from > parsed_to:
            raise ValueError(
                f"Invalid date range: date_from ({parsed_from.isoformat()}) "
                f"is after date_to ({parsed_to.isoformat()})."
            )
        return self


class BoardReportResponse(BaseModel):
    """Unified typed response returned by both Local and Incubator Board Reports APIs."""

    report_type: BoardReportType
    title: str
    generated_at: str
    source_mode: Literal["local", "incubator"]
    markdown: str
    payload: dict[str, Any]


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _resolve_date_bounds(
    req: BoardReportRequest,
    *,
    today: date | None = None,
) -> tuple[date | None, date | None]:
    """Resolve effective `(date_from, date_to)` bounds from explicit ISO dates or preset window."""
    if req.date_from or req.date_to:
        parsed_from = parse_iso_date(req.date_from, "date_from") if req.date_from else None
        parsed_to = parse_iso_date(req.date_to, "date_to") if req.date_to else None
        return parsed_from, parsed_to
    if req.window and req.window in _WINDOW_DAYS:
        ref = today or datetime.now(UTC).date()
        return ref - timedelta(days=_WINDOW_DAYS[req.window]), None
    return None, None


def _parse_json_str_list(raw: str | None) -> list[str]:
    if not raw:
        return []
    try:
        data = json.loads(raw)
        if isinstance(data, list):
            return [str(x) for x in data if x is not None]
    except (ValueError, TypeError):
        pass
    return []


def _status_category(status_val: str) -> str:
    if status_val in _COMPLETE_STATUSES:
        return "complete"
    if status_val in _ACTIVE_STATUSES:
        return "active"
    if status_val in _CLOSED_STATUSES:
        return "closed"
    return "open"


def _normalize_version(raw: str) -> str:
    cleaned = raw.strip()
    return cleaned[1:] if cleaned.startswith(("v", "V")) else cleaned


def _version_sort_key(ver: str) -> tuple[tuple[int, ...], str]:
    parts = [int(p) for p in _normalize_version(ver).split(".") if p.isdigit()]
    return (tuple(parts), ver)


def render_calibration_markdown(report: CalibrationReport, *, project: str) -> str:
    """Render a deterministic Markdown calibration table from a `CalibrationReport`."""
    lines: list[str] = [
        f"# Fibonacci Estimation Calibration — {project}",
        "",
        f"- **Estimated completed specs:** {report.total_estimated_done}",
        f"- **Fibonacci deck:** {', '.join(str(c) for c in report.deck)}",
        "",
    ]
    if not report.anchors_by_card:
        lines.append("_No completed specs with Fibonacci estimates recorded yet._")
        return "\n".join(lines) + "\n"

    lines.extend(
        [
            "| Card | Spec ID | Kind | Title | Version | Tasks |",
            "| --- | --- | --- | --- | --- | --- |",
        ]
    )
    for card, anchors in report.anchors_by_card.items():
        for anchor in anchors:
            ver = f"v{anchor.version}" if anchor.version else "—"
            safe_title = anchor.title.replace("|", "\\|")
            lines.append(
                f"| **{card} pts** | `{anchor.id}` | `{anchor.kind}` "
                f"| {safe_title} | {ver} | {anchor.tasks_total} |"
            )
    return "\n".join(lines) + "\n"


def _report_title(req: BoardReportRequest, project: str) -> str:
    if req.report_type == "roadmap_summary":
        return f"Roadmap Summary ({req.audience}) — {project}"
    if req.report_type == "retro":
        return f"Retrospective — {project}"
    if req.report_type == "changelog":
        suffix = f" ({req.version})" if req.version else ""
        return f"Changelog{suffix} — {project}"
    if req.report_type == "understand":
        sid = (req.spec_id or "").strip()
        return f"Spec Brief {sid} ({req.brief_audience}) — {project}"
    return f"Estimation Calibration — {project}"


# ---------------------------------------------------------------------------
# Local Mode Report Generation
# ---------------------------------------------------------------------------


def generate_local_board_report(
    config: ProjectConfig,
    cwd: Path,
    req: BoardReportRequest,
    *,
    today: date | None = None,
) -> BoardReportResponse:
    """Generate a typed board report directly from local workspace specs & decisions."""
    now_iso = datetime.now(UTC).isoformat()
    date_from, date_to = _resolve_date_bounds(req, today=today)
    epic_filter = req.epic_id.strip() if req.epic_id and req.epic_id.strip() else None

    try:
        if req.report_type == "roadmap_summary":
            summary = build_roadmap_summary(
                config,
                cwd,
                audience=req.audience,
                date_from=date_from.isoformat() if date_from else None,
                date_to=date_to.isoformat() if date_to else None,
                epic_id=epic_filter,
            )
            markdown = render_summary_markdown(summary)
            payload = summary.model_dump()

        elif req.report_type == "retro":
            retro = build_retro_report(
                config,
                cwd,
                date_from=date_from,
                date_to=date_to,
                epic_id=epic_filter,
            )
            markdown = render_retro_markdown(retro)
            payload = retro.model_dump()

        elif req.report_type == "changelog":
            version_filter = req.version.strip() if req.version and req.version.strip() else None
            cl = build_changelog(
                config,
                cwd,
                version=version_filter,
                include_unreleased=req.include_unreleased,
            )
            markdown = render_changelog_markdown(cl)
            payload = cl.to_dict()

        elif req.report_type == "understand":
            target_id = (req.spec_id or "").strip()
            understanding = understand_spec(config, cwd, target_id, include_git=True)
            markdown = render_understanding_report(
                understanding,
                audience=req.brief_audience,
                fmt="markdown",
            )
            payload = understanding.model_dump()

        else:  # estimate_calibrate
            cal = build_calibration_anchors(config, cwd, limit_per_card=req.limit_per_card)
            markdown = render_calibration_markdown(cal, project=config.project)
            payload = cal.model_dump()
    except (RoadmapSummaryError, ChangelogError, UnderstandError) as exc:
        raise BoardReportError(str(exc)) from exc

    return BoardReportResponse(
        report_type=req.report_type,
        title=_report_title(req, config.project),
        generated_at=now_iso,
        source_mode="local",
        markdown=markdown,
        payload=payload,
    )


# ---------------------------------------------------------------------------
# Incubator Mode Report Generation (SQL rows -> canonical report models)
# ---------------------------------------------------------------------------


def _build_incubator_roadmap_summary(
    project: Project,
    spec_rows: list[SpecLedgerRow],
    decision_rows: list[DecisionLedgerRow],
    links_by_spec: dict[str, list[SpecLink]],
    req: BoardReportRequest,
    *,
    date_from: date | None,
    date_to: date | None,
    epic_filter: str | None,
) -> RoadmapSummaryReport:
    shipped: list[SummaryItem] = []
    active: list[SummaryItem] = []
    other: list[SummaryItem] = []
    versions_seen: list[str] = []
    metrics = SummaryMetrics()

    epic_upper = epic_filter.upper() if epic_filter else None

    for row in sorted(spec_rows, key=lambda r: r.spec_id):
        if epic_upper is not None:
            if row.spec_id.upper() != epic_upper and (row.epic_id or "").upper() != epic_upper:
                continue

        eff_date = row.updated_at.date() if row.updated_at else None
        if date_from or date_to:
            if eff_date is None:
                continue
            if date_from and eff_date < date_from:
                continue
            if date_to and eff_date > date_to:
                continue

        cat = _status_category(row.status)
        metrics.total += 1
        metrics.tasks_done += row.tasks_done
        metrics.tasks_total += row.tasks_total

        ext_links: list[ExternalLink] = []
        for lk in links_by_spec.get(row.spec_id, []):
            try:
                ext_links.append(
                    ExternalLink.model_validate(
                        {
                            "provider": lk.provider,
                            "kind": lk.kind,
                            "ref": lk.ref,
                            "url": lk.url,
                            "title": lk.title,
                            "relation": lk.relation,
                        }
                    )
                )
            except ValidationError:
                ext_links.append(
                    ExternalLink(
                        provider="custom",
                        kind="custom",
                        ref=lk.ref,
                        url=lk.url,
                        title=lk.title,
                        relation="references",
                    )
                )

        item = SummaryItem(
            id=row.spec_id,
            kind=row.kind,
            title=row.title,
            status=row.status,
            category=cat,
            closed_reason=row.closed_reason,
            version=row.version,
            epic_id=row.epic_id,
            authors=[row.owner] if row.owner else [],
            updated=eff_date.isoformat() if eff_date else None,
            effective_date=eff_date.isoformat() if eff_date else None,
            tasks_done=row.tasks_done,
            tasks_total=row.tasks_total,
            links=ext_links,
        )

        if cat == "complete":
            metrics.shipped += 1
            if row.kind == "epic":
                metrics.epics_shipped += 1
            elif row.kind in _DEFECT_KINDS:
                metrics.fixes_shipped += 1
            else:
                metrics.features_shipped += 1
            if row.version and row.version not in versions_seen:
                versions_seen.append(row.version)
            shipped.append(item)
        elif cat == "active":
            metrics.in_progress += 1
            active.append(item)
        elif cat == "closed":
            metrics.closed += 1
            other.append(item)
        else:
            metrics.open += 1
            other.append(item)

    metrics.versions = sorted(versions_seen, key=_version_sort_key, reverse=True)
    shipped.sort(
        key=lambda i: (_version_sort_key(i.version or "0.0.0"), i.id),
        reverse=True,
    )

    decisions = [
        SummaryDecision(
            id=d.decision_id,
            status=d.status,
            choice=d.choice,
            rejected=_parse_json_str_list(d.rejected_json),
            reason=d.reason,
            specs=_parse_json_str_list(d.specs_json),
            version=d.version,
            superseded_by=d.superseded_by,
        )
        for d in decision_rows
        if d.status == "active"
    ]

    return RoadmapSummaryReport(
        project=project.slug,
        audience=req.audience,
        date_from=date_from.isoformat() if date_from else None,
        date_to=date_to.isoformat() if date_to else None,
        epic_filter=epic_filter,
        metrics=metrics,
        shipped=shipped,
        active=active,
        other=other,
        decisions=decisions,
    )


def _build_incubator_retro(
    project: Project,
    spec_rows: list[SpecLedgerRow],
    decision_rows: list[DecisionLedgerRow],
    lesson_rows: list[LessonLedgerRow],
    *,
    date_from: date | None,
    date_to: date | None,
    epic_filter: str | None,
) -> RetroReport:
    epic_upper = epic_filter.upper() if epic_filter else None
    window_rows: list[SpecLedgerRow] = []

    for row in spec_rows:
        if epic_upper is not None:
            if row.spec_id.upper() != epic_upper and (row.epic_id or "").upper() != epic_upper:
                continue
        eff_date = row.updated_at.date() if row.updated_at else None
        if date_from or date_to:
            if eff_date is None:
                continue
            if date_from and eff_date < date_from:
                continue
            if date_to and eff_date > date_to:
                continue
        window_rows.append(row)

    window_ids = {r.spec_id for r in window_rows}
    shipped_items: list[RetroSpecItem] = []
    friction: list[RetroFrictionItem] = []
    tier_counts: dict[int, int] = {}

    active_count = 0
    open_count = 0
    closed_count = 0
    specs_shipped = 0
    epics_shipped = 0
    bugfixes_shipped = 0
    hotfixes_shipped = 0
    shipped_defect_ids: list[str] = []
    total_points = 0
    estimated_shipped = 0
    unestimated_shipped = 0

    for row in sorted(window_rows, key=lambda r: (r.updated_at.isoformat(), r.spec_id)):
        cat = _status_category(row.status)
        if cat == "complete":
            shipped_items.append(
                RetroSpecItem(
                    id=row.spec_id,
                    kind=row.kind,
                    title=row.title,
                    status=row.status,
                    version=row.version,
                    epic_id=row.epic_id,
                    estimate=row.estimate,
                    updated=row.updated_at.date().isoformat() if row.updated_at else None,
                    tasks_done=row.tasks_done,
                    tasks_total=row.tasks_total,
                )
            )
            if row.kind == "epic":
                epics_shipped += 1
            elif row.kind == "bugfix":
                bugfixes_shipped += 1
                shipped_defect_ids.append(row.spec_id)
            elif row.kind == "hotfix":
                hotfixes_shipped += 1
                shipped_defect_ids.append(row.spec_id)
            else:
                specs_shipped += 1

            if row.estimate is not None:
                total_points += row.estimate
                estimated_shipped += 1
                tier_counts[row.estimate] = tier_counts.get(row.estimate, 0) + 1
            else:
                unestimated_shipped += 1
        elif cat == "active":
            active_count += 1
        elif cat == "closed":
            closed_count += 1
        else:
            open_count += 1

        if row.kind in _DEFECT_KINDS:
            friction.append(
                RetroFrictionItem(
                    spec_id=row.spec_id,
                    kind=row.kind,
                    title=row.title,
                    category="defect",
                    detail=f"Defect ({row.kind}) with status '{row.status}'.",
                )
            )
        if row.status == "blocked":
            friction.append(
                RetroFrictionItem(
                    spec_id=row.spec_id,
                    kind=row.kind,
                    title=row.title,
                    category="blocked",
                    detail="Spec is currently blocked.",
                )
            )

    shipped_count = len(shipped_items)
    defects_shipped = bugfixes_shipped + hotfixes_shipped
    defect_ratio = round((defects_shipped / shipped_count) * 100.0, 1) if shipped_count else 0.0

    tiers = [
        PointTierCalibration(points=pts, shipped_count=tier_counts[pts])
        for pts in sorted(tier_counts)
    ]

    decisions_recorded = [
        d.decision_id
        for d in decision_rows
        if not window_ids or any(sid in window_ids for sid in _parse_json_str_list(d.specs_json))
    ]
    lessons_recorded = [
        ls.lesson_id
        for ls in lesson_rows
        if not window_ids or (ls.source_spec in window_ids if ls.source_spec else False)
    ]
    lesson_sources = {ls.source_spec for ls in lesson_rows if ls.source_spec}
    defects_without_lessons = [sid for sid in shipped_defect_ids if sid not in lesson_sources]

    action_items: list[str] = []
    if defects_without_lessons:
        joined = ", ".join(defects_without_lessons[:5])
        action_items.append(f"Capture LL-* lessons for shipped defects lacking lessons: {joined}.")
    if unestimated_shipped > 0:
        action_items.append(
            f"Run Planning Poker on upcoming specs ({unestimated_shipped} shipped spec(s) lacked estimates)."
        )

    return RetroReport(
        project=project.slug,
        date_from=date_from.isoformat() if date_from else None,
        date_to=date_to.isoformat() if date_to else None,
        epic_filter=epic_filter,
        delivery=RetroDeliveryMetrics(
            total_in_window=len(window_rows),
            shipped_count=shipped_count,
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
            total_points_delivered=total_points,
            estimated_shipped_count=estimated_shipped,
            unestimated_shipped_count=unestimated_shipped,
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


def _build_incubator_changelog(
    project: Project,
    spec_rows: list[SpecLedgerRow],
    links_by_spec: dict[str, list[SpecLink]],
    *,
    version: str | None,
    include_unreleased: bool,
) -> ChangelogReport:
    by_version: dict[str, list[ChangelogEntry]] = {}
    unreleased: list[ChangelogEntry] = []

    for row in sorted(spec_rows, key=lambda r: r.spec_id):
        cat = _status_category(row.status)
        if cat == "closed":
            continue
        parent_epic = row.epic_id if row.epic_id and row.epic_id != row.spec_id else None
        ext_links = tuple((lk.ref, lk.url) for lk in links_by_spec.get(row.spec_id, []))
        entry = ChangelogEntry(
            spec_id=row.spec_id,
            kind=row.kind,
            title=row.title,
            status=row.status,
            section=_section_for_kind(row.kind),
            link=f"specs/{row.spec_id}",
            date=row.updated_at.date().isoformat() if row.updated_at else None,
            epic_id=parent_epic,
            epic_link=f"specs/epics/{parent_epic}" if parent_epic else None,
            links=ext_links,
        )
        if cat == "complete" and row.version and row.version.strip():
            ver = _normalize_version(row.version)
            by_version.setdefault(ver, []).append(entry)
        elif include_unreleased and cat != "complete":
            unreleased.append(entry)

    if version is not None:
        target = _normalize_version(version)
        if target not in by_version:
            raise BoardReportError(f"Version '{version}' not found in Incubator spec ledger.")
        selected = [target]
    else:
        selected = sorted(by_version.keys(), key=parse_semver_key, reverse=True)

    releases: list[ChangelogRelease] = []
    for ver in selected:
        entries = sorted(by_version[ver], key=lambda e: (e.section, e.spec_id))
        dates = [e.date for e in entries if e.date]
        releases.append(
            ChangelogRelease(
                version=ver,
                date=max(dates) if dates else None,
                entries=tuple(entries),
            )
        )

    return ChangelogReport(
        project=project.slug,
        versions=tuple(releases),
        unreleased=tuple(sorted(unreleased, key=lambda e: (e.section, e.spec_id))),
    )


def _build_incubator_calibration(
    spec_rows: list[SpecLedgerRow],
    *,
    limit_per_card: int,
) -> CalibrationReport:
    grouped: dict[str, list[CalibrationAnchor]] = {}
    total = 0
    for row in sorted(spec_rows, key=lambda r: r.spec_id, reverse=True):
        if _status_category(row.status) != "complete" or row.estimate is None:
            continue
        total += 1
        key = str(row.estimate)
        bucket = grouped.setdefault(key, [])
        if len(bucket) < limit_per_card:
            bucket.append(
                CalibrationAnchor(
                    id=row.spec_id,
                    kind=row.kind,
                    title=row.title,
                    estimate=row.estimate,
                    version=row.version,
                    tasks_total=row.tasks_total,
                )
            )
    ordered = {str(card): grouped[str(card)] for card in FIBONACCI_DECK if str(card) in grouped}
    return CalibrationReport(total_estimated_done=total, anchors_by_card=ordered)


def _build_incubator_understanding(
    spec_rows: list[SpecLedgerRow],
    decision_rows: list[DecisionLedgerRow],
    links_by_spec: dict[str, list[SpecLink]],
    *,
    spec_id: str,
) -> UnderstandingReport:
    target_upper = spec_id.strip().upper()
    row = next((r for r in spec_rows if r.spec_id.upper() == target_upper), None)
    if row is None:
        raise BoardReportError(f"Spec '{spec_id}' not found in Incubator spec ledger.")

    deps = _parse_json_str_list(row.depends_on_json)
    ext_links: list[ExternalLink] = []
    for lk in links_by_spec.get(row.spec_id, []):
        try:
            ext_links.append(
                ExternalLink.model_validate(
                    {
                        "provider": lk.provider,
                        "kind": lk.kind,
                        "ref": lk.ref,
                        "url": lk.url,
                        "title": lk.title,
                        "relation": lk.relation,
                    }
                )
            )
        except ValidationError:
            ext_links.append(
                ExternalLink(
                    provider="custom",
                    kind="custom",
                    ref=lk.ref,
                    url=lk.url,
                    title=lk.title,
                    relation="references",
                )
            )

    children: list[ChildSpecSummary] = []
    if row.kind == "epic":
        for child in sorted(spec_rows, key=lambda r: r.spec_id):
            if child.epic_id and child.epic_id.upper() == row.spec_id.upper():
                children.append(
                    ChildSpecSummary(
                        id=child.spec_id,
                        kind=child.kind,
                        title=child.title,
                        status=child.status,
                        closed_reason=child.closed_reason,
                        version=child.version,
                        ac_done=child.tasks_done,
                        ac_total=child.tasks_total,
                    )
                )

    related_decisions = [
        d.decision_id for d in decision_rows if row.spec_id in _parse_json_str_list(d.specs_json)
    ]

    status_phrase = f"{row.kind} `{row.spec_id}` is currently **{row.status}**"
    if row.version:
        status_phrase += f" (target/shipped version `v{row.version}`)"
    if row.tasks_total:
        status_phrase += f" with {row.tasks_done}/{row.tasks_total} tasks completed"
    status_phrase += "."
    plain_phrase = (
        f"{row.title} ({row.kind} {row.spec_id}) is currently {row.status}"
        + (f" in version v{row.version}" if row.version else "")
        + "."
    )

    return UnderstandingReport(
        id=row.spec_id,
        kind=row.kind,
        title=row.title,
        status=row.status,
        closed_reason=row.closed_reason,
        version=row.version,
        epic_id=row.epic_id,
        links=ext_links,
        depends_on=deps,
        authors=[row.owner] if row.owner else [],
        summary=status_phrase,
        plain_summary=plain_phrase,
        tasks_done=row.tasks_done,
        tasks_total=row.tasks_total,
        children=children,
        decisions=related_decisions,
    )


def _render_incubator_understanding_markdown(
    report: UnderstandingReport,
    row: SpecLedgerRow,
    *,
    audience: BriefAudience,
) -> str:
    """Render a clean ledger-backed brief for Incubator mode without empty local-only sections."""
    lines: list[str] = [f"# {report.id} — {report.title}", ""]
    meta_parts = [f"**Kind:** `{report.kind}`", f"**Status:** `{report.status}`"]
    if report.version:
        meta_parts.append(f"**Version:** `v{report.version}`")
    if report.epic_id:
        meta_parts.append(f"**Epic:** `{report.epic_id}`")
    if row.estimate is not None:
        meta_parts.append(f"**Estimate:** `{row.estimate} pts`")
    if report.authors:
        meta_parts.append(f"**Owner:** {', '.join(report.authors)}")
    lines.append(" · ".join(meta_parts))
    lines.append("")

    if audience == "non-technical":
        lines.extend(["## Overview", "", report.plain_summary, ""])
    else:
        lines.extend(["## Summary", "", report.summary, ""])

    lines.append("## Delivery & Test Health")
    lines.append("")
    tasks_str = f"{report.tasks_done}/{report.tasks_total}" if report.tasks_total else "n/a"
    lines.append(f"- **Tasks Completed:** {tasks_str}")
    lines.append(f"- **Spec Health:** `{row.health}` (tests: `{row.test_status}`)")
    if row.closed_reason:
        lines.append(f"- **Closed Reason:** {row.closed_reason}")
    if row.claimed_by:
        lines.append(f"- **Claimed By:** `{row.claimed_by}`")
    lines.append("")

    if report.children:
        lines.extend([f"## Child Specifications ({len(report.children)})", ""])
        for child in report.children:
            ver = f" (`v{child.version}`)" if child.version else ""
            tasks = f" — tasks {child.ac_done}/{child.ac_total}" if child.ac_total else ""
            lines.append(
                f"- **{child.id}** (`{child.kind}`, `{child.status}`){ver}: {child.title}{tasks}"
            )
        lines.append("")

    if report.depends_on:
        lines.extend(
            [
                "## Dependencies",
                "",
                ", ".join(f"`{dep}`" for dep in report.depends_on),
                "",
            ]
        )

    if report.decisions:
        lines.extend(
            [
                "## Architectural Decisions",
                "",
                ", ".join(f"`{dec}`" for dec in report.decisions),
                "",
            ]
        )

    if report.links:
        lines.extend(["## External Links", ""])
        for lk in report.links:
            lines.append(f"- [{lk.provider} {lk.ref}]({lk.url}) ({lk.relation})")
        lines.append("")

    if audience == "technical":
        lines.append(
            f"_Synthesized from Live Incubator ledger metadata. Run `spechatch understand {report.id}` "
            "or `spechatch board --local` for full local Markdown ACs, code footprint, and Git diffs._"
        )
        lines.append("")

    return "\n".join(lines)


def _render_incubator_understanding_markdown(
    report: UnderstandingReport,
    row: SpecLedgerRow,
    *,
    audience: BriefAudience,
) -> str:
    """Render a clean ledger-backed brief for Incubator mode without empty local-only sections."""
    lines: list[str] = [f"# {report.id} — {report.title}", ""]
    meta_parts = [f"**Kind:** `{report.kind}`", f"**Status:** `{report.status}`"]
    if report.version:
        meta_parts.append(f"**Version:** `v{report.version}`")
    if report.epic_id:
        meta_parts.append(f"**Epic:** `{report.epic_id}`")
    if row.estimate is not None:
        meta_parts.append(f"**Estimate:** `{row.estimate} pts`")
    if report.authors:
        meta_parts.append(f"**Owner:** {', '.join(report.authors)}")
    lines.append(" · ".join(meta_parts))
    lines.append("")

    if audience == "non-technical":
        lines.extend(["## Overview", "", report.plain_summary, ""])
    else:
        lines.extend(["## Summary", "", report.summary, ""])

    lines.append("## Delivery & Test Health")
    lines.append("")
    tasks_str = f"{report.tasks_done}/{report.tasks_total}" if report.tasks_total else "n/a"
    lines.append(f"- **Tasks Completed:** {tasks_str}")
    lines.append(f"- **Spec Health:** `{row.health}` (tests: `{row.test_status}`)")
    if row.closed_reason:
        lines.append(f"- **Closed Reason:** {row.closed_reason}")
    if row.claimed_by:
        lines.append(f"- **Claimed By:** `{row.claimed_by}`")
    lines.append("")

    if report.children:
        lines.extend([f"## Child Specifications ({len(report.children)})", ""])
        for child in report.children:
            ver = f" (`v{child.version}`)" if child.version else ""
            tasks = f" — tasks {child.ac_done}/{child.ac_total}" if child.ac_total else ""
            lines.append(f"- **{child.id}** (`{child.kind}`, `{child.status}`){ver}: {child.title}{tasks}")
        lines.append("")

    if report.depends_on:
        lines.extend(
            [
                "## Dependencies",
                "",
                ", ".join(f"`{dep}`" for dep in report.depends_on),
                "",
            ]
        )

    if report.decisions:
        lines.extend(
            [
                "## Architectural Decisions",
                "",
                ", ".join(f"`{dec}`" for dec in report.decisions),
                "",
            ]
        )

    if report.links:
        lines.extend(["## External Links", ""])
        for lk in report.links:
            lines.append(f"- [{lk.provider} {lk.ref}]({lk.url}) ({lk.relation})")
        lines.append("")

    if audience == "technical":
        lines.append(
            f"_Synthesized from Live Incubator ledger metadata. Run `spechatch understand {report.id}` "
            "or `spechatch board --local` for full local Markdown ACs, code footprint, and Git diffs._"
        )
        lines.append("")

    return "\n".join(lines)


def generate_incubator_board_report(
    project: Project,
    spec_rows: list[SpecLedgerRow],
    decision_rows: list[DecisionLedgerRow],
    lesson_rows: list[LessonLedgerRow],
    link_rows: list[SpecLink],
    req: BoardReportRequest,
    *,
    today: date | None = None,
) -> BoardReportResponse:
    """Generate a typed board report directly from Incubator SQL ledger rows."""
    now_iso = datetime.now(UTC).isoformat()
    date_from, date_to = _resolve_date_bounds(req, today=today)
    epic_filter = req.epic_id.strip() if req.epic_id and req.epic_id.strip() else None

    links_by_spec: dict[str, list[SpecLink]] = {}
    for lk in link_rows:
        links_by_spec.setdefault(lk.spec_id, []).append(lk)

    if req.report_type == "roadmap_summary":
        summary = _build_incubator_roadmap_summary(
            project,
            spec_rows,
            decision_rows,
            links_by_spec,
            req,
            date_from=date_from,
            date_to=date_to,
            epic_filter=epic_filter,
        )
        markdown = render_summary_markdown(summary)
        payload = summary.model_dump()

    elif req.report_type == "retro":
        retro = _build_incubator_retro(
            project,
            spec_rows,
            decision_rows,
            lesson_rows,
            date_from=date_from,
            date_to=date_to,
            epic_filter=epic_filter,
        )
        markdown = render_retro_markdown(retro)
        payload = retro.model_dump()

    elif req.report_type == "changelog":
        version_filter = req.version.strip() if req.version and req.version.strip() else None
        cl = _build_incubator_changelog(
            project,
            spec_rows,
            links_by_spec,
            version=version_filter,
            include_unreleased=req.include_unreleased,
        )
        markdown = render_changelog_markdown(cl)
        payload = cl.to_dict()

    elif req.report_type == "understand":
        target_id = (req.spec_id or "").strip()
        understanding = _build_incubator_understanding(
            spec_rows,
            decision_rows,
            links_by_spec,
            spec_id=target_id,
        )
        target_upper = target_id.upper()
        matched_row = next(r for r in spec_rows if r.spec_id.upper() == target_upper)
        markdown = _render_incubator_understanding_markdown(
            understanding,
            matched_row,
            audience=req.brief_audience,
        )
        payload = understanding.model_dump()

    else:  # estimate_calibrate
        cal = _build_incubator_calibration(spec_rows, limit_per_card=req.limit_per_card)
        markdown = render_calibration_markdown(cal, project=project.slug)
        payload = cal.model_dump()

    return BoardReportResponse(
        report_type=req.report_type,
        title=_report_title(req, project.slug),
        generated_at=now_iso,
        source_mode="incubator",
        markdown=markdown,
        payload=payload,
    )
