"""Deterministic spec ID duplicate and ROADMAP.md conflict resolution (`spechatch resolve`)."""

from __future__ import annotations

import re
from collections import defaultdict
from pathlib import Path

from pydantic import BaseModel, Field

from spechatch.config import ProjectConfig
from spechatch.roadmap import sync_roadmap
from spechatch.specs import (
    SpecRecord,
    allocate_next_id,
    discover_specs,
    rewrite_spec_id_on_disk,
    slugify,
)

_CONFLICT_MARKER_RE = re.compile(r"^(?:<{7} |={7}$|>{7} )", re.MULTILINE)


class DuplicateRenumberAction(BaseModel):
    """Single duplicate-ID renumbering action performed (or planned in dry-run)."""

    old_id: str
    new_id: str
    old_path: str
    new_path: str
    kept_path: str


class ResolveReport(BaseModel):
    """Structured result of `spechatch resolve`."""

    renumbered: list[DuplicateRenumberAction] = Field(default_factory=list)
    roadmap_resolved: bool = False
    roadmap_had_conflicts: bool = False
    prose_conflicts: list[str] = Field(default_factory=list)
    dry_run: bool = False
    clean: bool = True
    passed: bool = True


def has_git_conflict_markers(text: str) -> bool:
    """Return True if `text` contains standard Git conflict markers at column 0."""
    return bool(_CONFLICT_MARKER_RE.search(text))


def _rel_posix(path: Path, cwd: Path) -> str:
    try:
        return path.resolve().relative_to(cwd.resolve()).as_posix()
    except ValueError:
        return path.as_posix()


def _find_prose_conflicts(config: ProjectConfig, cwd: Path) -> list[str]:
    specs_root = (cwd / config.paths.specs_dir).resolve()
    roadmap_resolved = (cwd / config.paths.roadmap_file).resolve()
    if not specs_root.is_dir():
        return []

    conflicts: list[str] = []
    for md_file in sorted(specs_root.rglob("*.md")):
        if not md_file.is_file():
            continue
        if md_file.resolve() == roadmap_resolved:
            continue
        try:
            text = md_file.read_text(encoding="utf-8")
        except (OSError, UnicodeDecodeError):
            continue
        if has_git_conflict_markers(text):
            conflicts.append(_rel_posix(md_file, cwd))
    return conflicts


def _select_keeper(
    group: list[SpecRecord],
    cwd: Path,
    keep_resolved: set[Path],
) -> SpecRecord:
    if keep_resolved:
        for rec in group:
            if rec.path.resolve() in keep_resolved or rec.primary_file.resolve() in keep_resolved:
                return rec
    return min(
        group,
        key=lambda r: (r.created or "9999-99-99 99:99", _rel_posix(r.path, cwd)),
    )


def _planned_new_path(spec: SpecRecord, new_id: str) -> Path:
    new_stem = f"{new_id}-{slugify(spec.title)}"
    if spec.path.is_dir():
        return spec.path.parent / new_stem
    return spec.path.parent / f"{new_stem}.md"


def resolve_conflicts(
    config: ProjectConfig,
    cwd: Path,
    *,
    keep_paths: list[str] | None = None,
    dry_run: bool = False,
    locale: str | None = None,
) -> ResolveReport:
    """Resolve duplicate spec IDs and conflicted/drifted ROADMAP.md deterministically.

    Never mutates spec Markdown files containing prose Git conflict markers; reports them
    in `prose_conflicts` and sets `passed=False`.
    """
    resolved_cwd = cwd.resolve()
    keep_resolved: set[Path] = set()
    for raw in keep_paths or []:
        p = Path(raw)
        keep_resolved.add(p.resolve() if p.is_absolute() else (resolved_cwd / p).resolve())

    prose_conflicts = _find_prose_conflicts(config, resolved_cwd)
    specs, _ = discover_specs(config, resolved_cwd)

    by_id: dict[str, list[SpecRecord]] = defaultdict(list)
    for rec in specs:
        by_id[rec.id].append(rec)

    working_specs = list(specs)
    actions: list[DuplicateRenumberAction] = []

    for spec_id in sorted(by_id.keys()):
        group = by_id[spec_id]
        if len(group) <= 1:
            continue
        keeper = _select_keeper(group, resolved_cwd, keep_resolved)
        kept_rel = _rel_posix(keeper.path, resolved_cwd)
        duplicates = [r for r in group if r.primary_file.resolve() != keeper.primary_file.resolve()]
        duplicates.sort(
            key=lambda r: (r.created or "9999-99-99 99:99", _rel_posix(r.path, resolved_cwd))
        )

        for dup in duplicates:
            new_id = allocate_next_id(config, dup.kind, working_specs)
            old_rel = _rel_posix(dup.path, resolved_cwd)
            if dry_run:
                planned_path = _planned_new_path(dup, new_id)
                new_rel = _rel_posix(planned_path, resolved_cwd)
                working_specs.append(dup.model_copy(update={"id": new_id, "path": planned_path}))
            else:
                # Pass all_specs=[] so existing refs to the *kept* spec ID are preserved.
                updated_rec, new_path = rewrite_spec_id_on_disk(dup, new_id, all_specs=[])
                new_rel = _rel_posix(new_path, resolved_cwd)
                working_specs = [
                    r
                    for r in working_specs
                    if r.primary_file.resolve() != dup.primary_file.resolve()
                ]
                working_specs.append(updated_rec)

            actions.append(
                DuplicateRenumberAction(
                    old_id=spec_id,
                    new_id=new_id,
                    old_path=old_rel,
                    new_path=new_rel,
                    kept_path=kept_rel,
                )
            )

    roadmap_path = resolved_cwd / config.paths.roadmap_file
    roadmap_had_conflicts = False
    if roadmap_path.is_file():
        try:
            roadmap_had_conflicts = has_git_conflict_markers(
                roadmap_path.read_text(encoding="utf-8")
            )
        except (OSError, UnicodeDecodeError):
            roadmap_had_conflicts = False

    _, roadmap_changed, _ = sync_roadmap(
        config,
        resolved_cwd,
        dry_run=dry_run,
        locale=locale,
    )
    roadmap_resolved = bool(roadmap_had_conflicts or roadmap_changed or actions)
    clean = not actions and not roadmap_resolved and not prose_conflicts
    passed = len(prose_conflicts) == 0

    return ResolveReport(
        renumbered=actions,
        roadmap_resolved=roadmap_resolved,
        roadmap_had_conflicts=roadmap_had_conflicts,
        prose_conflicts=prose_conflicts,
        dry_run=dry_run,
        clean=clean,
        passed=passed,
    )
