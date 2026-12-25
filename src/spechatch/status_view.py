"""Local-first CLI status cockpit, Kanban board, and dependency graph views."""

from __future__ import annotations

import os
import re
import subprocess
import sys
from pathlib import Path
from typing import Any, Literal, TextIO

from pydantic import BaseModel, Field

from spechatch.agent_compiler import check_agent_compiler_drift
from spechatch.config import ProjectConfig
from spechatch.decisions import DecisionEntry, collect_decisions
from spechatch.lessons import LessonEntry, collect_lessons
from spechatch.roadmap import diff_roadmap
from spechatch.specs import SpecRecord, discover_specs
from spechatch.versioning import VersionError, detect_project_version

_VERSION_PART_RE = re.compile(r"\d+")


class StatusHealth(BaseModel):
    """Repository health and drift indicators."""

    roadmap_ok: bool = True
    compiler_enabled: bool = False
    compiler_ok: bool = True
    compiler_drifted_files: list[str] = Field(default_factory=list)
    active_decisions_count: int = 0
    active_lessons_count: int = 0
    parse_errors_count: int = 0


class StatusSummary(BaseModel):
    """Aggregated spec completion counts."""

    total: int = 0
    complete: int = 0
    active: int = 0
    open: int = 0
    completion_pct: int = 0


class StatusSpecItem(BaseModel):
    """Normalized spec entry for cockpit, board, and graph rendering."""

    id: str
    kind: str
    title: str
    status: str
    category: Literal["open", "active", "complete"] = "open"
    epic_id: str | None = None
    version: str | None = None
    updated: str | None = None
    tasks_done: int = 0
    tasks_total: int = 0
    depends_on: list[str] = Field(default_factory=list)
    blocked_by: list[str] = Field(default_factory=list)
    claimed_by: str | None = None
    test_health: str | None = None


class StatusEpicGroup(BaseModel):
    """Epic and its child specs for dependency graph rendering."""

    epic_id: str
    title: str
    status: str
    done_count: int = 0
    total_count: int = 0
    children: list[StatusSpecItem] = Field(default_factory=list)


class StatusRemoteInfo(BaseModel):
    """Optional Incubator enrichment state."""

    connected: bool = False
    url: str | None = None
    active_claims: int = 0
    regressed_specs: list[str] = Field(default_factory=list)
    warning: str | None = None


class StatusSnapshot(BaseModel):
    """Complete structured snapshot emitted by `spechatch status`."""

    project: str
    version: str | None = None
    branch: str | None = None
    mode: str
    epic_filter: str | None = None
    health: StatusHealth
    summary: StatusSummary
    open_specs: list[StatusSpecItem] = Field(default_factory=list)
    active_specs: list[StatusSpecItem] = Field(default_factory=list)
    recent_shipped: list[StatusSpecItem] = Field(default_factory=list)
    active_decisions: list[DecisionEntry] = Field(default_factory=list)
    active_lessons: list[LessonEntry] = Field(default_factory=list)
    epics: list[StatusEpicGroup] = Field(default_factory=list)
    standalone_graph: list[StatusSpecItem] = Field(default_factory=list)
    remote: StatusRemoteInfo | None = None


def should_use_color(*, stream: TextIO | None = None, no_color: bool = False) -> bool:
    """Return True only when stdout is a TTY and color is not disabled."""
    if no_color or os.environ.get("NO_COLOR") is not None:
        return False
    target = stream if stream is not None else sys.stdout
    isatty = getattr(target, "isatty", None)
    return callable(isatty) and bool(isatty())


def should_use_unicode(*, stream: TextIO | None = None) -> bool:
    """Return True when the output stream encoding supports UTF-8 box/bar glyphs."""
    target = stream if stream is not None else sys.stdout
    encoding = getattr(target, "encoding", None) or ""
    return "utf" in encoding.lower()


def _detect_git_branch(cwd: Path) -> str | None:
    try:
        proc = subprocess.run(
            ["git", "rev-parse", "--abbrev-ref", "HEAD"],
            cwd=cwd,
            capture_output=True,
            text=True,
            check=False,
            timeout=3,
        )
    except (OSError, subprocess.SubprocessError):
        return None
    if proc.returncode != 0:
        return None
    branch = proc.stdout.strip()
    return branch or None


def _version_sort_key(ver: str | None) -> tuple[int, ...]:
    if not ver:
        return (0,)
    nums = [int(m) for m in _VERSION_PART_RE.findall(ver)]
    return tuple(nums) if nums else (0,)


def _status_category(config: ProjectConfig, status: str) -> Literal["open", "active", "complete"]:
    defn = config.statuses.definitions.get(status)
    if defn is None:
        return "open"
    if defn.category == "complete":
        return "complete"
    if defn.category == "active":
        return "active"
    return "open"


def _spec_to_item(
    config: ProjectConfig,
    spec: SpecRecord,
    complete_ids: set[str],
    remote_claims: dict[str, str],
    remote_health: dict[str, str],
) -> StatusSpecItem:
    cat = _status_category(config, spec.status)
    blocked = (
        [dep for dep in spec.depends_on if dep not in complete_ids] if cat != "complete" else []
    )
    return StatusSpecItem(
        id=spec.id,
        kind=spec.kind,
        title=spec.title,
        status=spec.status,
        category=cat,
        epic_id=spec.epic_id,
        version=spec.version,
        updated=spec.updated or spec.created,
        tasks_done=spec.tasks_done,
        tasks_total=spec.tasks_total,
        depends_on=list(spec.depends_on),
        blocked_by=blocked,
        claimed_by=remote_claims.get(spec.id),
        test_health=remote_health.get(spec.id),
    )


def build_status_snapshot(
    config: ProjectConfig,
    cwd: Path,
    *,
    epic_id: str | None = None,
    recent: int = 5,
    remote_context: dict[str, Any] | None = None,
    remote_url: str | None = None,
    remote_warning: str | None = None,
    locale: str | None = None,
) -> StatusSnapshot:
    """Build a structured `StatusSnapshot` from local specs and optional Incubator state."""
    all_specs, parse_errors = discover_specs(config, cwd)
    complete_ids = {s.id for s in all_specs if _status_category(config, s.status) == "complete"}

    if epic_id:
        filtered = [s for s in all_specs if s.id == epic_id or s.epic_id == epic_id]
    else:
        filtered = list(all_specs)

    remote_claims: dict[str, str] = {}
    remote_health: dict[str, str] = {}
    remote_info: StatusRemoteInfo | None = None
    if remote_context is not None:
        raw_claims = remote_context.get("active_claims") or remote_context.get("claims") or []
        if isinstance(raw_claims, list):
            for c in raw_claims:
                if isinstance(c, dict) and c.get("spec_id") and c.get("claimed_by"):
                    remote_claims[str(c["spec_id"])] = str(c["claimed_by"])
        raw_regressed = remote_context.get("regressed_specs") or []
        regressed_ids: list[str] = []
        if isinstance(raw_regressed, list):
            for item in raw_regressed:
                sid = (
                    str(item.get("spec_id") or item.get("id"))
                    if isinstance(item, dict)
                    else str(item)
                )
                if sid:
                    regressed_ids.append(sid)
                    remote_health[sid] = "regressed"
        remote_info = StatusRemoteInfo(
            connected=True,
            url=remote_url,
            active_claims=len(remote_claims),
            regressed_specs=regressed_ids,
        )
    elif remote_warning is not None:
        remote_info = StatusRemoteInfo(
            connected=False,
            url=remote_url,
            warning=remote_warning,
        )

    items = [_spec_to_item(config, s, complete_ids, remote_claims, remote_health) for s in filtered]

    open_specs = [i for i in items if i.category == "open"]
    active_specs = [i for i in items if i.category == "active"]
    complete_specs = [i for i in items if i.category == "complete"]

    total = len(items)
    complete_count = len(complete_specs)
    pct = int(round((complete_count / total) * 100)) if total > 0 else 0

    recent_limit = max(0, recent)
    recent_shipped = sorted(
        complete_specs,
        key=lambda i: (_version_sort_key(i.version), i.updated or "", i.id),
        reverse=True,
    )[:recent_limit]

    active_decisions = collect_decisions(filtered, status="active", config=config, cwd=cwd)
    active_lessons, lesson_parse_errors = collect_lessons(config, cwd, status="active")

    # Health checks
    try:
        roadmap_drift, _ = diff_roadmap(config, cwd, locale=locale)
    except Exception:
        roadmap_drift = False

    compiler_enabled = bool(config.agents.compiler.enabled)
    compiler_drifted: list[str] = []
    if compiler_enabled and not config.agents.compiler.gitignore_targets:
        compiler_drifted = check_agent_compiler_drift(config, cwd)

    try:
        detected_version = detect_project_version(cwd).version
    except VersionError:
        detected_version = None

    # Epic & dependency graph grouping
    epic_specs = [i for i in items if i.kind == "epic"]
    epic_groups: list[StatusEpicGroup] = []
    grouped_child_ids: set[str] = set()
    for ep in epic_specs:
        children = [i for i in items if i.epic_id == ep.id and i.id != ep.id]
        for ch in children:
            grouped_child_ids.add(ch.id)
        done_ch = sum(1 for ch in children if ch.category == "complete")
        epic_groups.append(
            StatusEpicGroup(
                epic_id=ep.id,
                title=ep.title,
                status=ep.status,
                done_count=done_ch,
                total_count=len(children),
                children=children,
            )
        )

    standalone_graph = [
        i
        for i in items
        if i.kind != "epic"
        and i.id not in grouped_child_ids
        and (i.category != "complete" or bool(i.depends_on))
    ]

    return StatusSnapshot(
        project=config.project,
        version=detected_version,
        branch=_detect_git_branch(cwd),
        mode=config.mode,
        epic_filter=epic_id,
        health=StatusHealth(
            roadmap_ok=not roadmap_drift,
            compiler_enabled=compiler_enabled,
            compiler_ok=len(compiler_drifted) == 0,
            compiler_drifted_files=compiler_drifted,
            active_decisions_count=len(active_decisions),
            active_lessons_count=len(active_lessons),
            parse_errors_count=len(parse_errors) + len(lesson_parse_errors),
        ),
        summary=StatusSummary(
            total=total,
            complete=complete_count,
            active=len(active_specs),
            open=len(open_specs),
            completion_pct=pct,
        ),
        open_specs=open_specs,
        active_specs=active_specs,
        recent_shipped=recent_shipped,
        active_decisions=active_decisions,
        active_lessons=active_lessons,
        epics=epic_groups,
        standalone_graph=standalone_graph,
        remote=remote_info,
    )


def _c(text: str, code: str, *, color: bool) -> str:
    if not color:
        return text
    return f"\033[{code}m{text}\033[0m"


def _progress_bar(done: int, total: int, *, width: int = 10, unicode_ui: bool = True) -> str:
    fill_ch = "█" if unicode_ui else "#"
    empty_ch = "░" if unicode_ui else "-"
    if total <= 0:
        return f"[{empty_ch * width}]"
    ratio = max(0.0, min(1.0, done / total))
    filled = int(round(ratio * width))
    return f"[{fill_ch * filled}{empty_ch * (width - filled)}]"


def _truncate(text: str, max_len: int) -> str:
    if len(text) <= max_len:
        return text
    if max_len <= 3:
        return text[:max_len]
    return text[: max_len - 1] + "…"


def render_status_cockpit(
    snapshot: StatusSnapshot,
    *,
    color: bool = False,
    unicode_ui: bool = True,
) -> str:
    """Render the default morning cockpit terminal view."""
    tl, tr, bl, br, hz, vt = (
        ("╭", "╮", "╰", "╯", "─", "│") if unicode_ui else ("+", "+", "+", "+", "-", "|")
    )
    dot = " · " if unicode_ui else " | "
    width = 78

    ver_str = f" v{snapshot.version}" if snapshot.version else ""
    branch_str = f"branch: {snapshot.branch}{dot}" if snapshot.branch else ""
    epic_str = f"epic: {snapshot.epic_filter}{dot}" if snapshot.epic_filter else ""
    title_left = f" {snapshot.project}{ver_str} "
    title_right = f" {epic_str}{branch_str}{snapshot.mode} "

    bar = _progress_bar(
        snapshot.summary.complete,
        snapshot.summary.total,
        width=20,
        unicode_ui=unicode_ui,
    )
    line1_raw = (
        f" Specs: {snapshot.summary.total} total "
        f"({snapshot.summary.complete} done{dot}{snapshot.summary.active} active{dot}{snapshot.summary.open} open)  "
        f"{bar} {snapshot.summary.completion_pct}%"
    )

    rm_label = (
        _c("Roadmap OK", "32", color=color)
        if snapshot.health.roadmap_ok
        else _c("Roadmap DRIFT", "31", color=color)
    )
    if snapshot.health.compiler_enabled:
        comp_label = (
            _c("Compiler OK", "32", color=color)
            if snapshot.health.compiler_ok
            else _c(
                f"Compiler DRIFT ({len(snapshot.health.compiler_drifted_files)})",
                "31",
                color=color,
            )
        )
    else:
        comp_label = "Compiler off"
    dec_label = f"Decisions: {snapshot.health.active_decisions_count} active"
    les_label = f"Lessons: {snapshot.health.active_lessons_count} active"

    remote_parts: list[str] = []
    if snapshot.remote is not None:
        if snapshot.remote.connected:
            remote_parts.append(_c("Incubator: online", "32", color=color))
            if snapshot.remote.active_claims:
                remote_parts.append(f"Claims: {snapshot.remote.active_claims}")
            if snapshot.remote.regressed_specs:
                remote_parts.append(
                    _c(f"Regressed: {len(snapshot.remote.regressed_specs)}", "31", color=color)
                )
        else:
            remote_parts.append(_c("Incubator: offline", "33", color=color))

    health_parts = [rm_label, comp_label, dec_label, les_label, *remote_parts]
    line2 = f" Health: {dot.join(health_parts)}"
    line2_plain_len = len(re.sub(r"\x1b\[[0-9;]*m", "", line2))

    inner_w = max(
        width - 2,
        len(title_left) + len(title_right) + 4,
        len(line1_raw) + 2,
        line2_plain_len + 2,
    )
    fill_len = inner_w - len(title_left) - len(title_right) - 2
    top_border = f"{tl}{hz}{title_left}{hz * fill_len}{title_right}{hz}{tr}"
    bot_border = f"{bl}{hz * inner_w}{br}"
    line2_pad = " " * max(0, inner_w - 2 - line2_plain_len)

    lines: list[str] = [
        _c(top_border, "1;36", color=color),
        f"{vt} {line1_raw.ljust(inner_w - 2)} {vt}",
        f"{vt} {line2}{line2_pad} {vt}",
        _c(bot_border, "1;36", color=color),
        "",
    ]

    # Active & Open Specs
    in_flight = [*snapshot.active_specs, *snapshot.open_specs]
    lines.append(_c("ACTIVE / OPEN SPECS", "1;33", color=color))
    if not in_flight:
        lines.append("  All specs complete (0 active or open).")
    else:
        for item in in_flight:
            tbar = _progress_bar(item.tasks_done, item.tasks_total, width=10, unicode_ui=unicode_ui)
            tcount = f"{item.tasks_done}/{item.tasks_total}"
            status_tag = _c(
                f"{item.status:<11}",
                "36" if item.category == "active" else "33",
                color=color,
            )
            extras: list[str] = []
            if item.blocked_by:
                extras.append(_c(f"blocked:{','.join(item.blocked_by)}", "31", color=color))
            if item.claimed_by:
                extras.append(_c(f"@{item.claimed_by}", "35", color=color))
            if item.test_health == "regressed":
                extras.append(_c("REGRESSED", "1;31", color=color))
            extra_str = f"  {' '.join(extras)}" if extras else ""
            lines.append(
                f"  {item.id:<8} {item.kind:<12} {status_tag} "
                f"{_truncate(item.title, 29):<29} {tbar} {tcount}{extra_str}"
            )
    lines.append("")

    # Active Architectural Decisions
    lines.append(
        _c(
            f"ACTIVE ARCHITECTURAL DECISIONS ({len(snapshot.active_decisions)})",
            "1;35",
            color=color,
        )
    )
    if not snapshot.active_decisions:
        lines.append("  None recorded yet. Use 'spechatch decisions add --choice ...'.")
    else:
        for dec in snapshot.active_decisions[:6]:
            scope_str = f"scope: {', '.join(dec.scope)}" if dec.scope else "scope: project-wide"
            lines.append(
                f"  {dec.id:<8} {_truncate(dec.choice, 46):<46}  {_c(scope_str, '2', color=color)}"
            )
        if len(snapshot.active_decisions) > 6:
            lines.append(
                f"  ... and {len(snapshot.active_decisions) - 6} more (run 'spechatch decisions list')"
            )
    lines.append("")

    # Active Lessons Learned
    lines.append(
        _c(
            f"ACTIVE LESSONS LEARNED ({len(snapshot.active_lessons)})",
            "1;36",
            color=color,
        )
    )
    if not snapshot.active_lessons:
        lines.append("  None recorded yet. Use 'spechatch lessons add --title ...'.")
    else:
        for les in snapshot.active_lessons[:6]:
            sev_color = (
                "31"
                if les.severity in ("critical", "high")
                else ("33" if les.severity == "medium" else "2")
            )
            sev_tag = _c(f"[{les.severity}]", sev_color, color=color)
            scope_str = f"scope: {', '.join(les.scope)}" if les.scope else "scope: project-wide"
            lines.append(
                f"  {les.id:<8} {sev_tag:<10} {_truncate(les.title, 36):<36}  {_c(scope_str, '2', color=color)}"
            )
        if len(snapshot.active_lessons) > 6:
            lines.append(
                f"  ... and {len(snapshot.active_lessons) - 6} more (run 'spechatch lessons list')"
            )
    lines.append("")

    # Recently Shipped
    lines.append(_c("RECENTLY SHIPPED", "1;32", color=color))
    if not snapshot.recent_shipped:
        lines.append("  No completed specs yet.")
    else:
        for item in snapshot.recent_shipped:
            ver_col = f"v{item.version}" if item.version else "-"
            lines.append(
                f"  {_c(f'{ver_col:<8}', '32', color=color)} {item.id:<8} {_truncate(item.title, 58)}"
            )

    return "\n".join(lines) + "\n"


def render_status_board(
    snapshot: StatusSnapshot,
    *,
    color: bool = False,
    unicode_ui: bool = True,
) -> str:
    """Render a 3-column terminal Kanban board (OPEN | IN PROGRESS | DONE · RECENT)."""
    sep = " │ " if unicode_ui else " | "
    rule_ch = "─" if unicode_ui else "-"
    cross = "─┼─" if unicode_ui else "-+-"
    col_w = 26

    headers = [
        f"OPEN ({len(snapshot.open_specs)})",
        f"IN PROGRESS ({len(snapshot.active_specs)})",
        f"DONE · RECENT ({len(snapshot.recent_shipped)})"
        if unicode_ui
        else f"DONE - RECENT ({len(snapshot.recent_shipped)})",
    ]

    def _card_lines(items: list[StatusSpecItem], show_progress: bool) -> list[str]:
        if not items:
            return ["(none)"]
        out: list[str] = []
        for idx, it in enumerate(items):
            if idx > 0:
                out.append("")
            out.append(_truncate(f"{it.id} {it.title}", col_w))
            if show_progress and it.tasks_total > 0:
                tbar = _progress_bar(it.tasks_done, it.tasks_total, width=8, unicode_ui=unicode_ui)
                out.append(f"{tbar} {it.tasks_done}/{it.tasks_total}")
            elif it.version and it.category == "complete":
                out.append(f"[v{it.version}] {it.status}")
            else:
                out.append(f"[{it.status}]")
        return out

    col1 = _card_lines(snapshot.open_specs, show_progress=False)
    col2 = _card_lines(snapshot.active_specs, show_progress=True)
    col3 = _card_lines(snapshot.recent_shipped, show_progress=False)
    max_rows = max(len(col1), len(col2), len(col3))

    title = f"{snapshot.project} — Kanban Board ({snapshot.summary.completion_pct}% complete)"
    lines = [
        _c(title, "1;36", color=color),
        "",
        sep.join(
            [
                _c(headers[0].ljust(col_w), "1;33", color=color),
                _c(headers[1].ljust(col_w), "1;36", color=color),
                _c(headers[2].ljust(col_w), "1;32", color=color),
            ]
        ),
        cross.join([rule_ch * col_w, rule_ch * col_w, rule_ch * col_w]),
    ]
    for r in range(max_rows):
        c1 = col1[r] if r < len(col1) else ""
        c2 = col2[r] if r < len(col2) else ""
        c3 = col3[r] if r < len(col3) else ""
        lines.append(sep.join([c1.ljust(col_w), c2.ljust(col_w), c3.ljust(col_w)]))

    return "\n".join(lines) + "\n"


def render_status_graph(
    snapshot: StatusSnapshot,
    *,
    color: bool = False,
    unicode_ui: bool = True,
) -> str:
    """Render an epic and `depends_on` dependency tree."""
    branch_mid = "├── " if unicode_ui else "|-- "
    branch_end = "└── " if unicode_ui else "`-- "
    arrow = "←" if unicode_ui else "<-"

    def _state_badge(item: StatusSpecItem) -> str:
        if item.category == "complete":
            return _c("[done]", "32", color=color)
        if item.blocked_by:
            return _c(f"[blocked by {', '.join(item.blocked_by)}]", "31", color=color)
        if item.category == "closed" or item.status in (
            "deferred",
            "on_hold",
            "cancelled",
            "wont_fix",
        ):
            return _c(f"[{item.status}]", "2", color=color)
        if item.category == "active" or item.status in ("approved", "clarified"):
            return _c("[ready]", "36", color=color)
        return _c(f"[{item.status}]", "33", color=color)

    lines: list[str] = [
        _c(f"{snapshot.project} — Epic & Dependency Graph", "1;36", color=color),
        "",
    ]

    if not snapshot.epics and not snapshot.standalone_graph:
        lines.append("No epics or active dependency graphs found.")
        return "\n".join(lines) + "\n"

    for ep in snapshot.epics:
        pct = int(round((ep.done_count / ep.total_count) * 100)) if ep.total_count > 0 else 0
        bar = _progress_bar(ep.done_count, ep.total_count, width=10, unicode_ui=unicode_ui)
        lines.append(
            f"{_c(ep.epic_id, '1;35', color=color)} {ep.title}  {bar} "
            f"{ep.done_count}/{ep.total_count} ({pct}%)"
        )
        if not ep.children:
            lines.append(f"  {branch_end}(no child specs)")
        for idx, ch in enumerate(ep.children):
            connector = branch_end if idx == len(ep.children) - 1 else branch_mid
            dep_str = f"  {arrow} depends on {', '.join(ch.depends_on)}" if ch.depends_on else ""
            lines.append(f"  {connector}{ch.id} {ch.title}  {_state_badge(ch)}{dep_str}")
        lines.append("")

    if snapshot.standalone_graph:
        lines.append(_c("STANDALONE / ACTIVE SPECS", "1;33", color=color))
        for idx, item in enumerate(snapshot.standalone_graph):
            connector = branch_end if idx == len(snapshot.standalone_graph) - 1 else branch_mid
            dep_str = (
                f"  {arrow} depends on {', '.join(item.depends_on)}" if item.depends_on else ""
            )
            lines.append(f"  {connector}{item.id} {item.title}  {_state_badge(item)}{dep_str}")

    return "\n".join(lines).rstrip() + "\n"
