"""Deterministic SPECS-ROADMAP.md renderer and drift detector."""

from __future__ import annotations

import difflib
import os
from pathlib import Path

from spechatch.agents import MANAGED_MARKER
from spechatch.config import ProjectConfig
from spechatch.decisions import DecisionEntry, collect_decisions
from spechatch.i18n import DEFAULT_LOCALE, normalize_locale, t
from spechatch.lessons import collect_lessons
from spechatch.specs import SpecRecord, compute_upstream_invalidation, discover_specs

_KNOWN_KINDS: frozenset[str] = frozenset(
    {
        "epic",
        "spec",
        "bugfix",
        "hotfix",
        "brainstorm",
        "nice-to-have",
        "code-review",
    }
)

_KIND_ORDER: tuple[str, ...] = (
    "epic",
    "spec",
    "bugfix",
    "hotfix",
    "brainstorm",
    "nice-to-have",
    "code-review",
)


def _relative_link(from_file: Path, to_file: Path) -> str:
    rel = os.path.relpath(to_file.resolve(), from_file.resolve().parent)
    return Path(rel).as_posix()


def _epic_progress(
    epic: SpecRecord,
    all_specs: list[SpecRecord],
    config: ProjectConfig,
    locale: str = DEFAULT_LOCALE,
) -> str:
    children = [s for s in all_specs if s.epic_id == epic.id]
    if not children:
        return t("roadmap.progress_done", locale, done=0, total=0)

    done_count = 0
    active_total = 0
    for child in children:
        defn = config.statuses.definitions.get(child.status)
        category = defn.category if defn is not None else "open"
        if category == "closed":
            continue
        active_total += 1
        if category == "complete":
            done_count += 1
    return t("roadmap.progress_done", locale, done=done_count, total=active_total)


def _section_heading(kind: str, locale: str = DEFAULT_LOCALE) -> str:
    if kind in _KNOWN_KINDS:
        return t(f"roadmap.kind.{kind}", locale)
    return kind.replace("-", " ").replace("_", " ").title()


def _table_header(columns: tuple[str, ...], locale: str) -> list[str]:
    labels = [t(f"roadmap.col.{col}", locale) for col in columns]
    header = "| " + " | ".join(labels) + " |"
    divider = "| " + " | ".join(":---" for _ in columns) + " |"
    return [header, divider]


def _escape_md_cell(text: str) -> str:
    return text.replace("\r\n", " ").replace("\n", " ").replace("|", "\\|").strip()


def _escape_md_link_cell(text: str) -> str:
    """Escape Markdown table pipe and link bracket characters for `[title](link)` cells."""
    return _escape_md_cell(text).replace("[", "\\[").replace("]", "\\]")


def _format_decision_row(
    entry: DecisionEntry,
    roadmap_path: Path,
    cwd: Path,
) -> str:
    if entry.file_path:
        target = Path(entry.file_path)
        if not target.is_absolute():
            target = cwd / target
        link = _relative_link(roadmap_path, target)
        id_col = f"[`{entry.id}`]({link})"
    else:
        id_col = f"`{entry.id}`"

    ver_col = f"`v{entry.version.lstrip('vV')}`" if entry.version else "-"
    date_col = (entry.created or "")[:10] if entry.created else "-"
    if entry.status == "superseded" and entry.superseded_by:
        status_col = f"`superseded → {entry.superseded_by}`"
    else:
        status_col = f"`{entry.status}`"
    choice_col = _escape_md_cell(entry.choice)
    rejected_col = _escape_md_cell(", ".join(entry.rejected)) if entry.rejected else "-"
    specs_col = ", ".join(f"`{sid}`" for sid in entry.specs) if entry.specs else "-"
    if entry.scope:
        shown_scopes = [f"`{s}`" for s in entry.scope[:2]]
        if len(entry.scope) > 2:
            shown_scopes.append(f"… (+{len(entry.scope) - 2})")
        scope_col = ", ".join(shown_scopes)
    else:
        scope_col = "-"
    return (
        f"| {id_col} | {ver_col} | {date_col} | {status_col} "
        f"| {choice_col} | {rejected_col} | {specs_col} | {scope_col} |"
    )


def _decisions_table_header(locale: str) -> list[str]:
    labels = [
        t("roadmap.col.id", locale),
        t("roadmap.col.version", locale),
        t("roadmap.decisions.col.date", locale),
        t("roadmap.col.status", locale),
        t("roadmap.decisions.col.choice", locale),
        t("roadmap.decisions.col.rejected", locale),
        t("roadmap.decisions.col.specs", locale),
        t("roadmap.decisions.col.scope", locale),
    ]
    header = "| " + " | ".join(labels) + " |"
    divider = "| " + " | ".join(":---" for _ in labels) + " |"
    return [header, divider]


def _render_decisions_section(
    config: ProjectConfig,
    specs: list[SpecRecord],
    cwd: Path,
    roadmap_path: Path,
    locale: str,
) -> list[str]:
    all_decisions = collect_decisions(specs, status="all", config=config, cwd=cwd)
    if not all_decisions:
        return []

    active = [d for d in all_decisions if d.status == "active"]
    retired = [d for d in all_decisions if d.status != "active"]

    lines: list[str] = [f"## {t('roadmap.decisions.heading', locale)}", ""]
    if active:
        lines.extend(_decisions_table_header(locale))
        for entry in active:
            lines.append(_format_decision_row(entry, roadmap_path, cwd))
        lines.append("")

    if retired:
        summary_label = t("roadmap.decisions.retired_summary", locale, count=len(retired))
        lines.append("<details>")
        lines.append(f"<summary>{summary_label}</summary>")
        lines.append("")
        lines.extend(_decisions_table_header(locale))
        for entry in retired:
            lines.append(_format_decision_row(entry, roadmap_path, cwd))
        lines.append("")
        lines.append("</details>")
        lines.append("")

    return lines


def _render_lessons_section(
    config: ProjectConfig,
    cwd: Path,
    roadmap_path: Path,
    locale: str,
) -> list[str]:
    active_lessons, _errors = collect_lessons(config, cwd, status="active")
    if not active_lessons:
        return []
    col_id = t("roadmap.lessons.col.id", locale)
    col_sev = t("roadmap.lessons.col.severity", locale)
    col_title = t("roadmap.lessons.col.title", locale)
    col_src = t("roadmap.lessons.col.source", locale)
    col_scope = t("roadmap.lessons.col.scope", locale)
    lines: list[str] = [
        f"## {t('roadmap.lessons.heading', locale)}",
        "",
        f"| {col_id} | {col_sev} | {col_title} | {col_src} | {col_scope} |",
        "| --- | --- | --- | --- | --- |",
    ]
    for item in active_lessons:
        link = _relative_link(roadmap_path, (cwd / item.file_path).resolve())
        src_col = f"`{item.source_spec}`" if item.source_spec else "-"
        scope_col = ", ".join(f"`{pat}`" for pat in item.scope) if item.scope else "-"
        lines.append(
            f"| `{item.id}` | `{item.severity}` | [{_escape_md_link_cell(item.title)}]({link}) "
            f"| {src_col} | {scope_col} |"
        )
    lines.append("")
    return lines


def _format_external_links_inline(spec: SpecRecord) -> str:
    if not spec.links:
        return ""
    refs = ", ".join(lnk.markdown_link() for lnk in spec.links)
    return f" · {refs}"


def _format_invariant_badge(spec: SpecRecord) -> str:
    return " · live invariant" if spec.invariant else ""


def render_roadmap(
    config: ProjectConfig,
    specs: list[SpecRecord],
    cwd: Path,
    *,
    locale: str | None = None,
) -> str:
    """Render deterministic Markdown for `paths.roadmap_file` grouped by spec kind."""
    active_locale = normalize_locale(locale if locale is not None else config.locale)
    roadmap_path = cwd / config.paths.roadmap_file
    lines: list[str] = [
        "# SPECS-ROADMAP",
        "",
        MANAGED_MARKER,
        "",
    ]
    if any(s.invariant for s in specs):
        lines.append(
            "> _Note: `version` records the historical release when a spec was first shipped; "
            "specs marked `live invariant` remain continuously enforced across future releases._"
        )
        lines.append("")

    stale_map = compute_upstream_invalidation(specs, depth=config.verify.invalidation_depth)
    grouped: dict[str, list[SpecRecord]] = {}
    for spec in specs:
        grouped.setdefault(spec.kind, []).append(spec)

    if not grouped:
        lines.append(f"## {_section_heading('spec', active_locale)}")
        lines.append("")
        lines.extend(
            _table_header(
                ("id", "title", "status", "epic", "version", "tasks", "updated"),
                active_locale,
            )
        )
        lines.append("")
        lines.extend(_render_decisions_section(config, specs, cwd, roadmap_path, active_locale))
        lines.extend(_render_lessons_section(config, cwd, roadmap_path, active_locale))
        return "\n".join(lines)

    ordered_kinds: list[str] = [k for k in _KIND_ORDER if k in grouped]
    for extra_kind in sorted(grouped.keys()):
        if extra_kind not in ordered_kinds:
            ordered_kinds.append(extra_kind)

    has_estimates = any(s.estimate is not None for s in specs)

    for kind in ordered_kinds:
        kind_specs = grouped[kind]
        lines.append(f"## {_section_heading(kind, active_locale)}")
        lines.append("")

        if kind == "epic":
            epic_cols: tuple[str, ...] = (
                ("id", "title", "progress", "points", "status", "version", "updated")
                if has_estimates
                else ("id", "title", "progress", "status", "version", "updated")
            )
            lines.extend(_table_header(epic_cols, active_locale))
            for epic in kind_specs:
                link = _relative_link(roadmap_path, epic.primary_file)
                progress = _epic_progress(epic, specs, config, active_locale)
                version_col = f"`{epic.version}`" if epic.version else "-"
                updated_col = epic.updated or "-"
                if has_estimates:
                    children = [s for s in specs if s.epic_id == epic.id]
                    child_pts = [c.estimate for c in children if c.estimate is not None]
                    if child_pts:
                        pts_col = f"`{sum(child_pts)}`"
                    elif epic.estimate is not None:
                        pts_col = f"`{epic.estimate}`"
                    else:
                        pts_col = "-"
                    lines.append(
                        f"| `{epic.id}` | [{_escape_md_link_cell(epic.title)}]({link}){_format_external_links_inline(epic)}{_format_invariant_badge(epic)} | {progress} | {pts_col} | `{epic.status}` "
                        f"| {version_col} | {updated_col} |"
                    )
                else:
                    lines.append(
                        f"| `{epic.id}` | [{_escape_md_link_cell(epic.title)}]({link}){_format_external_links_inline(epic)}{_format_invariant_badge(epic)} | {progress} | `{epic.status}` "
                        f"| {version_col} | {updated_col} |"
                    )
        elif kind == "spec":
            spec_cols: tuple[str, ...] = (
                ("id", "title", "status", "epic", "points", "version", "tasks", "updated")
                if has_estimates
                else ("id", "title", "status", "epic", "version", "tasks", "updated")
            )
            lines.extend(_table_header(spec_cols, active_locale))
            for spec in kind_specs:
                link = _relative_link(roadmap_path, spec.primary_file)
                epic_col = f"`{spec.epic_id}`" if spec.epic_id else "-"
                version_col = f"`{spec.version}`" if spec.version else "-"
                tasks_col = f"{spec.tasks_done}/{spec.tasks_total}" if spec.tasks_total > 0 else "-"
                updated_col = spec.updated or "-"
                stale_badge = " · ⚠ stale" if spec.id in stale_map else ""
                inv_badge = _format_invariant_badge(spec)
                if has_estimates:
                    pts_col = f"`{spec.estimate}`" if spec.estimate is not None else "-"
                    lines.append(
                        f"| `{spec.id}` | [{_escape_md_link_cell(spec.title)}]({link}){_format_external_links_inline(spec)}{inv_badge}{stale_badge} | `{spec.status}` "
                        f"| {epic_col} | {pts_col} | {version_col} | {tasks_col} | {updated_col} |"
                    )
                else:
                    lines.append(
                        f"| `{spec.id}` | [{_escape_md_link_cell(spec.title)}]({link}){_format_external_links_inline(spec)}{inv_badge}{stale_badge} | `{spec.status}` "
                        f"| {epic_col} | {version_col} | {tasks_col} | {updated_col} |"
                    )
        elif kind in ("bugfix", "hotfix"):
            fix_cols: tuple[str, ...] = (
                ("id", "title", "status", "points", "version", "updated")
                if has_estimates
                else ("id", "title", "status", "version", "updated")
            )
            lines.extend(_table_header(fix_cols, active_locale))
            for item in kind_specs:
                link = _relative_link(roadmap_path, item.primary_file)
                version_col = f"`{item.version}`" if item.version else "-"
                updated_col = item.updated or "-"
                inv_badge = _format_invariant_badge(item)
                if has_estimates:
                    pts_col = f"`{item.estimate}`" if item.estimate is not None else "-"
                    lines.append(
                        f"| `{item.id}` | [{_escape_md_link_cell(item.title)}]({link}){_format_external_links_inline(item)}{inv_badge} | `{item.status}` "
                        f"| {pts_col} | {version_col} | {updated_col} |"
                    )
                else:
                    lines.append(
                        f"| `{item.id}` | [{_escape_md_link_cell(item.title)}]({link}){_format_external_links_inline(item)}{inv_badge} | `{item.status}` "
                        f"| {version_col} | {updated_col} |"
                    )
        else:
            other_cols: tuple[str, ...] = (
                ("id", "title", "status", "points", "updated")
                if has_estimates
                else ("id", "title", "status", "updated")
            )
            lines.extend(_table_header(other_cols, active_locale))
            for item in kind_specs:
                link = _relative_link(roadmap_path, item.primary_file)
                updated_col = item.updated or "-"
                if has_estimates:
                    pts_col = f"`{item.estimate}`" if item.estimate is not None else "-"
                    lines.append(
                        f"| `{item.id}` | [{_escape_md_link_cell(item.title)}]({link}){_format_external_links_inline(item)} | `{item.status}` | {pts_col} | {updated_col} |"
                    )
                else:
                    lines.append(
                        f"| `{item.id}` | [{_escape_md_link_cell(item.title)}]({link}){_format_external_links_inline(item)} | `{item.status}` | {updated_col} |"
                    )

        lines.append("")

    lines.extend(_render_decisions_section(config, specs, cwd, roadmap_path, active_locale))
    lines.extend(_render_lessons_section(config, cwd, roadmap_path, active_locale))
    return "\n".join(lines)


def diff_roadmap(
    config: ProjectConfig,
    cwd: Path,
    *,
    locale: str | None = None,
) -> tuple[bool, str]:
    """Compare rendered roadmap from disk specs against the current roadmap file."""
    specs, _ = discover_specs(config, cwd)
    expected = render_roadmap(config, specs, cwd, locale=locale)
    roadmap_path = cwd / config.paths.roadmap_file

    existing = roadmap_path.read_text(encoding="utf-8") if roadmap_path.is_file() else ""
    if existing == expected:
        return False, ""

    diff_text = "".join(
        difflib.unified_diff(
            existing.splitlines(keepends=True),
            expected.splitlines(keepends=True),
            fromfile=f"a/{config.paths.roadmap_file}",
            tofile=f"b/{config.paths.roadmap_file}",
        )
    )
    return True, diff_text


def sync_roadmap(
    config: ProjectConfig,
    cwd: Path,
    *,
    dry_run: bool = False,
    locale: str | None = None,
) -> tuple[Path, bool, str]:
    """Deterministically write `paths.roadmap_file` from discovered specs."""
    specs, _ = discover_specs(config, cwd)
    expected = render_roadmap(config, specs, cwd, locale=locale)
    roadmap_path = cwd / config.paths.roadmap_file

    existing = roadmap_path.read_text(encoding="utf-8") if roadmap_path.is_file() else ""
    changed = existing != expected
    diff_text = (
        "".join(
            difflib.unified_diff(
                existing.splitlines(keepends=True),
                expected.splitlines(keepends=True),
                fromfile=f"a/{config.paths.roadmap_file}",
                tofile=f"b/{config.paths.roadmap_file}",
            )
        )
        if changed
        else ""
    )

    if changed and not dry_run:
        roadmap_path.parent.mkdir(parents=True, exist_ok=True)
        roadmap_path.write_text(expected, encoding="utf-8", newline="\n")

    return roadmap_path, changed, diff_text
