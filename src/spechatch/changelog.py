"""Deterministic Keep a Changelog generator from spechatch spec frontmatter."""

from __future__ import annotations

import os
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from spechatch.agents import MANAGED_MARKER
from spechatch.config import ProjectConfig
from spechatch.specs import SpecRecord, discover_specs

_SEMVER_RE = re.compile(
    r"^v?(?P<major>0|[1-9]\d*)\.(?P<minor>0|[1-9]\d*)\.(?P<patch>0|[1-9]\d*)"
    r"(?:-(?P<pre>[0-9A-Za-z.-]+))?(?:\+[0-9A-Za-z.-]+)?$"
)
_DATE_RE = re.compile(r"^(\d{4}-\d{2}-\d{2})")

_FEATURE_KINDS: frozenset[str] = frozenset({"spec", "epic"})
_FIX_KINDS: frozenset[str] = frozenset({"bugfix", "hotfix"})


class ChangelogError(Exception):
    """Raised when changelog generation fails (e.g. requested version not found)."""


@dataclass(frozen=True)
class ChangelogEntry:
    """Single spec entry in a changelog release."""

    spec_id: str
    kind: str
    title: str
    status: str
    section: str
    link: str
    date: str | None = None
    epic_id: str | None = None
    epic_link: str | None = None
    links: tuple[tuple[str, str], ...] = field(default_factory=tuple)

    def to_dict(self) -> dict[str, Any]:
        return {
            "spec_id": self.spec_id,
            "kind": self.kind,
            "title": self.title,
            "status": self.status,
            "section": self.section,
            "link": self.link,
            "date": self.date,
            "epic_id": self.epic_id,
            "epic_link": self.epic_link,
            "links": [{"ref": ref, "url": url} for ref, url in self.links],
        }


@dataclass(frozen=True)
class ChangelogRelease:
    """Grouped changelog entries for a single SemVer release."""

    version: str
    date: str | None
    entries: tuple[ChangelogEntry, ...] = field(default_factory=tuple)

    def to_dict(self) -> dict[str, Any]:
        return {
            "version": self.version,
            "date": self.date,
            "entries": [e.to_dict() for e in self.entries],
        }


@dataclass(frozen=True)
class ChangelogReport:
    """Structured changelog across all (or filtered) releases plus optional unreleased items."""

    project: str
    versions: tuple[ChangelogRelease, ...] = field(default_factory=tuple)
    unreleased: tuple[ChangelogEntry, ...] = field(default_factory=tuple)

    def to_dict(self) -> dict[str, Any]:
        return {
            "project": self.project,
            "versions": [r.to_dict() for r in self.versions],
            "unreleased": [e.to_dict() for e in self.unreleased],
        }


def _normalize_version(raw: str) -> str:
    cleaned = raw.strip()
    if cleaned.startswith(("v", "V")) and len(cleaned) > 1 and cleaned[1].isdigit():
        return cleaned[1:]
    return cleaned


def parse_semver_key(version: str) -> tuple[int, int, int, int, int, str]:
    """Return a sort key that orders valid SemVer descending when reversed.

    Stable releases sort higher than pre-releases of the same `(major, minor, patch)`.
    Non-SemVer strings sort after valid SemVer strings by lexical order.
    """
    match = _SEMVER_RE.match(version.strip())
    if not match:
        return (0, 0, 0, 0, 0, version.strip())
    major = int(match.group("major"))
    minor = int(match.group("minor"))
    patch = int(match.group("patch"))
    pre = match.group("pre")
    is_stable = 1 if pre is None else 0
    return (1, major, minor, patch, is_stable, pre or "")


def _extract_date(spec: SpecRecord) -> str | None:
    for candidate in (spec.updated, spec.created):
        if not candidate:
            continue
        match = _DATE_RE.match(candidate.strip())
        if match:
            return match.group(1)
    return None


def _section_for_kind(kind: str) -> str:
    if kind in _FEATURE_KINDS:
        return "Features"
    if kind in _FIX_KINDS:
        return "Bug Fixes"
    return "Other"


def _relative_link(base_dir: Path, target_file: Path) -> str:
    rel = os.path.relpath(target_file.resolve(), base_dir.resolve())
    return Path(rel).as_posix()


def _status_category(config: ProjectConfig, status: str) -> str:
    defn = config.statuses.definitions.get(status)
    return defn.category if defn is not None else "open"


def build_changelog(
    config: ProjectConfig,
    cwd: Path,
    *,
    version: str | None = None,
    include_unreleased: bool = False,
    base_dir: Path | None = None,
) -> ChangelogReport:
    """Build a deterministic `ChangelogReport` from specs discovered on disk."""
    specs, _ = discover_specs(config, cwd)
    link_base = (base_dir or cwd).resolve()
    epic_links: dict[str, str] = {
        spec.id: _relative_link(link_base, spec.primary_file)
        for spec in specs
        if spec.kind == "epic"
    }

    by_version: dict[str, list[ChangelogEntry]] = {}
    unreleased_entries: list[ChangelogEntry] = []

    for spec in specs:
        category = _status_category(config, spec.status)
        if category == "closed":
            continue

        parent_epic_id = spec.epic_id if spec.epic_id and spec.epic_id != spec.id else None
        entry = ChangelogEntry(
            spec_id=spec.id,
            kind=spec.kind,
            title=spec.title,
            status=spec.status,
            section=_section_for_kind(spec.kind),
            link=_relative_link(link_base, spec.primary_file),
            date=_extract_date(spec),
            epic_id=parent_epic_id,
            epic_link=epic_links.get(parent_epic_id) if parent_epic_id else None,
            links=tuple((lnk.ref, lnk.url) for lnk in spec.links),
        )

        if category == "complete" and spec.version and spec.version.strip():
            ver = _normalize_version(spec.version)
            by_version.setdefault(ver, []).append(entry)
        elif include_unreleased and category != "complete":
            unreleased_entries.append(entry)

    section_rank = {"Features": 0, "Bug Fixes": 1, "Other": 2}

    if version is not None:
        target_ver = _normalize_version(version)
        if target_ver not in by_version:
            raise ChangelogError(f"No completed specs found for version '{target_ver}'.")
        selected_versions = [target_ver]
    else:
        selected_versions = sorted(by_version.keys(), key=parse_semver_key, reverse=True)

    releases: list[ChangelogRelease] = []
    for ver in selected_versions:
        entries = sorted(
            by_version[ver],
            key=lambda e: (section_rank.get(e.section, 99), e.spec_id),
        )
        dates = [e.date for e in entries if e.date]
        release_date = max(dates) if dates else None
        releases.append(
            ChangelogRelease(
                version=ver,
                date=release_date,
                entries=tuple(entries),
            )
        )

    unreleased_sorted = tuple(
        sorted(
            unreleased_entries,
            key=lambda e: (section_rank.get(e.section, 99), e.spec_id),
        )
    )

    return ChangelogReport(
        project=config.project,
        versions=tuple(releases),
        unreleased=unreleased_sorted if version is None else (),
    )


def _render_entries(entries: tuple[ChangelogEntry, ...]) -> list[str]:
    lines: list[str] = []
    for section in ("Features", "Bug Fixes", "Other"):
        group = [e for e in entries if e.section == section]
        if not group:
            continue
        lines.append(f"### {section}")
        lines.append("")
        for entry in group:
            if entry.epic_id and entry.epic_link:
                epic_badge = f" ([{entry.epic_id}]({entry.epic_link}))"
            elif entry.epic_id:
                epic_badge = f" ({entry.epic_id})"
            else:
                epic_badge = ""
            ext_suffix = (
                " · " + ", ".join(f"[{ref}]({url})" for ref, url in entry.links)
                if entry.links
                else ""
            )
            lines.append(
                f"- **{entry.spec_id}**{epic_badge}: {entry.title} ([{entry.spec_id}]({entry.link})){ext_suffix}"
            )
        lines.append("")
    return lines


def render_changelog_markdown(
    report: ChangelogReport,
    *,
    single_version: bool = False,
) -> str:
    """Render a `ChangelogReport` as Keep a Changelog Markdown."""
    lines: list[str] = []
    if not single_version:
        lines.extend(
            [
                "# Changelog",
                "",
                MANAGED_MARKER,
                "",
                f"All notable changes to **{report.project}** are documented in this file "
                "(generated from `spechatch` specifications).",
                "",
            ]
        )

    if report.unreleased:
        lines.append("## [Unreleased]")
        lines.append("")
        lines.extend(_render_entries(report.unreleased))

    for release in report.versions:
        heading = f"## [{release.version}]"
        if release.date:
            heading = f"{heading} - {release.date}"
        lines.append(heading)
        lines.append("")
        lines.extend(_render_entries(release.entries))

    if not report.versions and not report.unreleased:
        lines.append("_No completed versioned specs found._")
        lines.append("")

    return "\n".join(lines).rstrip() + "\n"


def write_changelog(output_path: Path, content: str) -> None:
    """Write changelog Markdown to `output_path` using UTF-8 and LF line endings."""
    output_path.parent.mkdir(parents=True, exist_ok=True)
    with output_path.open("w", encoding="utf-8", newline="\n") as fh:
        fh.write(content)


@dataclass(frozen=True)
class ChangelogSyncResult:
    """Outcome of synchronizing the project's configured changelog file."""

    path: Path
    changed: bool
    release_count: int
    dry_run: bool


def sync_changelog(
    config: ProjectConfig,
    cwd: Path,
    *,
    dry_run: bool = False,
) -> ChangelogSyncResult:
    """Deterministically regenerate `paths.changelog_file` from completed specs (000148).

    Normalizes CRLF line endings during comparison so Windows Git checkouts never
    trigger false diffs. Writes only when content changed and `dry_run` is False.
    """
    target_path = cwd / config.paths.changelog_file
    report = build_changelog(config, cwd, base_dir=target_path.parent)
    expected = render_changelog_markdown(report)
    expected_norm = expected.replace("\r\n", "\n")

    existing_norm: str | None = None
    if target_path.is_file():
        try:
            existing_norm = target_path.read_text(encoding="utf-8").replace("\r\n", "\n")
        except OSError:
            existing_norm = None

    changed = existing_norm != expected_norm
    if changed and not dry_run:
        write_changelog(target_path, expected)

    return ChangelogSyncResult(
        path=target_path,
        changed=changed,
        release_count=len(report.versions),
        dry_run=dry_run,
    )
