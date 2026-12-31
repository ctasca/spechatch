"""Spec discovery, frontmatter parsing, content hashing, counter allocation, and creation."""

from __future__ import annotations

import difflib
import hashlib
import re
from dataclasses import dataclass
from datetime import date, datetime
from pathlib import Path
from typing import Any

import yaml
from pydantic import BaseModel, ConfigDict, Field, ValidationError, field_validator

from spechatch.config import CounterConfig, ProjectConfig
from spechatch.decisions import DecisionRecord, parse_decisions_from_frontmatter
from spechatch.links import ExternalLink
from spechatch.templates import TemplateContext, render_spec_artifacts

_FRONTMATTER_RE = re.compile(r"\A---\s*\n(.*?)\n---\s*(?:\n|\Z)", re.DOTALL)
_TASK_CHECKBOX_RE = re.compile(r"^\s*-\s*\[([ xX])\]\s+", re.MULTILINE)
_TASK_POINTS_RE = re.compile(r"^\s*-\s*\[[ xX]\]\s+.*?\[(\d+)\]\s*$", re.MULTILINE)

FIBONACCI_DECK: tuple[int, ...] = (1, 2, 3, 5, 8, 13, 21)


class SpecError(Exception):
    """Raised on invalid spec operations (unknown kind, duplicate ID, missing spec)."""


_FRONTMATTER_KEY_ALIASES: dict[str, str] = {
    "epic": "epic_id",
    "dep": "depends_on",
    "deps": "depends_on",
    "depends": "depends_on",
    "author": "authors",
    "test": "tests",
    "file": "files",
    "contract": "contracts",
    "decision": "decisions",
}


class SpecLimits(BaseModel):
    """Optional per-spec bounded repair loop overrides in YAML frontmatter."""

    model_config = ConfigDict(extra="forbid")

    max_attempts: int | None = Field(default=None, ge=1)
    stall_threshold: int | None = Field(default=None, ge=1)


class SpecFrontmatter(BaseModel):
    """Strict schema for YAML frontmatter in SpecHatch specification documents.

    Uses ``extra="forbid"`` so misspelled keys (such as ``epic:`` instead of
    ``epic_id:``) fail fast during discovery and verification instead of being
    silently ignored. Custom team keys may be nested under ``metadata:``.
    """

    model_config = ConfigDict(extra="forbid")

    id: str
    kind: str
    title: str
    status: str
    epic_id: str | None = None
    estimate: int | None = None
    depends_on: list[str] = Field(default_factory=list)
    upstream_hashes: dict[str, str] = Field(default_factory=dict)
    limits: SpecLimits | None = None
    version: str | None = None
    invariant: bool = False
    authors: list[str] = Field(default_factory=list)
    created: str | None = None
    updated: str | None = None
    completed: str | None = None
    tests: dict[str, Any] | None = None
    files: list[str] = Field(default_factory=list)
    contracts: list[str] = Field(default_factory=list)
    scope: list[str] = Field(default_factory=list)
    decisions: list[Any] | None = None
    links: list[ExternalLink] = Field(default_factory=list)
    promoted_from: str | None = None
    promoted_to: str | None = None
    closed_reason: str | None = None
    hatched_from: list[str] = Field(default_factory=list)
    metadata: dict[str, Any] = Field(default_factory=dict)

    @field_validator("id", "kind", "title", "status", mode="before")
    @classmethod
    def _coerce_required_str(cls, v: Any) -> str:
        if v is None or isinstance(v, (dict, list, bool)):
            raise ValueError("must be a non-empty string")
        cleaned = str(v).strip()
        if not cleaned:
            raise ValueError("must be a non-empty string")
        return cleaned

    @field_validator("invariant", mode="before")
    @classmethod
    def _validate_invariant(cls, v: Any) -> bool:
        if v is None:
            return False
        if not isinstance(v, bool):
            raise ValueError("invariant must be a boolean (true or false)")
        return v

    @field_validator("estimate", mode="before")
    @classmethod
    def _validate_estimate(cls, v: Any) -> int | None:
        if v is None or v == "":
            return None
        if isinstance(v, bool):
            raise ValueError(
                f"estimate must be a Fibonacci integer from {list(FIBONACCI_DECK)}, not bool"
            )
        try:
            parsed = int(v)
        except (TypeError, ValueError) as exc:
            raise ValueError(
                f"estimate must be a Fibonacci integer from {list(FIBONACCI_DECK)}"
            ) from exc
        if parsed not in FIBONACCI_DECK:
            raise ValueError(
                f"estimate '{parsed}' is not in the Fibonacci deck {list(FIBONACCI_DECK)}"
            )
        return parsed

    @field_validator(
        "epic_id",
        "version",
        "created",
        "updated",
        "completed",
        "promoted_from",
        "promoted_to",
        "closed_reason",
        mode="before",
    )
    @classmethod
    def _coerce_optional_str(cls, v: Any) -> str | None:
        if v is None:
            return None
        if isinstance(v, (dict, list, bool)):
            raise ValueError("must be a string")
        cleaned = str(v).strip()
        return cleaned or None

    @field_validator(
        "depends_on", "authors", "files", "contracts", "scope", "hatched_from", mode="before"
    )
    @classmethod
    def _coerce_str_list(cls, v: Any) -> list[str]:
        if v is None:
            return []
        if not isinstance(v, list):
            raise ValueError("must be a YAML list of strings")
        out: list[str] = []
        for item in v:
            if item is None or isinstance(item, (dict, list, bool)):
                raise ValueError("list entries must be strings")
            cleaned = str(item).strip()
            if cleaned:
                out.append(cleaned)
        return out

    @field_validator("metadata", mode="before")
    @classmethod
    def _coerce_metadata(cls, v: Any) -> dict[str, Any]:
        if v is None:
            return {}
        if not isinstance(v, dict):
            raise ValueError("must be a YAML mapping")
        return v


def _suggest_frontmatter_key(unknown_key: str) -> str | None:
    lowered = unknown_key.lower()
    if lowered in _FRONTMATTER_KEY_ALIASES:
        return _FRONTMATTER_KEY_ALIASES[lowered]
    matches = difflib.get_close_matches(
        lowered,
        list(SpecFrontmatter.model_fields.keys()),
        n=1,
        cutoff=0.5,
    )
    return matches[0] if matches else None


def validate_spec_frontmatter(
    fm: dict[str, Any],
) -> tuple[SpecFrontmatter | None, list[str]]:
    """Validate raw YAML frontmatter against ``SpecFrontmatter``.

    Returns ``(validated_model, [])`` on success or ``(None, errors)`` with
    actionable typo suggestions for unknown keys and clear field type errors.
    """
    try:
        validated = SpecFrontmatter.model_validate(fm)
        return validated, []
    except ValidationError as exc:
        errors: list[str] = []
        for err in exc.errors():
            err_type = err.get("type", "")
            loc = err.get("loc", ())
            field_name = ".".join(str(part) for part in loc) if loc else "<frontmatter>"
            if err_type == "extra_forbidden" and loc:
                bad_key = str(loc[-1])
                suggestion = _suggest_frontmatter_key(bad_key)
                if suggestion:
                    errors.append(
                        f"Unknown frontmatter key '{bad_key}' (did you mean '{suggestion}'?)"
                    )
                else:
                    errors.append(
                        f"Unknown frontmatter key '{bad_key}' (nest custom keys under 'metadata:')"
                    )
            else:
                msg = str(err.get("msg", "invalid value"))
                if msg.startswith("Value error, "):
                    msg = msg.removeprefix("Value error, ")
                errors.append(f"Invalid frontmatter field '{field_name}': {msg}")
        return None, errors


class SpecRecord(BaseModel):
    """Normalized metadata for a spec discovered on disk."""

    id: str
    kind: str
    title: str
    status: str
    path: Path
    primary_file: Path
    epic_id: str | None = None
    estimate: int | None = None
    task_points_total: int | None = None
    depends_on: list[str] = Field(default_factory=list)
    upstream_hashes: dict[str, str] = Field(default_factory=dict)
    limits: SpecLimits | None = None
    version: str | None = None
    invariant: bool = False
    authors: list[str] = Field(default_factory=list)
    created: str | None = None
    updated: str | None = None
    closed_reason: str | None = None
    tests_required: bool | None = None
    linked_tests: dict[str, list[str]] = Field(default_factory=dict)
    files: list[str] = Field(default_factory=list)
    contracts: list[str] = Field(default_factory=list)
    scope: list[str] = Field(default_factory=list)
    decisions: list[DecisionRecord] = Field(default_factory=list)
    links: list[ExternalLink] = Field(default_factory=list)
    tasks_done: int = 0
    tasks_total: int = 0
    content_hash: str = ""


def slugify(title: str) -> str:
    """Convert a spec title into a lowercase kebab-case slug."""
    cleaned = re.sub(r"[^a-z0-9]+", "-", title.lower()).strip("-")
    if not cleaned:
        return "untitled"
    return cleaned[:60].rstrip("-") or "untitled"


class _UniqueKeySafeLoader(yaml.SafeLoader):
    """PyYAML SafeLoader that rejects duplicate mapping keys in frontmatter (BUG-0022)."""


def _construct_unique_mapping(
    loader: _UniqueKeySafeLoader,
    node: yaml.nodes.MappingNode,
    deep: bool = False,
) -> dict[Any, Any]:
    mapping: dict[Any, Any] = {}
    for key_node, value_node in node.value:
        key = loader.construct_object(key_node, deep=deep)
        if key in mapping:
            raise yaml.constructor.ConstructorError(
                "while constructing a mapping",
                node.start_mark,
                f"Duplicate frontmatter key '{key}'",
                key_node.start_mark,
            )
        mapping[key] = loader.construct_object(value_node, deep=deep)
    return mapping


_UniqueKeySafeLoader.add_constructor(
    yaml.resolver.BaseResolver.DEFAULT_MAPPING_TAG,
    _construct_unique_mapping,
)


def parse_frontmatter(text: str) -> tuple[dict[str, Any] | None, str]:
    """Extract YAML frontmatter dict and body text from a Markdown document."""
    match = _FRONTMATTER_RE.match(text)
    if not match:
        return None, text
    raw_yaml = match.group(1)
    body = text[match.end() :]
    data = yaml.load(raw_yaml, Loader=_UniqueKeySafeLoader)  # noqa: S506
    if not isinstance(data, dict):
        return None, body
    return data, body


def compute_content_hash(spec_path: Path) -> str:
    """Compute a deterministic 16-char SHA-256 hash across all Markdown files in a spec.

    Normalizes CRLF (`\\r\\n`) to LF (`\\n`) so Windows Git checkouts produce the exact
    same content hash as macOS and Linux.
    """
    hasher = hashlib.sha256()
    if spec_path.is_file():
        hasher.update(spec_path.name.encode("utf-8"))
        hasher.update(b"\x00")
        hasher.update(spec_path.read_bytes().replace(b"\r\n", b"\n"))
    elif spec_path.is_dir():
        for file_path in sorted(p for p in spec_path.rglob("*.md") if p.is_file()):
            rel = file_path.relative_to(spec_path).as_posix()
            hasher.update(rel.encode("utf-8"))
            hasher.update(b"\x00")
            hasher.update(file_path.read_bytes().replace(b"\r\n", b"\n"))
            hasher.update(b"\x00")
    return hasher.hexdigest()[:16]


def count_tasks(spec_path: Path) -> tuple[int, int]:
    """Count completed and total checklist items in a spec's `tasks.md`, if present."""
    tasks_file = spec_path / "tasks.md" if spec_path.is_dir() else None
    if tasks_file is None or not tasks_file.is_file():
        return 0, 0
    text = tasks_file.read_text(encoding="utf-8")
    matches = _TASK_CHECKBOX_RE.findall(text)
    total = len(matches)
    done = sum(1 for m in matches if m.lower() == "x")
    return done, total


def sum_task_points(spec_path: Path) -> int | None:
    """Sum optional Fibonacci `[N]` point tags on checklist lines in `tasks.md`."""
    tasks_file = spec_path / "tasks.md" if spec_path.is_dir() else None
    if tasks_file is None or not tasks_file.is_file():
        return None
    text = tasks_file.read_text(encoding="utf-8")
    matches = _TASK_POINTS_RE.findall(text)
    if not matches:
        return None
    return sum(int(m) for m in matches)


def _resolve_effective_counter(config: ProjectConfig, kind: str) -> tuple[str, CounterConfig]:
    counter_name = kind if kind in config.counters else "global"
    if counter_name not in config.counters:
        return "global", CounterConfig(prefix="", start=1, pad=6, step=1)

    cfg = config.counters[counter_name]
    visited: set[str] = {counter_name}
    while cfg.counter is not None and cfg.counter != counter_name:
        target = cfg.counter
        if target in visited or target not in config.counters:
            break
        visited.add(target)
        counter_name = target
        cfg = config.counters[counter_name]

    return counter_name, cfg


def next_local_counter_value(
    config: ProjectConfig,
    kind: str,
    existing: list[SpecRecord],
) -> int:
    """Compute the next numeric counter value from local specs for `kind`."""
    eff_name, counter_cfg = _resolve_effective_counter(config, kind)
    prefix = counter_cfg.prefix or ""
    start = counter_cfg.start if counter_cfg.start is not None else 1
    step = counter_cfg.step if counter_cfg.step is not None else 1

    highest: int | None = None
    for spec in existing:
        spec_eff_name, _ = _resolve_effective_counter(config, spec.kind)
        if spec_eff_name != eff_name:
            continue
        if prefix and not spec.id.startswith(prefix):
            continue
        numeric_part = spec.id[len(prefix) :]
        if numeric_part.isdigit():
            val = int(numeric_part)
            if highest is None or val > highest:
                highest = val

    return start if highest is None else max(start, highest + step)


def allocate_next_id(
    config: ProjectConfig,
    kind: str,
    existing: list[SpecRecord],
    *,
    offline: bool = False,
    slug: str = "",
    today: date | None = None,
) -> str:
    """Compute the next sequential ID from configured counters, or an offline DRAFT ID."""
    current_date = today or date.today()
    if offline:
        base = f"DRAFT-{current_date.strftime('%Y%m%d')}-{slug or 'untitled'}"
        used_ids = {s.id for s in existing}
        if base not in used_ids:
            return base
        suffix = 2
        while f"{base}-{suffix}" in used_ids:
            suffix += 1
        return f"{base}-{suffix}"

    _, counter_cfg = _resolve_effective_counter(config, kind)
    prefix = counter_cfg.prefix or ""
    pad = counter_cfg.pad if counter_cfg.pad is not None else 6
    next_num = next_local_counter_value(config, kind, existing)
    return f"{prefix}{next_num:0{pad}d}"


def _extract_linked_tests(tests_section: Any) -> tuple[bool | None, dict[str, list[str]]]:
    if not isinstance(tests_section, dict):
        return None, {}
    req_raw = tests_section.get("required")
    req = bool(req_raw) if isinstance(req_raw, bool) else None
    linked: dict[str, list[str]] = {}
    for key, val in tests_section.items():
        if key in ("required", "command"):
            continue
        if isinstance(val, list):
            linked[str(key)] = [str(item) for item in val]
    return req, linked


def _parse_spec_file(
    primary_file: Path,
    spec_path: Path,
) -> tuple[SpecRecord | None, str | None]:
    try:
        text = primary_file.read_text(encoding="utf-8")
    except OSError as exc:
        return None, f"{primary_file}: failed to read ({exc})"

    try:
        fm, _ = parse_frontmatter(text)
    except yaml.YAMLError as exc:
        return None, f"{primary_file}: invalid YAML frontmatter ({exc})"

    if fm is None:
        return None, f"{primary_file}: missing YAML frontmatter"

    validated, fm_errors = validate_spec_frontmatter(fm)
    if fm_errors or validated is None:
        return None, f"{primary_file}: {'; '.join(fm_errors)}"

    tests_required, linked_tests = _extract_linked_tests(validated.tests)
    tasks_done, tasks_total = count_tasks(spec_path)
    task_points_total = sum_task_points(spec_path)
    decisions, decision_errors = parse_decisions_from_frontmatter(validated.decisions)
    if decision_errors:
        return None, f"{primary_file}: {'; '.join(decision_errors)}"

    record = SpecRecord(
        id=validated.id,
        kind=validated.kind,
        title=validated.title,
        status=validated.status,
        path=spec_path,
        primary_file=primary_file,
        epic_id=validated.epic_id,
        estimate=validated.estimate,
        task_points_total=task_points_total,
        depends_on=validated.depends_on,
        upstream_hashes=dict(validated.upstream_hashes),
        limits=validated.limits,
        version=validated.version,
        invariant=validated.invariant,
        authors=validated.authors,
        created=validated.created,
        updated=validated.updated,
        closed_reason=validated.closed_reason,
        tests_required=tests_required,
        linked_tests=linked_tests,
        files=validated.files,
        contracts=validated.contracts,
        scope=validated.scope,
        decisions=decisions,
        links=validated.links,
        tasks_done=tasks_done,
        tasks_total=tasks_total,
        content_hash=compute_content_hash(spec_path),
    )
    return record, None


def _find_primary_file_in_dir(spec_dir: Path, artifacts: list[str]) -> Path | None:
    if artifacts and artifacts != ["single"]:
        first = spec_dir / artifacts[0]
        if first.is_file():
            return first
    for candidate_name in ("specification.md", "EPIC.md", "SPEC.md"):
        candidate = spec_dir / candidate_name
        if candidate.is_file():
            return candidate
    md_files = sorted(p for p in spec_dir.glob("*.md") if p.is_file())
    return md_files[0] if md_files else None


def discover_specs(
    config: ProjectConfig,
    cwd: Path,
) -> tuple[list[SpecRecord], list[str]]:
    """Discover all specs across configured kind directories under `paths.specs_dir`."""
    specs_root = (cwd / config.paths.specs_dir).resolve()
    if not specs_root.is_dir():
        return [], []

    reserved_files = {
        (cwd / config.paths.constitution_file).resolve(),
        (cwd / config.paths.roadmap_file).resolve(),
    }
    decisions_dir = Path(config.resolved_decisions_dir())
    if not decisions_dir.is_absolute():
        decisions_dir = cwd / decisions_dir
    lessons_dir = Path(config.resolved_lessons_dir())
    if not lessons_dir.is_absolute():
        lessons_dir = cwd / lessons_dir
    kind_subdirs = {
        (specs_root / subdir).resolve()
        for subdir in config.paths.kinds.values()
        if subdir not in ("", ".")
    }
    kind_subdirs.add(decisions_dir.resolve())
    kind_subdirs.add(lessons_dir.resolve())

    records: list[SpecRecord] = []
    errors: list[str] = []
    seen_primary: set[Path] = set()

    for kind, subdir in config.paths.kinds.items():
        base_dir = specs_root if subdir in ("", ".") else (specs_root / subdir)
        if not base_dir.is_dir():
            continue

        artifacts = config.artifacts.get(kind, ["single"])
        for entry in sorted(base_dir.iterdir()):
            resolved_entry = entry.resolve()
            if resolved_entry in reserved_files:
                continue
            if entry.is_dir():
                if base_dir.resolve() == specs_root and resolved_entry in kind_subdirs:
                    continue
                primary = _find_primary_file_in_dir(entry, artifacts)
                if primary is None:
                    continue
                resolved_primary = primary.resolve()
                if resolved_primary in seen_primary:
                    continue
                seen_primary.add(resolved_primary)
                rec, err = _parse_spec_file(primary, entry)
            elif entry.is_file() and entry.suffix == ".md":
                if resolved_entry in seen_primary:
                    continue
                seen_primary.add(resolved_entry)
                rec, err = _parse_spec_file(entry, entry)
            else:
                continue

            if err is not None:
                errors.append(err)
            elif rec is not None:
                records.append(rec)

    records.sort(key=lambda r: (r.id, r.kind))
    return records, errors


def create_spec(
    config: ProjectConfig,
    cwd: Path,
    *,
    kind: str,
    title: str,
    epic_id: str | None = None,
    depends_on: list[str] | None = None,
    version: str | None = None,
    authors: list[str] | None = None,
    offline: bool = False,
    explicit_id: str | None = None,
    now: datetime | None = None,
    locale: str | None = None,
) -> SpecRecord:
    """Allocate an ID and scaffold a new spec on disk."""
    if kind not in config.paths.kinds:
        valid = ", ".join(config.paths.kinds.keys())
        raise SpecError(f"Unknown spec kind '{kind}'. Valid kinds: {valid}")

    existing, _ = discover_specs(config, cwd)
    slug = slugify(title)
    current_dt = now or datetime.now()
    timestamp_str = current_dt.strftime("%Y-%m-%d %H:%M")

    spec_id = (
        explicit_id.strip()
        if explicit_id
        else allocate_next_id(
            config,
            kind,
            existing,
            offline=offline,
            slug=slug,
            today=current_dt.date(),
        )
    )
    if any(s.id == spec_id for s in existing):
        raise SpecError(f"Spec ID '{spec_id}' already exists.")

    ctx = TemplateContext(
        id=spec_id,
        kind=kind,
        title=title.strip(),
        status=config.statuses.default,
        created=timestamp_str,
        updated=timestamp_str,
        epic_id=epic_id,
        depends_on=list(depends_on or []),
        version=version,
        authors=list(authors or []),
        tests_required=kind in config.tests.required,
    )

    rendered = render_spec_artifacts(config, cwd, ctx, locale=locale)
    subdir = config.paths.kinds[kind]
    base_dir = (
        cwd / config.paths.specs_dir
        if subdir in ("", ".")
        else cwd / config.paths.specs_dir / subdir
    )
    base_dir.mkdir(parents=True, exist_ok=True)

    folder_or_stem = spec_id if spec_id.startswith("DRAFT-") else f"{spec_id}-{slug}"
    if "" in rendered:
        target_file = base_dir / f"{folder_or_stem}.md"
        target_file.write_text(rendered[""], encoding="utf-8", newline="\n")
        spec_path = target_file
        primary_file = target_file
    else:
        spec_dir = base_dir / folder_or_stem
        spec_dir.mkdir(parents=True, exist_ok=True)
        for filename, content in rendered.items():
            (spec_dir / filename).write_text(content, encoding="utf-8", newline="\n")
        spec_path = spec_dir
        primary_file = spec_dir / next(iter(rendered.keys()))

    record, err = _parse_spec_file(primary_file, spec_path)
    if err is not None or record is None:
        raise SpecError(f"Created spec failed validation: {err}")
    return record


def compute_constitution_hash(config: ProjectConfig, cwd: Path) -> str | None:
    """Return SHA-256 hex digest of the configured `constitution.md` if present."""
    const_path = cwd / config.paths.constitution_file
    if not const_path.is_file():
        return None
    return hashlib.sha256(const_path.read_bytes().replace(b"\r\n", b"\n")).hexdigest()


def rewrite_spec_id_on_disk(
    spec: SpecRecord,
    new_id: str,
    *,
    all_specs: list[SpecRecord],
) -> tuple[SpecRecord, Path]:
    """Rename a `DRAFT-*` spec on disk to `new_id`, updating frontmatter, headings, and refs."""
    old_id = spec.id
    slug = slugify(spec.title)
    new_stem = f"{new_id}-{slug}"

    if spec.path.is_dir():
        new_path = spec.path.parent / new_stem
        spec.path.rename(new_path)
        new_primary = new_path / spec.primary_file.name
        files_to_update = sorted(p for p in new_path.rglob("*.md") if p.is_file())
    else:
        new_path = spec.path.parent / f"{new_stem}.md"
        spec.path.rename(new_path)
        new_primary = new_path
        files_to_update = [new_path]

    # Update frontmatter & headings inside the renamed spec
    for md_file in files_to_update:
        text = md_file.read_text(encoding="utf-8")
        fm, body = parse_frontmatter(text)
        if fm and str(fm.get("id", "")).strip() == old_id:
            fm["id"] = new_id
            fm["updated"] = datetime.now().strftime("%Y-%m-%d %H:%M")
            dumped = yaml.safe_dump(fm, sort_keys=False, allow_unicode=True).strip()
            updated_body = body.replace(f"# {old_id}", f"# {new_id}")
            md_file.write_text(
                f"---\n{dumped}\n---\n{updated_body}", encoding="utf-8", newline="\n"
            )
        else:
            md_file.write_text(
                text.replace(f"# {old_id}", f"# {new_id}"), encoding="utf-8", newline="\n"
            )

    # Update cross-references (`depends_on` / `epic_id`) in all other specs
    for other in all_specs:
        if other.id == old_id or not other.primary_file.is_file():
            continue
        text = other.primary_file.read_text(encoding="utf-8")
        if old_id not in text:
            continue
        fm, body = parse_frontmatter(text)
        changed = False
        if fm:
            if fm.get("epic_id") == old_id:
                fm["epic_id"] = new_id
                changed = True
            deps = fm.get("depends_on")
            if isinstance(deps, list) and old_id in [str(d) for d in deps]:
                fm["depends_on"] = [new_id if str(d) == old_id else d for d in deps]
                changed = True
            if changed:
                dumped = yaml.safe_dump(fm, sort_keys=False, allow_unicode=True).strip()
                other.primary_file.write_text(
                    f"---\n{dumped}\n---\n{body}", encoding="utf-8", newline="\n"
                )

    updated_rec, err = _parse_spec_file(new_primary, new_path)
    if err is not None or updated_rec is None:
        raise SpecError(f"Rewritten spec '{new_id}' failed validation: {err}")
    return updated_rec, new_path


def append_revision_delta(
    spec: SpecRecord,
    *,
    rev: int,
    summary: str,
    added: list[str] | None = None,
    modified: list[str] | None = None,
    removed: list[str] | None = None,
) -> None:
    """Append a structured Change Delta block for `rev` to the spec's primary markdown file."""
    text = spec.primary_file.read_text(encoding="utf-8")
    lines = [
        "",
        f"## Revision {rev} — Change Delta ({datetime.now().strftime('%Y-%m-%d %H:%M')})",
        "",
        f"**Summary:** {summary}",
        "",
    ]
    if added:
        lines.append("### Added")
        lines.extend(f"- {item}" for item in added)
        lines.append("")
    if modified:
        lines.append("### Modified")
        lines.extend(f"- {item}" for item in modified)
        lines.append("")
    if removed:
        lines.append("### Removed")
        lines.extend(f"- {item}" for item in removed)
        lines.append("")

    block = "\n".join(lines).rstrip() + "\n"
    sep = "" if text.endswith("\n") else "\n"
    spec.primary_file.write_text(text + sep + block, encoding="utf-8", newline="\n")


PROMOTABLE_KINDS: tuple[str, ...] = ("brainstorm", "nice-to-have")
PROMOTE_TARGET_KINDS: tuple[str, ...] = ("spec", "epic")


def promote_spec(
    config: ProjectConfig,
    cwd: Path,
    source_id: str,
    *,
    to_kind: str = "spec",
    title: str | None = None,
    epic_id: str | None = None,
    depends_on: list[str] | None = None,
    version: str | None = None,
    authors: list[str] | None = None,
    explicit_id: str | None = None,
    force: bool = False,
    locale: str | None = None,
) -> tuple[SpecRecord, SpecRecord]:
    """Promote a `brainstorm` or `nice-to-have` spec into a full `spec` or `epic`.

    Preserves the source document (immutable ID & history), adds `promoted_from` /
    `promoted_to` frontmatter cross-links, seeds the new spec with an `## Origin`
    reference, and transitions the source spec to its configured complete status (`done`).
    """
    if to_kind not in PROMOTE_TARGET_KINDS:
        allowed = ", ".join(PROMOTE_TARGET_KINDS)
        raise SpecError(f"Invalid target kind '{to_kind}'. Expected one of: {allowed}.")
    if to_kind not in config.paths.kinds:
        raise SpecError(f"Target kind '{to_kind}' is not configured in spechatch.project.yml.")

    specs, _ = discover_specs(config, cwd)
    source = next((s for s in specs if s.id == source_id), None)
    if source is None:
        raise SpecError(f"Spec '{source_id}' not found.")
    if source.kind not in PROMOTABLE_KINDS:
        allowed_src = ", ".join(PROMOTABLE_KINDS)
        raise SpecError(
            f"Spec '{source.id}' has kind '{source.kind}', which cannot be promoted "
            f"(only {allowed_src} specs can be promoted)."
        )

    source_text = source.primary_file.read_text(encoding="utf-8")
    source_fm, source_body = parse_frontmatter(source_text)
    if source_fm is None:
        raise SpecError(f"Source spec '{source.id}' has invalid or missing YAML frontmatter.")

    existing_promoted_to = source_fm.get("promoted_to")
    if existing_promoted_to and not force:
        raise SpecError(
            f"Spec '{source.id}' was already promoted to '{existing_promoted_to}'. "
            "Pass --force to promote it again."
        )

    effective_title = (title or source.title).strip() or source.title
    effective_authors = authors if authors else (list(source.authors) if source.authors else None)

    target = create_spec(
        config,
        cwd,
        kind=to_kind,
        title=effective_title,
        epic_id=epic_id,
        depends_on=depends_on,
        version=version,
        authors=effective_authors,
        explicit_id=explicit_id,
        locale=locale,
    )

    now_str = datetime.now().strftime("%Y-%m-%d %H:%M")

    # 1. Enrich target primary file with promoted_from + Origin reference
    target_text = target.primary_file.read_text(encoding="utf-8")
    target_fm, target_body = parse_frontmatter(target_text)
    try:
        rel_source = source.primary_file.relative_to(cwd).as_posix()
    except ValueError:
        rel_source = source.primary_file.name

    origin_block = (
        f"\n## Origin\n\n"
        f"> Promoted from `{source.id}` ([{rel_source}]({rel_source})) on {now_str}.\n"
    )
    if target_fm is not None:
        target_fm["promoted_from"] = source.id
        target_fm["updated"] = now_str
        dumped_target = yaml.safe_dump(target_fm, sort_keys=False, allow_unicode=True).strip()
        sep = "" if target_body.endswith("\n") else "\n"
        target.primary_file.write_text(
            f"---\n{dumped_target}\n---\n{target_body}{sep}{origin_block}",
            encoding="utf-8",
        )

    # 2. Update source frontmatter (promoted_to + complete status) and append callout
    complete_status = next(
        (name for name, defn in config.statuses.definitions.items() if defn.category == "complete"),
        "done",
    )
    source_fm["status"] = complete_status
    source_fm["promoted_to"] = target.id
    source_fm["updated"] = now_str
    dumped_source = yaml.safe_dump(source_fm, sort_keys=False, allow_unicode=True).strip()

    try:
        rel_target = target.primary_file.relative_to(cwd).as_posix()
    except ValueError:
        rel_target = target.primary_file.name

    callout = f"\n> Promoted to `{target.id}` ([{rel_target}]({rel_target})) on {now_str}.\n"
    src_sep = "" if source_body.endswith("\n") else "\n"
    source.primary_file.write_text(
        f"---\n{dumped_source}\n---\n{source_body}{src_sep}{callout}",
        encoding="utf-8",
    )

    updated_source, src_err = _parse_spec_file(source.primary_file, source.path)
    updated_target, tgt_err = _parse_spec_file(target.primary_file, target.path)
    if src_err is not None or updated_source is None:
        raise SpecError(f"Updated source spec '{source.id}' failed validation: {src_err}")
    if tgt_err is not None or updated_target is None:
        raise SpecError(f"Promoted target spec '{target.id}' failed validation: {tgt_err}")
    return updated_source, updated_target


_FM_STATUS_LINE_RE = re.compile(r"^([ \t]*status[ \t]*:[ \t]*)(.*)$", re.MULTILINE)
_FM_UPDATED_LINE_RE = re.compile(r"^([ \t]*updated[ \t]*:[ \t]*)(.*)$", re.MULTILINE)
_FM_VERSION_LINE_RE = re.compile(r"^([ \t]*version[ \t]*:[ \t]*)(.*)$", re.MULTILINE)


def set_frontmatter_status(
    text: str,
    new_status: str,
    updated_ts: str,
    *,
    version: str | None = None,
) -> str:
    """Update `status:`, `updated:`, and optional `version:` in YAML frontmatter atomically."""
    if not text.startswith("---"):
        return text
    end_idx = text.find("\n---", 3)
    if end_idx == -1:
        return text
    fm = text[3:end_idx]
    body = text[end_idx:]

    if _FM_STATUS_LINE_RE.search(fm):
        fm = _FM_STATUS_LINE_RE.sub(rf"\g<1>{new_status}", fm, count=1)
    else:
        fm = fm.rstrip() + f"\nstatus: {new_status}"

    clean_version = version.strip() if version and version.strip() else None
    if clean_version is not None:
        if _FM_VERSION_LINE_RE.search(fm):
            fm = _FM_VERSION_LINE_RE.sub(rf"\g<1>{clean_version}", fm, count=1)
        elif _FM_STATUS_LINE_RE.search(fm):
            fm = _FM_STATUS_LINE_RE.sub(
                rf"\g<1>\g<2>\nversion: {clean_version}",
                fm,
                count=1,
            )
        else:
            fm = fm.rstrip() + f"\nversion: {clean_version}"

    if _FM_UPDATED_LINE_RE.search(fm):
        fm = _FM_UPDATED_LINE_RE.sub(rf"\g<1>'{updated_ts}'", fm, count=1)
    else:
        fm = fm.rstrip() + f"\nupdated: '{updated_ts}'"

    return "---" + fm + body


@dataclass(frozen=True)
class TransitionResult:
    """Outcome of transitioning a single specification's lifecycle status."""

    spec: SpecRecord
    previous_status: str
    status: str
    changed: bool
    requires_human_approval: bool
    roadmap_updated: bool


def transition_spec_status(
    config: ProjectConfig,
    cwd: Path,
    spec_id: str,
    new_status: str,
    *,
    version: str | None = None,
    force: bool = False,
) -> TransitionResult:
    """Validate and transition a spec's status, updating frontmatter and `specs/ROADMAP.md`."""
    target_status = new_status.strip()
    status_def = config.statuses.definitions.get(target_status)
    if status_def is None:
        allowed = ", ".join(config.statuses.definitions.keys())
        raise SpecError(f"Unknown status '{target_status}'. Allowed statuses: {allowed}.")

    specs, _ = discover_specs(config, cwd)
    spec = next((s for s in specs if s.id == spec_id), None)
    if spec is None:
        raise SpecError(f"Spec '{spec_id}' not found.")

    allowed_for_kind = config.statuses.by_kind.get(spec.kind)
    if allowed_for_kind is not None and target_status not in allowed_for_kind:
        raise SpecError(
            f"Status '{target_status}' is not allowed for kind '{spec.kind}' "
            f"(allowed: {', '.join(allowed_for_kind)})."
        )

    previous_status = spec.status
    changed = previous_status != target_status

    if changed and not force and previous_status in config.statuses.transitions:
        allowed_targets = config.statuses.transitions[previous_status]
        if target_status not in allowed_targets:
            allowed_str = ", ".join(allowed_targets) if allowed_targets else "none"
            raise SpecError(
                f"Transition '{previous_status}' -> '{target_status}' is not allowed by "
                f"statuses.transitions (allowed: {allowed_str}). Pass --force to override."
            )

    if status_def.requires_no_ambiguity and not force:
        from spechatch.clarify import audit_spec_clarity

        clarity = audit_spec_clarity(config, cwd, spec.id)
        if clarity.markers:
            raise SpecError(
                f"Cannot transition '{spec.id}' to '{target_status}': "
                f"{len(clarity.markers)} unresolved [NEEDS CLARIFICATION] marker(s) remain. "
                f"Resolve with 'spechatch clarify {spec.id}' or pass --force."
            )

    if target_status == "done" and config.verify.block_stale_done and not force:
        stale_map = compute_upstream_invalidation(specs, depth=config.verify.invalidation_depth)
        stale_deps = stale_map.get(spec.id, [])
        if stale_deps:
            deps_str = ", ".join(stale_deps)
            raise SpecError(
                f"Cannot transition '{spec.id}' to 'done': upstream dependency hash(es) changed "
                f"({deps_str}). Review changes and run 'spechatch revalidate {spec.id}' first "
                "(or pass --force)."
            )

    clean_version = version.strip() if version and version.strip() else None
    version_changed = clean_version is not None and clean_version != spec.version

    if changed or version_changed:
        now_str = datetime.now().strftime("%Y-%m-%d %H:%M")
        raw = spec.primary_file.read_text(encoding="utf-8")
        updated_text = set_frontmatter_status(
            raw,
            target_status,
            now_str,
            version=clean_version,
        )
        if target_status in ("approved", "in_progress") and spec.depends_on:
            by_id = {s.id: s for s in specs}
            merged_hashes = dict(spec.upstream_hashes)
            added_any = False
            for dep_id in spec.depends_on:
                if dep_id not in merged_hashes and dep_id in by_id and by_id[dep_id].content_hash:
                    merged_hashes[dep_id] = by_id[dep_id].content_hash
                    added_any = True
            if added_any:
                updated_text = set_frontmatter_upstream_hashes(updated_text, merged_hashes, now_str)
        spec.primary_file.write_text(updated_text, encoding="utf-8", newline="\n")

    updated_spec, parse_err = _parse_spec_file(spec.primary_file, spec.path)
    if parse_err is not None or updated_spec is None:
        raise SpecError(f"Updated spec '{spec.id}' failed validation: {parse_err}")

    from spechatch.roadmap import sync_roadmap

    _, roadmap_changed, _ = sync_roadmap(config, cwd, dry_run=False)

    return TransitionResult(
        spec=updated_spec,
        previous_status=previous_status,
        status=updated_spec.status,
        changed=changed,
        requires_human_approval=status_def.requires_human_approval,
        roadmap_updated=roadmap_changed,
    )


def compute_upstream_invalidation(
    specs: list[SpecRecord],
    *,
    depth: str = "direct",
) -> dict[str, list[str]]:
    """Return `{spec_id: [stale_upstream_ids...]}` for specs whose `depends_on` hashes diverged."""
    by_id: dict[str, SpecRecord] = {s.id: s for s in specs}
    dependents: dict[str, list[str]] = {}
    for s in specs:
        for dep_id in s.depends_on:
            dependents.setdefault(dep_id, []).append(s.id)

    stale: dict[str, set[str]] = {}
    for s in specs:
        if not s.upstream_hashes or not s.depends_on:
            continue
        for dep_id in s.depends_on:
            recorded = s.upstream_hashes.get(dep_id)
            upstream = by_id.get(dep_id)
            if recorded and upstream is not None and upstream.content_hash != recorded:
                stale.setdefault(s.id, set()).add(dep_id)

    if depth == "transitive" and stale:
        queue = list(stale.keys())
        visited: set[str] = set(queue)
        while queue:
            cur = queue.pop(0)
            for child_id in dependents.get(cur, []):
                stale.setdefault(child_id, set()).add(cur)
                if child_id not in visited:
                    visited.add(child_id)
                    queue.append(child_id)

    return {sid: sorted(deps) for sid, deps in sorted(stale.items()) if deps}


def set_frontmatter_upstream_hashes(
    text: str,
    upstream_hashes: dict[str, str],
    updated_ts: str,
) -> str:
    """Update `upstream_hashes` and `updated` in YAML frontmatter cleanly."""
    match = _FRONTMATTER_RE.match(text)
    if not match:
        raise SpecError("Cannot update upstream_hashes: missing YAML frontmatter.")
    fm = yaml.safe_load(match.group(1))
    if not isinstance(fm, dict):
        raise SpecError("Cannot update upstream_hashes: frontmatter is not a YAML mapping.")
    if upstream_hashes:
        fm["upstream_hashes"] = dict(sorted(upstream_hashes.items()))
    else:
        fm.pop("upstream_hashes", None)
    fm["updated"] = updated_ts
    body = text[match.end() :]
    dumped = yaml.safe_dump(
        fm, sort_keys=False, default_flow_style=False, allow_unicode=True
    ).strip()
    return f"---\n{dumped}\n---\n{body}"


def revalidate_spec(
    config: ProjectConfig,
    cwd: Path,
    spec_id: str,
) -> tuple[SpecRecord, dict[str, str]]:
    """Refresh `upstream_hashes` on `spec_id` to current `depends_on` content hashes."""
    specs, _ = discover_specs(config, cwd)
    by_id = {s.id: s for s in specs}
    spec = by_id.get(spec_id)
    if spec is None:
        raise SpecError(f"Spec '{spec_id}' not found.")

    refreshed: dict[str, str] = {}
    for dep_id in spec.depends_on:
        upstream = by_id.get(dep_id)
        if upstream is not None and upstream.content_hash:
            refreshed[dep_id] = upstream.content_hash

    now_str = datetime.now().strftime("%Y-%m-%d %H:%M")
    raw = spec.primary_file.read_text(encoding="utf-8")
    updated_text = set_frontmatter_upstream_hashes(raw, refreshed, now_str)
    spec.primary_file.write_text(updated_text, encoding="utf-8", newline="\n")

    updated_spec, parse_err = _parse_spec_file(spec.primary_file, spec.path)
    if parse_err is not None or updated_spec is None:
        raise SpecError(f"Revalidated spec '{spec.id}' failed validation: {parse_err}")
    return updated_spec, refreshed
