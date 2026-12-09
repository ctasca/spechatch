"""First-class architectural decision memory parsed from spec YAML frontmatter."""

from __future__ import annotations

import fnmatch
import re
from pathlib import Path
from typing import TYPE_CHECKING, Any, Literal

import yaml
from pydantic import BaseModel, Field, ValidationError, field_validator

if TYPE_CHECKING:
    from spechatch.specs import SpecRecord

DecisionStatus = Literal["active", "superseded", "deprecated"]

_DEC_ID_RE = re.compile(r"^DEC-(\d+)$", re.IGNORECASE)
_FRONTMATTER_RE = re.compile(r"\A---[ \t]*\n(.*?)\n---[ \t]*(?:\n|\Z)", re.DOTALL)


class DecisionError(Exception):
    """Raised on invalid architectural decision operations."""


class DecisionRecord(BaseModel):
    """Structured architectural decision stored in a spec's YAML frontmatter."""

    id: str
    status: DecisionStatus = "active"
    choice: str
    rejected: list[str] = Field(default_factory=list)
    reason: str
    scope: list[str] = Field(default_factory=list)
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

    @field_validator("rejected", "scope", mode="before")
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

    @field_validator("superseded_by", mode="before")
    @classmethod
    def _normalize_optional_str(cls, value: Any) -> str | None:
        if value is None:
            return None
        cleaned = str(value).strip()
        return cleaned or None


class DecisionEntry(BaseModel):
    """Flattened decision view enriched with owning spec metadata."""

    id: str
    spec_id: str
    spec_title: str
    status: DecisionStatus
    choice: str
    rejected: list[str] = Field(default_factory=list)
    reason: str
    scope: list[str] = Field(default_factory=list)
    superseded_by: str | None = None
    matches_spec_scope: bool | None = None


def _normalize_rel(path_str: str) -> str:
    return path_str.replace("\\", "/").lstrip("./")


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
        # Handle trailing /** matching files directly inside the directory as well
        if pat.endswith("/**"):
            prefix = pat[:-3].rstrip("/")
            if norm_path == prefix or norm_path.startswith(prefix + "/"):
                return True
    return False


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


def next_decision_id(specs: list[SpecRecord]) -> str:
    """Allocate the next monotonic `DEC-NNN` identifier across all discovered specs."""
    highest = 0
    for spec in specs:
        for dec in spec.decisions:
            match = _DEC_ID_RE.match(dec.id)
            if match:
                highest = max(highest, int(match.group(1)))
    return f"DEC-{highest + 1:03d}"


def collect_decisions(
    specs: list[SpecRecord],
    *,
    status: str = "active",
    scope_file: str | None = None,
    spec_id: str | None = None,
    target_spec_files: list[str] | None = None,
) -> list[DecisionEntry]:
    """Collect and filter architectural decisions across discovered specs."""
    normalized_status = status.strip().lower()
    if normalized_status not in ("active", "superseded", "deprecated", "all"):
        raise DecisionError(
            f"Invalid decision status '{status}'. Expected one of: active, superseded, deprecated, all."
        )

    entries: list[DecisionEntry] = []
    for spec in specs:
        if spec_id is not None and spec.id != spec_id:
            continue
        for dec in spec.decisions:
            if normalized_status != "all" and dec.status != normalized_status:
                continue
            if scope_file is not None and not scope_matches_path(
                dec.scope, scope_file, match_empty=True
            ):
                continue

            matches_target: bool | None = None
            if target_spec_files is not None:
                if not dec.scope:
                    matches_target = True
                else:
                    matches_target = any(
                        scope_matches_path(dec.scope, f, match_empty=False)
                        for f in target_spec_files
                    )

            entries.append(
                DecisionEntry(
                    id=dec.id,
                    spec_id=spec.id,
                    spec_title=spec.title,
                    status=dec.status,
                    choice=dec.choice,
                    rejected=list(dec.rejected),
                    reason=dec.reason,
                    scope=list(dec.scope),
                    superseded_by=dec.superseded_by,
                    matches_spec_scope=matches_target,
                )
            )

    if target_spec_files is not None:
        entries.sort(key=lambda e: (not bool(e.matches_spec_scope), e.id.lower()))
    else:
        entries.sort(key=lambda e: e.id.lower())
    return entries


def validate_decisions_integrity(specs: list[SpecRecord]) -> list[tuple[str, str, str, str | None]]:
    """Validate cross-spec decision integrity.

    Returns tuples of `(code, message, spec_id, path)`.
    """
    issues: list[tuple[str, str, str, str | None]] = []
    seen_ids: dict[str, str] = {}
    all_ids: set[str] = set()

    for spec in specs:
        for dec in spec.decisions:
            all_ids.add(dec.id)
            if dec.id in seen_ids:
                issues.append(
                    (
                        "duplicate_decision_id",
                        f"Duplicate decision ID '{dec.id}' found in spec '{spec.id}' "
                        f"(already defined in spec '{seen_ids[dec.id]}').",
                        spec.id,
                        str(spec.primary_file),
                    )
                )
            else:
                seen_ids[dec.id] = spec.id

    for spec in specs:
        for dec in spec.decisions:
            if dec.superseded_by is not None:
                if dec.superseded_by == dec.id:
                    issues.append(
                        (
                            "dangling_decision_supersedes",
                            f"Decision '{dec.id}' in spec '{spec.id}' cannot supersede itself.",
                            spec.id,
                            str(spec.primary_file),
                        )
                    )
                elif dec.superseded_by not in all_ids:
                    issues.append(
                        (
                            "dangling_decision_supersedes",
                            f"Decision '{dec.id}' in spec '{spec.id}' references unknown "
                            f"superseded_by '{dec.superseded_by}'.",
                            spec.id,
                            str(spec.primary_file),
                        )
                    )

    return issues


def _rewrite_frontmatter(primary_file: Path, mutate: Any) -> None:
    text = primary_file.read_text(encoding="utf-8")
    match = _FRONTMATTER_RE.match(text)
    if not match:
        raise DecisionError(f"Spec file '{primary_file}' is missing YAML frontmatter.")

    fm = yaml.safe_load(match.group(1))
    if not isinstance(fm, dict):
        raise DecisionError(f"Spec file '{primary_file}' has invalid YAML frontmatter.")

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
    if dec.superseded_by is not None:
        item["superseded_by"] = dec.superseded_by
    return item


def add_decision_to_spec(
    specs: list[SpecRecord],
    *,
    spec_id: str,
    choice: str,
    reason: str,
    rejected: list[str] | None = None,
    scope: list[str] | None = None,
    decision_id: str | None = None,
) -> DecisionEntry:
    """Append a new active `DecisionRecord` to a spec's YAML frontmatter."""
    target = next((s for s in specs if s.id == spec_id), None)
    if target is None:
        raise DecisionError(f"Spec '{spec_id}' not found.")

    existing_ids = {d.id for s in specs for d in s.decisions}
    new_id = decision_id.strip() if decision_id else next_decision_id(specs)
    if not new_id:
        raise DecisionError("Decision ID must be non-empty.")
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

    return DecisionEntry(
        id=record.id,
        spec_id=target.id,
        spec_title=target.title,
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
) -> DecisionEntry:
    """Mark an existing decision `status: superseded` with `superseded_by`."""
    old_id = decision_id.strip()
    new_id = superseded_by.strip()
    if not old_id or not new_id:
        raise DecisionError("Both decision ID and --by decision ID are required.")
    if old_id == new_id:
        raise DecisionError(f"Decision '{old_id}' cannot supersede itself.")

    all_ids = {d.id for s in specs for d in s.decisions}
    if old_id not in all_ids:
        raise DecisionError(f"Decision '{old_id}' not found.")
    if new_id not in all_ids:
        raise DecisionError(f"Superseding decision '{new_id}' not found.")

    owner: SpecRecord | None = None
    target_dec: DecisionRecord | None = None
    for spec in specs:
        for dec in spec.decisions:
            if dec.id == old_id:
                owner = spec
                target_dec = dec
                break
        if owner is not None:
            break

    assert owner is not None and target_dec is not None

    def _mutate(fm: dict[str, Any]) -> None:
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

    _rewrite_frontmatter(owner.primary_file, _mutate)

    return DecisionEntry(
        id=target_dec.id,
        spec_id=owner.id,
        spec_title=owner.title,
        status="superseded",
        choice=target_dec.choice,
        rejected=list(target_dec.rejected),
        reason=target_dec.reason,
        scope=list(target_dec.scope),
        superseded_by=new_id,
    )
