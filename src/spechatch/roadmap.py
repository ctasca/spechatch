"""Deterministic SPECS-ROADMAP.md renderer and drift detector."""

from __future__ import annotations

import difflib
import os
from pathlib import Path

from spechatch.agents import MANAGED_MARKER
from spechatch.config import ProjectConfig
from spechatch.specs import SpecRecord, discover_specs

_KIND_HEADINGS: dict[str, str] = {
    "epic": "Epics",
    "spec": "Specs",
    "bugfix": "Bugfixes",
    "hotfix": "Hotfixes",
    "brainstorm": "Brainstorms",
    "nice-to-have": "Nice-to-Have",
    "code-review": "Code Reviews",
}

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
) -> str:
    children = [s for s in all_specs if s.epic_id == epic.id]
    if not children:
        return "0/0 done"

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
    return f"{done_count}/{active_total} done"


def _section_heading(kind: str) -> str:
    if kind in _KIND_HEADINGS:
        return _KIND_HEADINGS[kind]
    return kind.replace("-", " ").replace("_", " ").title()


def render_roadmap(
    config: ProjectConfig,
    specs: list[SpecRecord],
    cwd: Path,
) -> str:
    """Render deterministic Markdown for `paths.roadmap_file` grouped by spec kind."""
    roadmap_path = cwd / config.paths.roadmap_file
    lines: list[str] = [
        "# SPECS-ROADMAP",
        "",
        MANAGED_MARKER,
        "",
    ]

    grouped: dict[str, list[SpecRecord]] = {}
    for spec in specs:
        grouped.setdefault(spec.kind, []).append(spec)

    if not grouped:
        lines.extend(
            [
                "## Specs",
                "",
                "| ID | Title | Status | Epic | Version | Tasks | Updated |",
                "| :--- | :--- | :--- | :--- | :--- | :--- | :--- |",
                "",
            ]
        )
        return "\n".join(lines)

    ordered_kinds: list[str] = [k for k in _KIND_ORDER if k in grouped]
    for extra_kind in sorted(grouped.keys()):
        if extra_kind not in ordered_kinds:
            ordered_kinds.append(extra_kind)

    for kind in ordered_kinds:
        kind_specs = grouped[kind]
        lines.append(f"## {_section_heading(kind)}")
        lines.append("")

        if kind == "epic":
            lines.extend(
                [
                    "| ID | Title | Progress | Status | Version | Updated |",
                    "| :--- | :--- | :--- | :--- | :--- | :--- |",
                ]
            )
            for epic in kind_specs:
                link = _relative_link(roadmap_path, epic.primary_file)
                progress = _epic_progress(epic, specs, config)
                version_col = f"`{epic.version}`" if epic.version else "-"
                updated_col = epic.updated or "-"
                lines.append(
                    f"| `{epic.id}` | [{epic.title}]({link}) | {progress} | `{epic.status}` "
                    f"| {version_col} | {updated_col} |"
                )
        elif kind == "spec":
            lines.extend(
                [
                    "| ID | Title | Status | Epic | Version | Tasks | Updated |",
                    "| :--- | :--- | :--- | :--- | :--- | :--- | :--- |",
                ]
            )
            for spec in kind_specs:
                link = _relative_link(roadmap_path, spec.primary_file)
                epic_col = f"`{spec.epic_id}`" if spec.epic_id else "-"
                version_col = f"`{spec.version}`" if spec.version else "-"
                tasks_col = f"{spec.tasks_done}/{spec.tasks_total}" if spec.tasks_total > 0 else "-"
                updated_col = spec.updated or "-"
                lines.append(
                    f"| `{spec.id}` | [{spec.title}]({link}) | `{spec.status}` "
                    f"| {epic_col} | {version_col} | {tasks_col} | {updated_col} |"
                )
        elif kind in ("bugfix", "hotfix"):
            lines.extend(
                [
                    "| ID | Title | Status | Version | Updated |",
                    "| :--- | :--- | :--- | :--- | :--- |",
                ]
            )
            for item in kind_specs:
                link = _relative_link(roadmap_path, item.primary_file)
                version_col = f"`{item.version}`" if item.version else "-"
                updated_col = item.updated or "-"
                lines.append(
                    f"| `{item.id}` | [{item.title}]({link}) | `{item.status}` "
                    f"| {version_col} | {updated_col} |"
                )
        else:
            lines.extend(
                [
                    "| ID | Title | Status | Updated |",
                    "| :--- | :--- | :--- | :--- |",
                ]
            )
            for item in kind_specs:
                link = _relative_link(roadmap_path, item.primary_file)
                updated_col = item.updated or "-"
                lines.append(
                    f"| `{item.id}` | [{item.title}]({link}) | `{item.status}` | {updated_col} |"
                )

        lines.append("")

    return "\n".join(lines)


def diff_roadmap(config: ProjectConfig, cwd: Path) -> tuple[bool, str]:
    """Compare rendered roadmap from disk specs against the current roadmap file."""
    specs, _ = discover_specs(config, cwd)
    expected = render_roadmap(config, specs, cwd)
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
) -> tuple[Path, bool, str]:
    """Deterministically write `paths.roadmap_file` from discovered specs."""
    specs, _ = discover_specs(config, cwd)
    expected = render_roadmap(config, specs, cwd)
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
        roadmap_path.write_text(expected, encoding="utf-8")

    return roadmap_path, changed, diff_text
