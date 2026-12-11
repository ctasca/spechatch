"""First-class architectural decision memory: standalone registry & inline spec frontmatter."""

from __future__ import annotations

import fnmatch
import os
import re
from datetime import datetime
from pathlib import Path
from typing import TYPE_CHECKING, Any, Literal

import yaml
from pydantic import BaseModel, Field, ValidationError, field_validator

from spechatch.templates import DecisionTemplateContext, render_decision_document
from spechatch.versioning import VersionError, detect_project_version

if TYPE_CHECKING:
    from spechatch.config import ProjectConfig
    from spechatch.specs import SpecRecord

DecisionStatus = Literal["active", "superseded", "deprecated"]
DecisionSource = Literal["standalone", "inline"]

_FRONTMATTER_RE = re.compile(r"\A---[ \t]*\n(.*?)\n---[ \t]*(?:\n|\Z)", re.DOTALL)
_SLUG_NON_ALNUM_RE = re.compile(r"[^a-z0-9]+")
_SKIP_DIRS: frozenset[str] = frozenset(
    {
        ".git",
        ".venv",
        "venv",
        "node_modules",
        "__pycache__",
        ".mypy_cache",
        ".ruff_cache",
        ".pytest_cache",
        "dist",
        "build",
    }
)


class DecisionError(Exception):
    """Raised on invalid architectural decision operations."""


class DecisionRecord(BaseModel):
    """Structured architectural decision stored in standalone files or spec frontmatter."""

    id: str
    status: DecisionStatus = "active"
    choice: str
    rejected: list[str] = Field(default_factory=list)
    reason: str
    scope: list[str] = Field(default_factory=list)
    specs: list[str] = Field(default_factory=list)
    version: str | None = None
    created: str | None = None
    updated: str | None = None
    authors: list[str] = Field(default_factory=list)
    superseded_by: str | None = None

    @field_validator("id", "choice", "reason", mode="before")
    @classmethod
    def _strip_required_str(cls, value: Any) -> str:
        if value is None:
            raise ValueError("must be a non-empty string")
        text = str(value).strip()
        if not text:
            raise ValueError("must be a non-empty string")
        return text

    @field_validator("rejected", "scope", "specs", "authors", mode="before")
    @classmethod
    def _normalize_str_list(cls, value: Any) -> list[str]:
        if value is None:
            return []
        if isinstance(value, str):
            cleaned = value.strip()
            return [cleaned] if cleaned else []
        if isinstance(value, list):
            return [str(item).strip() for item in value if str(item).strip()]
        raise ValueError("must be a string or list of strings")

    @field_validator("version", "created", "updated", "superseded_by", mode="before")
    @classmethod
    def _normalize_optional_str(cls, value: Any) -> str | None:
        if value is None:
            return None
        cleaned = str(value).strip()
        return cleaned or None


class DecisionEntry(BaseModel):
    """Normalized decision view unified across standalone files and inline spec frontmatter."""

    id: str
    source: DecisionSource = "inline"
    file_path: str | None = None
    spec_id: str | None = None
    spec_title: str = ""
    specs: list[str] = Field(default_factory=list)
    status: DecisionStatus
    choice: str
    rejected: list[str] = Field(default_factory=list)
    reason: str
    scope: list[str] = Field(default_factory=list)
    version: str | None = None
    created: str | None = None
    updated: str | None = None
    authors: list[str] = Field(default_factory=list)
    superseded_by: str | None = None
    body: str = ""
    matches_spec_scope: bool | None = None


def _normalize_rel(path_str: str) -> str:
    return path_str.replace("\\", "/").lstrip("./")


def _slugify(text: str, *, max_len: int = 48) -> str:
    slug = _SLUG_NON_ALNUM_RE.sub("-", text.lower()).strip("-")
    if not slug:
        return "decision"
    return slug[:max_len].rstrip("-") or "decision"


def _now_timestamp() -> str:
    return datetime.now().strftime("%Y-%m-%d %H:%M")


def scope_matches_path(scope_patterns: list[str], path_str: str, *, match_empty: bool) -> bool:
    """Return True if `path_str` matches any glob in `scope_patterns` (or project-wide when empty)."""
    if not scope_patterns:
        return match_empty
    norm_path = _normalize_rel(path_str)
    for raw_pat in scope_patterns:
        pat = _normalize_rel(raw_pat)
        if not pat:
            continue
        if norm_path == pat or fnmatch.fnmatch(norm_path, pat):
            return True
        if pat.endswith("/**"):
            prefix = pat[:-3].rstrip("/")
            if norm_path == prefix or norm_path.startswith(prefix + "/"):
                return True
    return False


def find_matching_repo_files(scope_patterns: list[str], cwd: Path) -> list[str]:
    """Return sorted relative POSIX paths in `cwd` matching any pattern in `scope_patterns`."""
    if not scope_patterns or not cwd.is_dir():
        return []
    matched: list[str] = []
    for root, dirs, files in os.walk(cwd):
        dirs[:] = sorted(d for d in dirs if d not in _SKIP_DIRS)
        rel_root = Path(root).relative_to(cwd)
        for fname in sorted(files):
            rel = (rel_root / fname).as_posix()
            if scope_matches_path(scope_patterns, rel, match_empty=False):
                matched.append(rel)
    return matched


def _resolve_counter_tuple(config: ProjectConfig | None) -> tuple[str, int, int, int]:
    if config is None:
        return ("DEC-", 1, 4, 1)
    return config.resolve_decision_counter()


def format_decision_id(number: int, config: ProjectConfig | None = None) -> str:
    """Format a numeric counter value using `counters.decision` (default `DEC-0001`)."""
    prefix, _, pad, _ = _resolve_counter_tuple(config)
    return f"{prefix}{number:0{pad}d}"


def validate_decision_id_format(dec_id: str, config: ProjectConfig | None = None) -> str | None:
    """Return an actionable error message if `dec_id` does not match `counters.decision`, else None."""
    prefix, start, pad, _ = _resolve_counter_tuple(config)
    example = f"{prefix}{start:0{pad}d}"
    if not dec_id.startswith(prefix):
        return (
            f"Decision ID '{dec_id}' does not match configured format '{example}' "
            f"(expected prefix '{prefix}' and {pad}-digit zero-padded number)."
        )
    suffix = dec_id[len(prefix) :]
    if not suffix.isdigit():
        return (
            f"Decision ID '{dec_id}' does not match configured format '{example}' "
            f"(expected {pad}-digit number after '{prefix}')."
        )
    if len(suffix) < pad or (len(suffix) > pad and suffix.startswith("0")):
        return (
            f"Decision ID '{dec_id}' has wrong padding for configured format '{example}' "
            f"(expected {pad} digits; fix ID to '{prefix}{int(suffix):0{pad}d}')."
        )
    return None


def _extract_counter_number(dec_id: str, prefix: str) -> int | None:
    if not dec_id.startswith(prefix):
        return None
    suffix = dec_id[len(prefix) :]
    if suffix.isdigit():
        return int(suffix)
    return None


def parse_decisions_from_frontmatter(raw: Any) -> tuple[list[DecisionRecord], list[str]]:
    """Parse optional `decisions:` frontmatter list into validated `DecisionRecord` objects."""
    if raw is None:
        return [], []
    if not isinstance(raw, list):
        return [], ["frontmatter 'decisions' must be a list of decision objects"]

    records: list[DecisionRecord] = []
    errors: list[str] = []
    for idx, item in enumerate(raw, start=1):
        if not isinstance(item, dict):
            errors.append(f"decisions[{idx}]: expected a mapping object")
            continue
        try:
            records.append(DecisionRecord.model_validate(item))
        except ValidationError as exc:
            first_err = exc.errors()[0]
            loc = ".".join(str(p) for p in first_err.get("loc", ()))
            msg = first_err.get("msg", str(exc))
            errors.append(f"decisions[{idx}]{('.' + loc) if loc else ''}: {msg}")
    return records, errors


def _decisions_dir(config: ProjectConfig, cwd: Path) -> Path:
    rel = Path(config.resolved_decisions_dir())
    return rel if rel.is_absolute() else cwd / rel


def discover_standalone_decisions(
    config: ProjectConfig,
    cwd: Path,
    specs_by_id: dict[str, SpecRecord] | None = None,
) -> tuple[list[DecisionEntry], list[tuple[str, str, str, str | None]]]:
    """Discover standalone decision Markdown files from `paths.decisions_dir`."""
    ddir = _decisions_dir(config, cwd)
    if not ddir.is_dir():
        return [], []

    entries: list[DecisionEntry] = []
    parse_errors: list[tuple[str, str, str, str | None]] = []
    spec_map = specs_by_id or {}

    for path in sorted(ddir.glob("*.md")):
        if path.name.lower() == "readme.md":
            continue
        rel_path = path.relative_to(cwd).as_posix() if path.is_relative_to(cwd) else str(path)
        try:
            text = path.read_text(encoding="utf-8")
        except OSError as exc:
            parse_errors.append(
                ("decision_parse_error", f"Failed to read '{rel_path}': {exc}", path.stem, rel_path)
            )
            continue

        match = _FRONTMATTER_RE.match(text)
        if not match:
            parse_errors.append(
                (
                    "decision_parse_error",
                    f"Decision file '{rel_path}' is missing YAML frontmatter.",
                    path.stem,
                    rel_path,
                )
            )
            continue

        try:
            fm = yaml.safe_load(match.group(1))
        except yaml.YAMLError as exc:
            parse_errors.append(
                (
                    "decision_parse_error",
                    f"Decision file '{rel_path}' has invalid YAML frontmatter: {exc}",
                    path.stem,
                    rel_path,
                )
            )
            continue

        if not isinstance(fm, dict):
            parse_errors.append(
                (
                    "decision_parse_error",
                    f"Decision file '{rel_path}' frontmatter must be a YAML mapping.",
                    path.stem,
                    rel_path,
                )
            )
            continue

        try:
            record = DecisionRecord.model_validate(fm)
        except ValidationError as exc:
            first_err = exc.errors()[0]
            loc = ".".join(str(p) for p in first_err.get("loc", ()))
            msg = first_err.get("msg", str(exc))
            parse_errors.append(
                (
                    "decision_parse_error",
                    f"Decision file '{rel_path}' invalid field '{loc}': {msg}",
                    path.stem,
                    rel_path,
                )
            )
            continue

        linked_specs = list(record.specs)
        primary_spec_id = linked_specs[0] if linked_specs else None
        primary_spec_title = (
            spec_map[primary_spec_id].title
            if primary_spec_id and primary_spec_id in spec_map
            else ""
        )
        body = text[match.end() :].strip()

        entries.append(
            DecisionEntry(
                id=record.id,
                source="standalone",
                file_path=rel_path,
                spec_id=primary_spec_id,
                spec_title=primary_spec_title,
                specs=linked_specs,
                status=record.status,
                choice=record.choice,
                rejected=list(record.rejected),
                reason=record.reason,
                scope=list(record.scope),
                version=record.version,
                created=record.created,
                updated=record.updated,
                authors=list(record.authors),
                superseded_by=record.superseded_by,
                body=body,
            )
        )

    return entries, parse_errors


def next_decision_id(
    specs: list[SpecRecord],
    *,
    config: ProjectConfig | None = None,
    cwd: Path | None = None,
) -> str:
    """Allocate the next monotonic decision ID across standalone files and inline specs."""
    prefix, start, pad, step = _resolve_counter_tuple(config)
    highest: int | None = None

    for spec in specs:
        for dec in spec.decisions:
            num = _extract_counter_number(dec.id, prefix)
            if num is not None:
                highest = num if highest is None else max(highest, num)

    if config is not None and cwd is not None:
        standalone, _ = discover_standalone_decisions(config, cwd)
        for entry in standalone:
            num = _extract_counter_number(entry.id, prefix)
            if num is not None:
                highest = num if highest is None else max(highest, num)

    next_num = start if highest is None else highest + step
    return f"{prefix}{next_num:0{pad}d}"


def collect_decisions(
    specs: list[SpecRecord],
    *,
    status: str = "active",
    scope_file: str | None = None,
    spec_id: str | None = None,
    target_spec_files: list[str] | None = None,
    config: ProjectConfig | None = None,
    cwd: Path | None = None,
) -> list[DecisionEntry]:
    """Collect and filter architectural decisions across standalone files and discovered specs."""
    normalized_status = status.strip().lower()
    if normalized_status not in ("active", "superseded", "deprecated", "all"):
        raise DecisionError(
            f"Invalid decision status '{status}'. Expected one of: active, superseded, deprecated, all."
        )

    specs_by_id = {s.id: s for s in specs}
    raw_entries: list[DecisionEntry] = []

    if config is not None and cwd is not None:
        standalone, _ = discover_standalone_decisions(config, cwd, specs_by_id)
        raw_entries.extend(standalone)

    for spec in specs:
        rel_file = (
            spec.primary_file.relative_to(cwd).as_posix()
            if cwd is not None and spec.primary_file.is_relative_to(cwd)
            else str(spec.primary_file)
        )
        for dec in spec.decisions:
            linked = list(dict.fromkeys([spec.id, *dec.specs]))
            raw_entries.append(
                DecisionEntry(
                    id=dec.id,
                    source="inline",
                    file_path=rel_file,
                    spec_id=spec.id,
                    spec_title=spec.title,
                    specs=linked,
                    status=dec.status,
                    choice=dec.choice,
                    rejected=list(dec.rejected),
                    reason=dec.reason,
                    scope=list(dec.scope),
                    version=dec.version or spec.version,
                    created=dec.created or spec.created,
                    updated=dec.updated or spec.updated,
                    authors=list(dec.authors or spec.authors),
                    superseded_by=dec.superseded_by,
                )
            )

    entries: list[DecisionEntry] = []
    for entry in raw_entries:
        if spec_id is not None and spec_id not in entry.specs and entry.spec_id != spec_id:
            continue
        if normalized_status != "all" and entry.status != normalized_status:
            continue
        if scope_file is not None and not scope_matches_path(
            entry.scope, scope_file, match_empty=True
        ):
            continue

        matches_target: bool | None = None
        if target_spec_files is not None:
            if not entry.scope:
                matches_target = True
            else:
                matches_target = any(
                    scope_matches_path(entry.scope, f, match_empty=False) for f in target_spec_files
                )

        entries.append(entry.model_copy(update={"matches_spec_scope": matches_target}))

    if target_spec_files is not None:
        entries.sort(key=lambda e: (not bool(e.matches_spec_scope), e.id.lower()))
    else:
        entries.sort(key=lambda e: e.id.lower())
    return entries


def get_decision_by_id(
    decision_id: str,
    specs: list[SpecRecord],
    *,
    config: ProjectConfig | None = None,
    cwd: Path | None = None,
) -> DecisionEntry | None:
    """Lookup a single decision by ID across standalone files and inline spec frontmatter."""
    target_id = decision_id.strip()
    all_entries = collect_decisions(specs, status="all", config=config, cwd=cwd)
    return next((e for e in all_entries if e.id == target_id), None)


def validate_decisions_integrity(
    specs: list[SpecRecord],
    *,
    config: ProjectConfig | None = None,
    cwd: Path | None = None,
) -> list[tuple[str, str, str, str | None]]:
    """Validate decision IDs, uniqueness, spec links, and `superseded_by` acyclicity.

    Returns error tuples of `(code, message, owner_id, path)`.
    """
    issues: list[tuple[str, str, str, str | None]] = []
    specs_by_id = {s.id: s for s in specs}

    entries: list[DecisionEntry] = []
    if config is not None and cwd is not None:
        standalone, parse_errors = discover_standalone_decisions(config, cwd, specs_by_id)
        issues.extend(parse_errors)
        entries.extend(standalone)

    for spec in specs:
        for dec in spec.decisions:
            entries.append(
                DecisionEntry(
                    id=dec.id,
                    source="inline",
                    file_path=str(spec.primary_file),
                    spec_id=spec.id,
                    spec_title=spec.title,
                    specs=list(dict.fromkeys([spec.id, *dec.specs])),
                    status=dec.status,
                    choice=dec.choice,
                    rejected=list(dec.rejected),
                    reason=dec.reason,
                    scope=list(dec.scope),
                    superseded_by=dec.superseded_by,
                )
            )

    seen_ids: dict[str, str] = {}
    all_by_id: dict[str, DecisionEntry] = {}

    for entry in entries:
        owner_ref = entry.spec_id or entry.id
        fmt_err = validate_decision_id_format(entry.id, config)
        if fmt_err is not None:
            issues.append(("invalid_decision_id_format", fmt_err, owner_ref, entry.file_path))

        if entry.id in seen_ids:
            issues.append(
                (
                    "duplicate_decision_id",
                    f"Duplicate decision ID '{entry.id}' found in '{entry.file_path}' "
                    f"(already defined in '{seen_ids[entry.id]}').",
                    owner_ref,
                    entry.file_path,
                )
            )
        else:
            seen_ids[entry.id] = entry.file_path or owner_ref
            all_by_id[entry.id] = entry

        for linked_spec in entry.specs:
            if linked_spec not in specs_by_id:
                issues.append(
                    (
                        "unknown_decision_spec",
                        f"Decision '{entry.id}' references unknown spec '{linked_spec}'.",
                        owner_ref,
                        entry.file_path,
                    )
                )

    for entry in entries:
        owner_ref = entry.spec_id or entry.id
        if entry.superseded_by is not None:
            if entry.superseded_by == entry.id:
                issues.append(
                    (
                        "dangling_decision_supersedes",
                        f"Decision '{entry.id}' cannot supersede itself.",
                        owner_ref,
                        entry.file_path,
                    )
                )
            elif entry.superseded_by not in all_by_id:
                issues.append(
                    (
                        "dangling_decision_supersedes",
                        f"Decision '{entry.id}' references unknown superseded_by '{entry.superseded_by}'.",
                        owner_ref,
                        entry.file_path,
                    )
                )
            else:
                # Cycle detection
                visited: set[str] = {entry.id}
                cur: str | None = entry.superseded_by
                while cur is not None and cur in all_by_id:
                    if cur in visited:
                        issues.append(
                            (
                                "cyclic_decision_supersedes",
                                f"Decision '{entry.id}' has a cyclic superseded_by chain.",
                                owner_ref,
                                entry.file_path,
                            )
                        )
                        break
                    visited.add(cur)
                    cur = all_by_id[cur].superseded_by

    return issues


def check_stale_decision_scopes(
    entries: list[DecisionEntry],
    cwd: Path,
) -> list[tuple[str, str, str, str | None]]:
    """Return non-blocking warnings for active decisions whose `scope:` globs match 0 repo files."""
    warnings: list[tuple[str, str, str, str | None]] = []
    for entry in entries:
        if entry.status != "active" or not entry.scope:
            continue
        owner_ref = entry.spec_id or entry.id
        for pat in entry.scope:
            if not find_matching_repo_files([pat], cwd):
                warnings.append(
                    (
                        "stale_decision_scope",
                        f"Decision '{entry.id}' scope '{pat}' matches 0 repository files — "
                        "update scope or run 'spechatch decisions deprecate'.",
                        owner_ref,
                        entry.file_path,
                    )
                )
    return warnings


def _rewrite_frontmatter(primary_file: Path, mutate: Any) -> None:
    text = primary_file.read_text(encoding="utf-8")
    match = _FRONTMATTER_RE.match(text)
    if not match:
        raise DecisionError(f"File '{primary_file}' is missing YAML frontmatter.")

    fm = yaml.safe_load(match.group(1))
    if not isinstance(fm, dict):
        raise DecisionError(f"File '{primary_file}' has invalid YAML frontmatter.")

    mutate(fm)

    body = text[match.end() :]
    dumped = yaml.safe_dump(fm, sort_keys=False, allow_unicode=True).rstrip("\n")
    updated = f"---\n{dumped}\n---\n{body}"
    primary_file.write_text(updated, encoding="utf-8")


def _decision_to_yaml_dict(dec: DecisionRecord) -> dict[str, Any]:
    item: dict[str, Any] = {
        "id": dec.id,
        "status": dec.status,
        "choice": dec.choice,
    }
    if dec.rejected:
        item["rejected"] = list(dec.rejected)
    item["reason"] = dec.reason
    if dec.scope:
        item["scope"] = list(dec.scope)
    if dec.specs:
        item["specs"] = list(dec.specs)
    if dec.version is not None:
        item["version"] = dec.version
    if dec.created is not None:
        item["created"] = dec.created
    if dec.updated is not None:
        item["updated"] = dec.updated
    if dec.authors:
        item["authors"] = list(dec.authors)
    if dec.superseded_by is not None:
        item["superseded_by"] = dec.superseded_by
    return item


def add_standalone_decision(
    config: ProjectConfig,
    cwd: Path,
    specs: list[SpecRecord],
    *,
    choice: str,
    reason: str,
    rejected: list[str] | None = None,
    scope: list[str] | None = None,
    linked_specs: list[str] | None = None,
    decision_id: str | None = None,
    version: str | None = None,
    authors: list[str] | None = None,
    locale: str | None = None,
) -> DecisionEntry:
    """Create a standalone Markdown decision file in `paths.decisions_dir`."""
    specs_by_id = {s.id: s for s in specs}
    normalized_specs = list(dict.fromkeys(s.strip() for s in (linked_specs or []) if s.strip()))
    for sid in normalized_specs:
        if sid not in specs_by_id:
            raise DecisionError(f"Spec '{sid}' not found.")

    existing = collect_decisions(specs, status="all", config=config, cwd=cwd)
    existing_ids = {e.id for e in existing}
    new_id = decision_id.strip() if decision_id else next_decision_id(specs, config=config, cwd=cwd)
    if not new_id:
        raise DecisionError("Decision ID must be non-empty.")
    fmt_err = validate_decision_id_format(new_id, config)
    if fmt_err is not None:
        raise DecisionError(fmt_err)
    if new_id in existing_ids:
        raise DecisionError(f"Decision ID '{new_id}' already exists.")

    resolved_version = version
    if not resolved_version:
        try:
            resolved_version = detect_project_version(cwd).version
        except VersionError:
            resolved_version = None

    now = _now_timestamp()
    try:
        record = DecisionRecord(
            id=new_id,
            status="active",
            choice=choice,
            rejected=rejected or [],
            reason=reason,
            scope=scope or [],
            specs=normalized_specs,
            version=resolved_version,
            created=now,
            updated=now,
            authors=authors or [],
        )
    except ValidationError as exc:
        raise DecisionError(str(exc)) from exc

    ddir = _decisions_dir(config, cwd)
    ddir.mkdir(parents=True, exist_ok=True)
    slug = _slugify(record.choice)
    target_file = ddir / f"{record.id}-{slug}.md"

    ctx = DecisionTemplateContext(
        id=record.id,
        status=record.status,
        choice=record.choice,
        reason=record.reason,
        rejected=list(record.rejected),
        scope=list(record.scope),
        specs=list(record.specs),
        version=record.version,
        created=now,
        updated=now,
        authors=list(record.authors),
    )
    rendered = render_decision_document(config, cwd, ctx, locale=locale)
    target_file.write_text(rendered, encoding="utf-8")

    rel_path = (
        target_file.relative_to(cwd).as_posix()
        if target_file.is_relative_to(cwd)
        else str(target_file)
    )
    primary_spec_id = record.specs[0] if record.specs else None
    primary_spec_title = (
        specs_by_id[primary_spec_id].title
        if primary_spec_id and primary_spec_id in specs_by_id
        else ""
    )

    return DecisionEntry(
        id=record.id,
        source="standalone",
        file_path=rel_path,
        spec_id=primary_spec_id,
        spec_title=primary_spec_title,
        specs=list(record.specs),
        status=record.status,
        choice=record.choice,
        rejected=list(record.rejected),
        reason=record.reason,
        scope=list(record.scope),
        version=record.version,
        created=now,
        updated=now,
        authors=list(record.authors),
        superseded_by=None,
    )


def add_decision_to_spec(
    specs: list[SpecRecord],
    *,
    spec_id: str,
    choice: str,
    reason: str,
    rejected: list[str] | None = None,
    scope: list[str] | None = None,
    decision_id: str | None = None,
    config: ProjectConfig | None = None,
    cwd: Path | None = None,
) -> DecisionEntry:
    """Append a new active `DecisionRecord` to a spec's YAML frontmatter (inline mode)."""
    target = next((s for s in specs if s.id == spec_id), None)
    if target is None:
        raise DecisionError(f"Spec '{spec_id}' not found.")

    existing = collect_decisions(specs, status="all", config=config, cwd=cwd)
    existing_ids = {e.id for e in existing}
    new_id = decision_id.strip() if decision_id else next_decision_id(specs, config=config, cwd=cwd)
    if not new_id:
        raise DecisionError("Decision ID must be non-empty.")
    fmt_err = validate_decision_id_format(new_id, config)
    if fmt_err is not None:
        raise DecisionError(fmt_err)
    if new_id in existing_ids:
        raise DecisionError(f"Decision ID '{new_id}' already exists.")

    try:
        record = DecisionRecord(
            id=new_id,
            status="active",
            choice=choice,
            rejected=rejected or [],
            reason=reason,
            scope=scope or [],
        )
    except ValidationError as exc:
        raise DecisionError(str(exc)) from exc

    def _mutate(fm: dict[str, Any]) -> None:
        raw_list = fm.get("decisions")
        if raw_list is None:
            raw_list = []
        if not isinstance(raw_list, list):
            raise DecisionError(
                f"Frontmatter 'decisions' in '{target.primary_file}' is not a list."
            )
        raw_list.append(_decision_to_yaml_dict(record))
        fm["decisions"] = raw_list

    _rewrite_frontmatter(target.primary_file, _mutate)

    rel_file = (
        target.primary_file.relative_to(cwd).as_posix()
        if cwd is not None and target.primary_file.is_relative_to(cwd)
        else str(target.primary_file)
    )
    return DecisionEntry(
        id=record.id,
        source="inline",
        file_path=rel_file,
        spec_id=target.id,
        spec_title=target.title,
        specs=[target.id],
        status=record.status,
        choice=record.choice,
        rejected=list(record.rejected),
        reason=record.reason,
        scope=list(record.scope),
        superseded_by=None,
    )


def supersede_decision_in_specs(
    specs: list[SpecRecord],
    *,
    decision_id: str,
    superseded_by: str,
    config: ProjectConfig | None = None,
    cwd: Path | None = None,
) -> DecisionEntry:
    """Mark an existing decision (standalone or inline) `status: superseded` with `superseded_by`."""
    old_id = decision_id.strip()
    new_id = superseded_by.strip()
    if not old_id or not new_id:
        raise DecisionError("Both decision ID and --by decision ID are required.")
    if old_id == new_id:
        raise DecisionError(f"Decision '{old_id}' cannot supersede itself.")

    all_entries = collect_decisions(specs, status="all", config=config, cwd=cwd)
    by_id = {e.id: e for e in all_entries}
    if old_id not in by_id:
        raise DecisionError(f"Decision '{old_id}' not found.")
    if new_id not in by_id:
        raise DecisionError(f"Superseding decision '{new_id}' not found.")

    target = by_id[old_id]
    now = _now_timestamp()

    if target.source == "standalone":
        assert target.file_path is not None
        path = Path(target.file_path)
        if not path.is_absolute() and cwd is not None:
            path = cwd / path

        def _mutate_standalone(fm: dict[str, Any]) -> None:
            fm["status"] = "superseded"
            fm["superseded_by"] = new_id
            fm["updated"] = now

        _rewrite_frontmatter(path, _mutate_standalone)
        return target.model_copy(
            update={"status": "superseded", "superseded_by": new_id, "updated": now}
        )

    owner = next((s for s in specs if s.id == target.spec_id), None)
    if owner is None:
        raise DecisionError(f"Owning spec for decision '{old_id}' not found.")

    def _mutate_inline(fm: dict[str, Any]) -> None:
        raw_list = fm.get("decisions")
        if not isinstance(raw_list, list):
            raise DecisionError(f"Frontmatter 'decisions' in '{owner.primary_file}' is missing.")
        updated_any = False
        for item in raw_list:
            if isinstance(item, dict) and str(item.get("id", "")).strip() == old_id:
                item["status"] = "superseded"
                item["superseded_by"] = new_id
                updated_any = True
                break
        if not updated_any:
            raise DecisionError(f"Decision '{old_id}' not found in '{owner.primary_file}'.")

    _rewrite_frontmatter(owner.primary_file, _mutate_inline)
    return target.model_copy(update={"status": "superseded", "superseded_by": new_id})


def deprecate_decision(
    specs: list[SpecRecord],
    *,
    decision_id: str,
    reason: str | None = None,
    config: ProjectConfig | None = None,
    cwd: Path | None = None,
) -> DecisionEntry:
    """Mark an existing decision (standalone or inline) `status: deprecated`."""
    target_id = decision_id.strip()
    if not target_id:
        raise DecisionError("Decision ID is required.")

    all_entries = collect_decisions(specs, status="all", config=config, cwd=cwd)
    by_id = {e.id: e for e in all_entries}
    if target_id not in by_id:
        raise DecisionError(f"Decision '{target_id}' not found.")

    target = by_id[target_id]
    now = _now_timestamp()
    extra_reason = reason.strip() if reason else ""

    if target.source == "standalone":
        assert target.file_path is not None
        path = Path(target.file_path)
        if not path.is_absolute() and cwd is not None:
            path = cwd / path

        def _mutate_standalone(fm: dict[str, Any]) -> None:
            fm["status"] = "deprecated"
            fm["updated"] = now
            if extra_reason:
                existing_reason = str(fm.get("reason", "")).strip()
                fm["reason"] = (
                    f"{existing_reason} (Deprecated: {extra_reason})"
                    if existing_reason
                    else extra_reason
                )

        _rewrite_frontmatter(path, _mutate_standalone)
        new_reason = (
            f"{target.reason} (Deprecated: {extra_reason})" if extra_reason else target.reason
        )
        return target.model_copy(
            update={"status": "deprecated", "updated": now, "reason": new_reason}
        )

    owner = next((s for s in specs if s.id == target.spec_id), None)
    if owner is None:
        raise DecisionError(f"Owning spec for decision '{target_id}' not found.")

    def _mutate_inline(fm: dict[str, Any]) -> None:
        raw_list = fm.get("decisions")
        if not isinstance(raw_list, list):
            raise DecisionError(f"Frontmatter 'decisions' in '{owner.primary_file}' is missing.")
        updated_any = False
        for item in raw_list:
            if isinstance(item, dict) and str(item.get("id", "")).strip() == target_id:
                item["status"] = "deprecated"
                if extra_reason:
                    existing_reason = str(item.get("reason", "")).strip()
                    item["reason"] = (
                        f"{existing_reason} (Deprecated: {extra_reason})"
                        if existing_reason
                        else extra_reason
                    )
                updated_any = True
                break
        if not updated_any:
            raise DecisionError(f"Decision '{target_id}' not found in '{owner.primary_file}'.")

    _rewrite_frontmatter(owner.primary_file, _mutate_inline)
    new_reason = f"{target.reason} (Deprecated: {extra_reason})" if extra_reason else target.reason
    return target.model_copy(update={"status": "deprecated", "reason": new_reason})
