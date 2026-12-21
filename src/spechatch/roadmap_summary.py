"""Audience-aware roadmap summary reports (markdown, html, json, text, csv)."""

from __future__ import annotations

import csv
import html
import io
import json
import re
from datetime import date, timedelta
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, Field

from spechatch.config import ProjectConfig
from spechatch.decisions import collect_decisions
from spechatch.links import ExternalLink
from spechatch.specs import SpecRecord, discover_specs

SummaryAudience = Literal["engineering", "stakeholders"]
SummaryFormat = Literal["markdown", "html", "json", "text", "csv"]
SummarySortOrder = Literal["newest", "oldest"]

SUPPORTED_AUDIENCES: tuple[SummaryAudience, ...] = ("engineering", "stakeholders")
SUPPORTED_FORMATS: tuple[SummaryFormat, ...] = ("markdown", "html", "json", "text", "csv")

_ISO_DATE_RE = re.compile(r"^(\d{4}-\d{2}-\d{2})")
_SINCE_WINDOW_RE = re.compile(r"^(\d+)([dwm])$", re.IGNORECASE)
_PREFERRED_SUMMARY_HEADINGS = (
    "problem statement",
    "summary",
    "overview",
    "incident summary",
    "incident & root cause",
    "context",
)


class RoadmapSummaryError(Exception):
    """Raised on invalid summarize arguments (dates, audience, format, output)."""


class SummaryItem(BaseModel):
    """Normalized summary entry for a single spec."""

    id: str
    kind: str
    title: str
    status: str
    category: str
    closed_reason: str | None = None
    version: str | None = None
    epic_id: str | None = None
    authors: list[str] = Field(default_factory=list)
    created: str | None = None
    updated: str | None = None
    effective_date: str | None = None
    tasks_done: int = 0
    tasks_total: int = 0
    files_count: int = 0
    tests_count: int = 0
    files: list[str] = Field(default_factory=list)
    links: list[ExternalLink] = Field(default_factory=list)
    excerpt: str = ""


class SummaryMetrics(BaseModel):
    """Aggregate KPI counts for a roadmap summary report."""

    total: int = 0
    shipped: int = 0
    in_progress: int = 0
    open: int = 0
    closed: int = 0
    epics_shipped: int = 0
    features_shipped: int = 0
    fixes_shipped: int = 0
    tasks_done: int = 0
    tasks_total: int = 0
    versions: list[str] = Field(default_factory=list)


class SummaryDecision(BaseModel):
    """Normalized architectural decision entry included in a roadmap summary report."""

    id: str
    status: str = "active"
    choice: str
    rejected: list[str] = Field(default_factory=list)
    reason: str = ""
    specs: list[str] = Field(default_factory=list)
    version: str | None = None
    date: str | None = None
    superseded_by: str | None = None


class RoadmapSummaryReport(BaseModel):
    """Structured report payload rendered into markdown, html, json, text, or csv."""

    project: str
    audience: SummaryAudience
    date_from: str | None = None
    date_to: str | None = None
    status_filter: list[str] = Field(default_factory=list)
    epic_filter: str | None = None
    metrics: SummaryMetrics
    shipped: list[SummaryItem] = Field(default_factory=list)
    active: list[SummaryItem] = Field(default_factory=list)
    other: list[SummaryItem] = Field(default_factory=list)
    decisions: list[SummaryDecision] = Field(default_factory=list)


def parse_iso_date(value: str, flag_name: str) -> date:
    """Parse a strict YYYY-MM-DD CLI date argument."""
    cleaned = value.strip()
    if not re.match(r"^\d{4}-\d{2}-\d{2}$", cleaned):
        raise RoadmapSummaryError(
            f"Invalid {flag_name} date '{value}'. Expected YYYY-MM-DD (e.g. 2026-12-01)."
        )
    try:
        return date.fromisoformat(cleaned)
    except ValueError as exc:
        raise RoadmapSummaryError(f"Invalid {flag_name} date '{value}': {exc}") from exc


def parse_since_window(value: str, *, today: date | None = None) -> date:
    """Parse a relative `--since` duration (`7d`, `2w`, `1m`) into an ISO start date."""
    cleaned = value.strip()
    match = _SINCE_WINDOW_RE.match(cleaned)
    if not match:
        raise RoadmapSummaryError(
            f"Invalid --since duration '{value}'. Expected <N>d, <N>w, or <N>m (e.g. 7d, 2w, 1m)."
        )
    amount = int(match.group(1))
    unit = match.group(2).lower()
    if amount <= 0:
        raise RoadmapSummaryError(
            f"Invalid --since duration '{value}'. Duration must be a positive integer."
        )
    days = amount if unit == "d" else (amount * 7 if unit == "w" else amount * 30)
    ref_day = today if today is not None else date.today()
    return ref_day - timedelta(days=days)


def _extract_effective_date(spec: SpecRecord) -> date | None:
    for raw in (spec.updated, spec.created):
        if not raw:
            continue
        match = _ISO_DATE_RE.match(raw.strip())
        if match:
            try:
                return date.fromisoformat(match.group(1))
            except ValueError:
                continue
    return None


def _strip_inline_markdown(text: str) -> str:
    cleaned = re.sub(r"!\[[^\]]*\]\([^)]+\)", "", text)
    cleaned = re.sub(r"\[([^\]]+)\]\([^)]+\)", r"\1", cleaned)
    cleaned = re.sub(r"`([^`]+)`", r"\1", cleaned)
    cleaned = re.sub(r"\*\*([^*]+)\*\*", r"\1", cleaned)
    cleaned = re.sub(r"\*([^*]+)\*", r"\1", cleaned)
    cleaned = re.sub(r"__([^_]+)__", r"\1", cleaned)
    return " ".join(cleaned.split()).strip()


def extract_spec_excerpt(primary_file: Path, *, max_chars: int | None = None) -> str:
    """Extract the opening narrative paragraph from a spec's primary Markdown file."""
    try:
        raw = primary_file.read_text(encoding="utf-8")
    except OSError:
        return ""

    # Strip YAML frontmatter if present
    body = raw
    if body.startswith("---"):
        parts = body.split("---", 2)
        if len(parts) == 3:
            body = parts[2]

    sections: list[tuple[str, list[str]]] = []
    current_heading = ""
    current_lines: list[str] = []
    in_code_fence = False

    for line in body.splitlines():
        stripped = line.strip()
        if stripped.startswith("```"):
            in_code_fence = not in_code_fence
            continue
        if in_code_fence:
            continue
        if stripped.startswith("#"):
            if current_lines:
                sections.append((current_heading, current_lines))
                current_lines = []
            heading_text = re.sub(r"^#+\s*", "", stripped)
            heading_text = re.sub(r"^\d+\.\s*", "", heading_text).strip().lower()
            current_heading = heading_text
            continue
        current_lines.append(line)
    if current_lines:
        sections.append((current_heading, current_lines))

    def _first_paragraph(lines: list[str]) -> str:
        buf: list[str] = []
        for ln in lines:
            s = ln.strip()
            if not s:
                if buf:
                    break
                continue
            if s.startswith(("-", "*", "|", ">", "<!--")):
                if buf:
                    break
                continue
            buf.append(s)
        return _strip_inline_markdown(" ".join(buf))

    chosen = ""
    for heading, lines in sections:
        if any(pref in heading for pref in _PREFERRED_SUMMARY_HEADINGS):
            para = _first_paragraph(lines)
            if para:
                chosen = para
                break

    if not chosen:
        for _, lines in sections:
            para = _first_paragraph(lines)
            if para:
                chosen = para
                break

    if max_chars is None or len(chosen) <= max_chars:
        return chosen
    truncated = chosen[: max_chars - 1].rsplit(" ", 1)[0].rstrip(".,;:")
    return f"{truncated}…"


def _status_category(config: ProjectConfig, status: str) -> str:
    defn = config.statuses.definitions.get(status)
    return defn.category if defn is not None else "open"


def _count_linked_tests(spec: SpecRecord) -> int:
    return sum(len(items) for items in spec.linked_tests.values())


def _version_sort_key(ver: str) -> tuple[tuple[int, ...], str]:
    nums = [int(p) for p in re.findall(r"\d+", ver)]
    return (tuple(nums), ver)


def _normalize_statuses(raw_statuses: list[str] | None) -> list[str]:
    if not raw_statuses:
        return []
    out: list[str] = []
    for item in raw_statuses:
        for part in item.split(","):
            s = part.strip()
            if s and s not in out:
                out.append(s)
    return out


def build_roadmap_summary(
    config: ProjectConfig,
    cwd: Path,
    *,
    audience: SummaryAudience = "engineering",
    date_from: str | None = None,
    date_to: str | None = None,
    statuses: list[str] | None = None,
    epic_id: str | None = None,
    sort_order: SummarySortOrder | None = None,
) -> RoadmapSummaryReport:
    """Discover specs, apply filters, and build a structured RoadmapSummaryReport."""
    parsed_from = parse_iso_date(date_from, "--from") if date_from else None
    parsed_to = parse_iso_date(date_to, "--to") if date_to else None
    if parsed_from and parsed_to and parsed_from > parsed_to:
        raise RoadmapSummaryError(
            f"Invalid date range: --from ({parsed_from.isoformat()}) is after --to ({parsed_to.isoformat()})."
        )

    status_filter = _normalize_statuses(statuses)
    status_set = set(status_filter)

    specs, _ = discover_specs(config, cwd)

    shipped: list[SummaryItem] = []
    active: list[SummaryItem] = []
    other: list[SummaryItem] = []
    versions_seen: list[str] = []

    metrics = SummaryMetrics()

    for spec in specs:
        if epic_id and spec.id != epic_id and spec.epic_id != epic_id:
            continue
        if status_set and spec.status not in status_set:
            continue

        eff_date = _extract_effective_date(spec)
        if parsed_from or parsed_to:
            if eff_date is None:
                continue
            if parsed_from and eff_date < parsed_from:
                continue
            if parsed_to and eff_date > parsed_to:
                continue

        category = _status_category(config, spec.status)
        item = SummaryItem(
            id=spec.id,
            kind=spec.kind,
            title=spec.title,
            status=spec.status,
            category=category,
            closed_reason=spec.closed_reason,
            version=spec.version,
            epic_id=spec.epic_id,
            authors=list(spec.authors),
            created=spec.created,
            updated=spec.updated,
            effective_date=eff_date.isoformat() if eff_date else None,
            tasks_done=spec.tasks_done,
            tasks_total=spec.tasks_total,
            files_count=len(spec.files),
            tests_count=_count_linked_tests(spec),
            files=list(spec.files),
            links=list(spec.links),
            excerpt=extract_spec_excerpt(spec.primary_file),
        )

        metrics.total += 1
        metrics.tasks_done += item.tasks_done
        metrics.tasks_total += item.tasks_total
        if item.version and item.version not in versions_seen:
            versions_seen.append(item.version)

        if category == "complete":
            metrics.shipped += 1
            if item.kind == "epic":
                metrics.epics_shipped += 1
            elif item.kind in ("bugfix", "hotfix"):
                metrics.fixes_shipped += 1
            else:
                metrics.features_shipped += 1
            shipped.append(item)
        elif category == "active":
            metrics.in_progress += 1
            active.append(item)
        elif category == "open":
            metrics.open += 1
            active.append(item)
        else:
            metrics.closed += 1
            other.append(item)

    metrics.versions = sorted(versions_seen, key=_version_sort_key)

    if sort_order in ("newest", "oldest"):
        reverse = sort_order == "newest"

        def _item_sort_key(item: SummaryItem) -> tuple[str, str]:
            return (item.updated or item.created or item.effective_date or "", item.id)

        shipped.sort(key=_item_sort_key, reverse=reverse)
        active.sort(key=_item_sort_key, reverse=reverse)
        other.sort(key=_item_sort_key, reverse=reverse)

    epic_spec_ids: set[str] | None = None
    if epic_id:
        epic_spec_ids = {s.id for s in specs if s.id == epic_id or s.epic_id == epic_id}

    summary_decisions: list[SummaryDecision] = []
    for dec in collect_decisions(specs, status="all", config=config, cwd=cwd):
        if epic_spec_ids is not None and not (set(dec.specs) & epic_spec_ids):
            continue
        dec_date_obj: date | None = None
        for raw_dt in (dec.created, dec.updated):
            if not raw_dt:
                continue
            m_dt = _ISO_DATE_RE.match(raw_dt.strip())
            if m_dt:
                try:
                    dec_date_obj = date.fromisoformat(m_dt.group(1))
                    break
                except ValueError:
                    continue
        if parsed_from or parsed_to:
            if dec_date_obj is None:
                continue
            if parsed_from and dec_date_obj < parsed_from:
                continue
            if parsed_to and dec_date_obj > parsed_to:
                continue
        summary_decisions.append(
            SummaryDecision(
                id=dec.id,
                status=dec.status,
                choice=dec.choice,
                rejected=list(dec.rejected),
                reason=dec.reason,
                specs=list(dec.specs),
                version=dec.version,
                date=dec_date_obj.isoformat() if dec_date_obj else None,
                superseded_by=dec.superseded_by,
            )
        )

    return RoadmapSummaryReport(
        project=config.project,
        audience=audience,
        date_from=parsed_from.isoformat() if parsed_from else None,
        date_to=parsed_to.isoformat() if parsed_to else None,
        status_filter=status_filter,
        epic_filter=epic_id,
        metrics=metrics,
        shipped=shipped,
        active=active,
        other=other,
        decisions=summary_decisions,
    )


def _window_label(report: RoadmapSummaryReport) -> str:
    if report.date_from and report.date_to:
        return f"{report.date_from} to {report.date_to}"
    if report.date_from:
        return f"Since {report.date_from}"
    if report.date_to:
        return f"Through {report.date_to}"
    return "All time"


def _stakeholder_groups(items: list[SummaryItem]) -> dict[str, list[SummaryItem]]:
    return {
        "Epics & Major Initiatives": [i for i in items if i.kind == "epic"],
        "New Capabilities": [i for i in items if i.kind not in ("epic", "bugfix", "hotfix")],
        "Reliability & Fixes": [i for i in items if i.kind in ("bugfix", "hotfix")],
    }


def render_summary_markdown(report: RoadmapSummaryReport) -> str:
    """Render report as Markdown tailored to engineering or stakeholders."""
    m = report.metrics
    window = _window_label(report)
    audience_label = (
        "Stakeholder Summary" if report.audience == "stakeholders" else "Engineering Summary"
    )
    lines: list[str] = [
        f"# {report.project} — {audience_label}",
        "",
        f"- **Period:** {window}",
    ]
    if report.epic_filter:
        lines.append(f"- **Epic:** `{report.epic_filter}`")
    if report.status_filter:
        lines.append(f"- **Status Filter:** {', '.join(report.status_filter)}")
    if m.versions:
        ver_span = f"{m.versions[0]} → {m.versions[-1]}" if len(m.versions) > 1 else m.versions[0]
        lines.append(f"- **Releases Covered:** {ver_span} ({len(m.versions)} version(s))")

    lines.extend(
        [
            "",
            "## Highlights",
            "",
            "| Shipped | Features | Fixes | Epics | Active / Open | Total Matched |",
            "| :---: | :---: | :---: | :---: | :---: | :---: |",
            f"| **{m.shipped}** | {m.features_shipped} | {m.fixes_shipped} | {m.epics_shipped} | {m.in_progress + m.open} | {m.total} |",
            "",
        ]
    )

    if m.total == 0:
        lines.append("_No specifications matched the requested filters._")
        lines.append("")
        return "\n".join(lines)

    if report.audience == "stakeholders":
        if report.shipped:
            lines.extend(["## What Shipped", ""])
            for group_title, group_items in _stakeholder_groups(report.shipped).items():
                if not group_items:
                    continue
                lines.extend([f"### {group_title}", ""])
                for item in group_items:
                    ver = f" *(v{item.version})*" if item.version else ""
                    lines.append(f"- **{item.title}**{ver}")
                    if item.excerpt:
                        lines.append(f"  {item.excerpt}")
                lines.append("")

        if report.active:
            lines.extend(["## In Progress & Upcoming", ""])
            for item in report.active:
                lines.append(f"- **{item.title}** *(status: {item.status})*")
                if item.excerpt:
                    lines.append(f"  {item.excerpt}")
            lines.append("")

        return "\n".join(lines)

    # Engineering audience
    if report.shipped:
        lines.extend(
            [
                "## Shipped Specifications",
                "",
                "| ID | Kind | Title | Version | Date | Tasks | Files / Tests | Authors |",
                "| :--- | :--- | :--- | :--- | :--- | :---: | :---: | :--- |",
            ]
        )
        for item in report.shipped:
            ver = f"`{item.version}`" if item.version else "—"
            dt = item.effective_date or "—"
            tasks = f"{item.tasks_done}/{item.tasks_total}" if item.tasks_total else "—"
            ft = f"{item.files_count}f / {item.tests_count}t"
            auth = ", ".join(item.authors) if item.authors else "—"
            link_suffix = (
                " · " + ", ".join(lnk.markdown_link() for lnk in item.links) if item.links else ""
            )
            lines.append(
                f"| `{item.id}` | `{item.kind}` | {item.title}{link_suffix} | {ver} | {dt} | {tasks} | {ft} | {auth} |"
            )
        lines.append("")

    if report.active:
        lines.extend(
            [
                "## Active & Open Specifications",
                "",
                "| ID | Kind | Status | Title | Tasks | Epic | Authors |",
                "| :--- | :--- | :--- | :--- | :---: | :--- | :--- |",
            ]
        )
        for item in report.active:
            tasks = f"{item.tasks_done}/{item.tasks_total}" if item.tasks_total else "—"
            ep = f"`{item.epic_id}`" if item.epic_id else "—"
            auth = ", ".join(item.authors) if item.authors else "—"
            link_suffix = (
                " · " + ", ".join(lnk.markdown_link() for lnk in item.links) if item.links else ""
            )
            lines.append(
                f"| `{item.id}` | `{item.kind}` | `{item.status}` | {item.title}{link_suffix} | {tasks} | {ep} | {auth} |"
            )
        lines.append("")

    if report.other:
        lines.extend(["## Closed / Deferred", ""])
        for item in report.other:
            reason_suffix = f" — {item.closed_reason}" if item.closed_reason else ""
            lines.append(
                f"- `{item.id}` ({item.kind}, `{item.status}`): {item.title}{reason_suffix}"
            )
        lines.append("")

    if report.decisions:
        lines.extend(
            [
                "## Architectural Decisions",
                "",
                "| ID | Version | Status | Choice | Rejected | Affected Specs |",
                "| :--- | :--- | :--- | :--- | :--- | :--- |",
            ]
        )
        for dec in report.decisions:
            ver = f"`v{dec.version}`" if dec.version else "—"
            st = (
                f"`superseded → {dec.superseded_by}`"
                if dec.status == "superseded" and dec.superseded_by
                else f"`{dec.status}`"
            )
            rej = ", ".join(dec.rejected) if dec.rejected else "—"
            sp = ", ".join(f"`{s}`" for s in dec.specs) if dec.specs else "—"
            lines.append(f"| `{dec.id}` | {ver} | {st} | {dec.choice} | {rej} | {sp} |")
        lines.append("")

    return "\n".join(lines)


def render_summary_text(report: RoadmapSummaryReport) -> str:
    """Render report as clean plain text for terminals or emails."""
    m = report.metrics
    title = (
        f"{report.project} — Stakeholder Summary"
        if report.audience == "stakeholders"
        else f"{report.project} — Engineering Summary"
    )
    lines = [
        title,
        "=" * len(title),
        f"Period: {_window_label(report)}",
        f"Summary: {m.shipped} shipped ({m.features_shipped} features, {m.fixes_shipped} fixes, "
        f"{m.epics_shipped} epics), {m.in_progress + m.open} active/open, {m.total} total",
        "",
    ]

    if m.total == 0:
        lines.append("No specifications matched the requested filters.")
        return "\n".join(lines) + "\n"

    if report.audience == "stakeholders":
        if report.shipped:
            lines.append("WHAT SHIPPED")
            lines.append("------------")
            for group_title, group_items in _stakeholder_groups(report.shipped).items():
                if not group_items:
                    continue
                lines.append(f"[{group_title}]")
                for item in group_items:
                    ver = f" (v{item.version})" if item.version else ""
                    lines.append(f"  * {item.title}{ver}")
                    if item.excerpt:
                        lines.append(f"    {item.excerpt}")
            lines.append("")
        if report.active:
            lines.append("IN PROGRESS & UPCOMING")
            lines.append("----------------------")
            for item in report.active:
                lines.append(f"  * {item.title} [{item.status}]")
            lines.append("")
        return "\n".join(lines)

    if report.shipped:
        lines.append("SHIPPED SPECIFICATIONS")
        lines.append("----------------------")
        for item in report.shipped:
            ver = f"v{item.version}" if item.version else "-"
            dt = item.effective_date or "-"
            tasks = f"{item.tasks_done}/{item.tasks_total}" if item.tasks_total else "-"
            link_part = f", links={','.join(lnk.ref for lnk in item.links)}" if item.links else ""
            lines.append(
                f"  - {item.id} [{item.kind}] {item.title} "
                f"({ver}, {dt}, tasks={tasks}, files={item.files_count}, tests={item.tests_count}{link_part})"
            )
        lines.append("")

    if report.active:
        lines.append("ACTIVE & OPEN SPECIFICATIONS")
        lines.append("----------------------------")
        for item in report.active:
            tasks = f"{item.tasks_done}/{item.tasks_total}" if item.tasks_total else "-"
            lines.append(f"  - {item.id} [{item.kind}/{item.status}] {item.title} (tasks={tasks})")
        lines.append("")

    if report.decisions:
        lines.append("ARCHITECTURAL DECISIONS")
        lines.append("-----------------------")
        for dec in report.decisions:
            ver = f"v{dec.version}" if dec.version else "-"
            rej = f" | rejected: {', '.join(dec.rejected)}" if dec.rejected else ""
            lines.append(f"  - {dec.id} [{dec.status}] {dec.choice} ({ver}{rej})")
        lines.append("")

    return "\n".join(lines)


def render_summary_json(report: RoadmapSummaryReport) -> str:
    """Render structured JSON summary."""
    return json.dumps(report.model_dump(mode="json"), indent=2) + "\n"


def render_summary_csv(report: RoadmapSummaryReport) -> str:
    """Render spreadsheet-friendly CSV summary."""
    buf = io.StringIO()
    writer = csv.writer(buf, lineterminator="\n")
    all_items = [*report.shipped, *report.active, *report.other]
    if report.audience == "stakeholders":
        writer.writerow(["category", "kind", "title", "status", "version", "date", "summary"])
        for item in all_items:
            writer.writerow(
                [
                    item.category,
                    item.kind,
                    item.title,
                    item.status,
                    item.version or "",
                    item.effective_date or "",
                    item.excerpt,
                ]
            )
    else:
        writer.writerow(
            [
                "id",
                "kind",
                "title",
                "status",
                "category",
                "version",
                "date",
                "epic_id",
                "tasks_done",
                "tasks_total",
                "files_count",
                "tests_count",
                "authors",
            ]
        )
        for item in all_items:
            writer.writerow(
                [
                    item.id,
                    item.kind,
                    item.title,
                    item.status,
                    item.category,
                    item.version or "",
                    item.effective_date or "",
                    item.epic_id or "",
                    item.tasks_done,
                    item.tasks_total,
                    item.files_count,
                    item.tests_count,
                    ";".join(item.authors),
                ]
            )
    return buf.getvalue()


def _esc(val: object) -> str:
    return html.escape(str(val), quote=True)


def render_summary_html(report: RoadmapSummaryReport) -> str:
    """Render a self-contained, print-ready HTML report (XSS-safe, zero external assets)."""
    m = report.metrics
    audience_title = (
        "Stakeholder Summary" if report.audience == "stakeholders" else "Engineering Summary"
    )
    heading = f"{_esc(report.project)} — {audience_title}"
    window = _esc(_window_label(report))

    body_parts: list[str] = []
    if m.total == 0:
        body_parts.append("<p class='empty'>No specifications matched the requested filters.</p>")
    elif report.audience == "stakeholders":
        if report.shipped:
            body_parts.append("<h2>What Shipped</h2>")
            for group_title, group_items in _stakeholder_groups(report.shipped).items():
                if not group_items:
                    continue
                body_parts.append(f"<h3>{_esc(group_title)}</h3><ul class='items'>")
                for item in group_items:
                    ver = (
                        f" <span class='badge'>v{_esc(item.version)}</span>" if item.version else ""
                    )
                    excerpt = f"<p class='excerpt'>{_esc(item.excerpt)}</p>" if item.excerpt else ""
                    body_parts.append(f"<li><strong>{_esc(item.title)}</strong>{ver}{excerpt}</li>")
                body_parts.append("</ul>")
        if report.active:
            body_parts.append("<h2>In Progress &amp; Upcoming</h2><ul class='items'>")
            for item in report.active:
                excerpt = f"<p class='excerpt'>{_esc(item.excerpt)}</p>" if item.excerpt else ""
                body_parts.append(
                    f"<li><strong>{_esc(item.title)}</strong> "
                    f"<span class='badge muted'>{_esc(item.status)}</span>{excerpt}</li>"
                )
            body_parts.append("</ul>")
    else:
        if report.shipped:
            body_parts.append(
                "<h2>Shipped Specifications</h2>"
                "<table><thead><tr>"
                "<th>ID</th><th>Kind</th><th>Title</th><th>Version</th>"
                "<th>Date</th><th>Tasks</th><th>Files / Tests</th><th>Authors</th>"
                "</tr></thead><tbody>"
            )
            for item in report.shipped:
                tasks = f"{item.tasks_done}/{item.tasks_total}" if item.tasks_total else "—"
                body_parts.append(
                    "<tr>"
                    f"<td><code>{_esc(item.id)}</code></td>"
                    f"<td>{_esc(item.kind)}</td>"
                    f"<td>{_esc(item.title)}</td>"
                    f"<td>{_esc(item.version or '—')}</td>"
                    f"<td>{_esc(item.effective_date or '—')}</td>"
                    f"<td>{_esc(tasks)}</td>"
                    f"<td>{item.files_count}f / {item.tests_count}t</td>"
                    f"<td>{_esc(', '.join(item.authors) or '—')}</td>"
                    "</tr>"
                )
            body_parts.append("</tbody></table>")
        if report.active:
            body_parts.append(
                "<h2>Active &amp; Open Specifications</h2>"
                "<table><thead><tr>"
                "<th>ID</th><th>Kind</th><th>Status</th><th>Title</th><th>Tasks</th><th>Epic</th>"
                "</tr></thead><tbody>"
            )
            for item in report.active:
                tasks = f"{item.tasks_done}/{item.tasks_total}" if item.tasks_total else "—"
                body_parts.append(
                    "<tr>"
                    f"<td><code>{_esc(item.id)}</code></td>"
                    f"<td>{_esc(item.kind)}</td>"
                    f"<td><span class='badge muted'>{_esc(item.status)}</span></td>"
                    f"<td>{_esc(item.title)}</td>"
                    f"<td>{_esc(tasks)}</td>"
                    f"<td>{_esc(item.epic_id or '—')}</td>"
                    "</tr>"
                )
            body_parts.append("</tbody></table>")
        if report.decisions:
            body_parts.append(
                "<h2>Architectural Decisions</h2>"
                "<table><thead><tr>"
                "<th>ID</th><th>Version</th><th>Status</th><th>Choice</th><th>Rejected</th><th>Affected Specs</th>"
                "</tr></thead><tbody>"
            )
            for dec in report.decisions:
                body_parts.append(
                    "<tr>"
                    f"<td><code>{_esc(dec.id)}</code></td>"
                    f"<td>{_esc(f'v{dec.version}' if dec.version else '—')}</td>"
                    f"<td><span class='badge'>{_esc(dec.status)}</span></td>"
                    f"<td>{_esc(dec.choice)}</td>"
                    f"<td>{_esc(', '.join(dec.rejected) or '—')}</td>"
                    f"<td>{_esc(', '.join(dec.specs) or '—')}</td>"
                    "</tr>"
                )
            body_parts.append("</tbody></table>")

    content_html = "\n".join(body_parts)
    return f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8" />
<meta name="viewport" content="width=device-width, initial-scale=1" />
<title>{heading}</title>
<style>
  body {{ font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif; color: #1f2937; max-width: 960px; margin: 2rem auto; padding: 0 1.25rem; line-height: 1.55; }}
  h1 {{ margin-bottom: 0.25rem; color: #111827; }}
  .meta {{ color: #6b7280; margin-bottom: 1.5rem; font-size: 0.95rem; }}
  .kpis {{ display: grid; grid-template-columns: repeat(auto-fit, minmax(130px, 1fr)); gap: 0.75rem; margin-bottom: 2rem; }}
  .kpi {{ background: #f9fafb; border: 1px solid #e5e7eb; border-radius: 8px; padding: 0.85rem 1rem; }}
  .kpi .val {{ font-size: 1.5rem; font-weight: 700; color: #4f46e5; }}
  .kpi .lbl {{ font-size: 0.8rem; color: #6b7280; text-transform: uppercase; letter-spacing: 0.04em; }}
  h2 {{ margin-top: 1.75rem; border-bottom: 1px solid #e5e7eb; padding-bottom: 0.35rem; }}
  h3 {{ margin-top: 1.25rem; color: #374151; }}
  table {{ width: 100%; border-collapse: collapse; font-size: 0.9rem; margin-top: 0.75rem; }}
  th, td {{ text-align: left; padding: 0.55rem 0.65rem; border-bottom: 1px solid #e5e7eb; }}
  th {{ background: #f3f4f6; font-weight: 600; }}
  code {{ background: #f3f4f6; padding: 0.1rem 0.3rem; border-radius: 4px; font-size: 0.85em; }}
  .badge {{ display: inline-block; background: #eef2ff; color: #4338ca; padding: 0.1rem 0.45rem; border-radius: 999px; font-size: 0.78rem; font-weight: 600; }}
  .badge.muted {{ background: #f3f4f6; color: #4b5563; }}
  .items {{ padding-left: 1.25rem; }}
  .items li {{ margin-bottom: 0.75rem; }}
  .excerpt {{ margin: 0.25rem 0 0; color: #4b5563; font-size: 0.92rem; }}
  .empty {{ color: #6b7280; font-style: italic; }}
</style>
</head>
<body>
  <h1>{heading}</h1>
  <div class="meta">Period: {window}</div>
  <div class="kpis">
    <div class="kpi"><div class="val">{m.shipped}</div><div class="lbl">Shipped</div></div>
    <div class="kpi"><div class="val">{m.features_shipped}</div><div class="lbl">Features</div></div>
    <div class="kpi"><div class="val">{m.fixes_shipped}</div><div class="lbl">Fixes</div></div>
    <div class="kpi"><div class="val">{m.epics_shipped}</div><div class="lbl">Epics</div></div>
    <div class="kpi"><div class="val">{m.in_progress + m.open}</div><div class="lbl">Active / Open</div></div>
  </div>
  {content_html}
</body>
</html>
"""


def render_roadmap_summary(report: RoadmapSummaryReport, fmt: SummaryFormat = "markdown") -> str:
    """Dispatch report rendering to the requested output format."""
    if fmt == "markdown":
        return render_summary_markdown(report)
    if fmt == "html":
        return render_summary_html(report)
    if fmt == "json":
        return render_summary_json(report)
    if fmt == "text":
        return render_summary_text(report)
    if fmt == "csv":
        return render_summary_csv(report)
    raise RoadmapSummaryError(f"Unsupported summary format '{fmt}'.")
