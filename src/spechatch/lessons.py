"""Git-first retrospective Lessons Learned memory (`specs/lessons/LL-*.md`, E-0010 / 000132)."""

from __future__ import annotations

import fnmatch
import os
import re
from collections.abc import Callable
from datetime import datetime
from pathlib import Path
from typing import TYPE_CHECKING, Any, Literal

import yaml
from pydantic import BaseModel, Field, ValidationError, field_validator

from spechatch.decisions import add_standalone_decision
from spechatch.specs import discover_specs
from spechatch.templates import LessonTemplateContext, render_lesson_document
from spechatch.versioning import VersionError, detect_project_version

if TYPE_CHECKING:
    from spechatch.config import ProjectConfig

LessonStatus = Literal["active", "promoted", "retired"]
LessonSeverity = Literal["low", "medium", "high", "critical"]

_FRONTMATTER_RE = re.compile(r"\A---[ \t]*\n(.*?)\n---[ \t]*(?:\n|\Z)", re.DOTALL)
_SLUG_NON_ALNUM_RE = re.compile(r"[^a-z0-9]+")
_SEVERITY_RANK: dict[str, int] = {"critical": 4, "high": 3, "medium": 2, "low": 1}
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


class LessonError(Exception):
    """Raised on invalid lessons learned operations."""


class LessonRecord(BaseModel):
    """Structured retrospective lesson stored in `specs/lessons/LL-*.md`."""

    id: str
    title: str
    status: LessonStatus = "active"
    severity: LessonSeverity = "medium"
    source_spec: str | None = None
    scope: list[str] = Field(default_factory=list)
    tags: list[str] = Field(default_factory=list)
    error_signature: str | None = None
    promoted_to: str | None = None
    version: str | None = None
    created: str | None = None
    updated: str | None = None
    authors: list[str] = Field(default_factory=list)

    @field_validator("id", "title", mode="before")
    @classmethod
    def _strip_required_str(cls, value: Any) -> str:
        if value is None:
            raise ValueError("must be a non-empty string")
        text = str(value).strip()
        if not text:
            raise ValueError("must be a non-empty string")
        return text

    @field_validator("scope", "tags", "authors", mode="before")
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

    @field_validator(
        "source_spec",
        "error_signature",
        "promoted_to",
        "version",
        "created",
        "updated",
        mode="before",
    )
    @classmethod
    def _normalize_optional_str(cls, value: Any) -> str | None:
        if value is None:
            return None
        cleaned = str(value).strip()
        return cleaned or None

    @field_validator("error_signature")
    @classmethod
    def _validate_error_signature(cls, value: str | None) -> str | None:
        if value and value.startswith("re:"):
            pattern = value[3:]
            if not pattern:
                raise ValueError("Regex error_signature ('re:<pattern>') must not be empty.")
            try:
                re.compile(pattern)
            except re.error as exc:
                raise ValueError(f"Invalid regex in error_signature '{value}': {exc}") from exc
        return value


class LessonEntry(BaseModel):
    """Normalized lesson view loaded from disk with file path and Markdown body."""

    id: str
    file_path: str
    title: str
    status: LessonStatus = "active"
    severity: LessonSeverity = "medium"
    source_spec: str | None = None
    scope: list[str] = Field(default_factory=list)
    tags: list[str] = Field(default_factory=list)
    error_signature: str | None = None
    promoted_to: str | None = None
    version: str | None = None
    created: str | None = None
    updated: str | None = None
    authors: list[str] = Field(default_factory=list)
    body: str = ""
    matches_touched_files: bool = False


def _normalize_rel(path_str: str) -> str:
    return path_str.replace("\\", "/").lstrip("./")


def _slugify(text: str, max_len: int = 48) -> str:
    cleaned = _SLUG_NON_ALNUM_RE.sub("-", text.lower()).strip("-")
    if not cleaned:
        return "lesson"
    return cleaned[:max_len].rstrip("-") or "lesson"


def _matches_scope(rel_path: str, scope_patterns: list[str]) -> bool:
    if not scope_patterns:
        return False
    norm = _normalize_rel(rel_path)
    for raw in scope_patterns:
        pat = _normalize_rel(raw)
        if not pat:
            continue
        if pat.endswith("/**"):
            prefix = pat[:-3].rstrip("/")
            if norm == prefix or norm.startswith(f"{prefix}/"):
                return True
        if fnmatch.fnmatch(norm, pat):
            return True
        if pat.endswith("/") and norm.startswith(pat):
            return True
        if norm == pat or norm.startswith(f"{pat.rstrip('/')}/"):
            return True
    return False


def _parse_lesson_file(path: Path, cwd: Path) -> LessonEntry:
    raw = path.read_text(encoding="utf-8")
    match = _FRONTMATTER_RE.match(raw)
    if not match:
        raise LessonError(f"Lesson file '{path}' is missing YAML frontmatter.")
    try:
        fm = yaml.safe_load(match.group(1))
    except yaml.YAMLError as exc:
        raise LessonError(f"Invalid YAML frontmatter in '{path}': {exc}") from exc
    if not isinstance(fm, dict):
        raise LessonError(f"Frontmatter in '{path}' must be a YAML mapping.")
    try:
        rec = LessonRecord.model_validate(fm)
    except ValidationError as exc:
        raise LessonError(f"Invalid lesson frontmatter in '{path}': {exc}") from exc
    body = raw[match.end() :]
    try:
        rel = path.resolve().relative_to(cwd.resolve()).as_posix()
    except ValueError:
        rel = path.as_posix()
    return LessonEntry(
        id=rec.id,
        file_path=rel,
        title=rec.title,
        status=rec.status,
        severity=rec.severity,
        source_spec=rec.source_spec,
        scope=rec.scope,
        tags=rec.tags,
        error_signature=rec.error_signature,
        promoted_to=rec.promoted_to,
        version=rec.version,
        created=rec.created,
        updated=rec.updated,
        authors=rec.authors,
        body=body,
    )


def collect_lessons(
    config: ProjectConfig,
    cwd: Path,
    *,
    status: str = "active",
    severity: str | None = None,
    tag: str | None = None,
    path_filter: str | None = None,
) -> tuple[list[LessonEntry], list[str]]:
    """Collect lessons from `paths.lessons_dir`, returning `(entries, parse_errors)`."""
    lessons_root = (cwd / config.resolved_lessons_dir()).resolve()
    if not lessons_root.is_dir():
        return [], []

    entries: list[LessonEntry] = []
    errors: list[str] = []
    for md_path in sorted(lessons_root.glob("*.md")):
        if md_path.name.lower() == "readme.md":
            continue
        try:
            entry = _parse_lesson_file(md_path, cwd)
        except LessonError as exc:
            errors.append(str(exc))
            continue
        if status != "all" and entry.status != status:
            continue
        if severity and entry.severity != severity:
            continue
        if tag and tag.lower() not in {t_item.lower() for t_item in entry.tags}:
            continue
        if path_filter and not _matches_scope(path_filter, entry.scope):
            continue
        entries.append(entry)

    entries.sort(key=lambda item: item.id)
    return entries, errors


def get_lesson(lesson_id: str, config: ProjectConfig, cwd: Path) -> LessonEntry:
    """Return a single lesson by ID (case-insensitive) or raise `LessonError`."""
    target = lesson_id.strip().upper()
    lessons, _errors = collect_lessons(config, cwd, status="all")
    for item in lessons:
        if item.id.upper() == target:
            return item
    raise LessonError(f"Lesson '{lesson_id}' not found in '{config.resolved_lessons_dir()}'.")


def allocate_next_lesson_id(config: ProjectConfig, cwd: Path) -> str:
    """Allocate the next sequential lesson ID (e.g. `LL-0001`)."""
    prefix, start, pad, step = config.resolve_lesson_counter()
    lessons, _errors = collect_lessons(config, cwd, status="all")
    max_num: int | None = None
    pat = re.compile(rf"^{re.escape(prefix)}(\d+)$", re.IGNORECASE)
    for item in lessons:
        m = pat.match(item.id)
        if m:
            num = int(m.group(1))
            max_num = num if max_num is None else max(max_num, num)
    next_num = start if max_num is None else max_num + step
    return f"{prefix}{next_num:0{pad}d}"


def create_lesson(
    config: ProjectConfig,
    cwd: Path,
    *,
    title: str,
    severity: LessonSeverity = "medium",
    source_spec: str | None = None,
    scope: list[str] | None = None,
    tags: list[str] | None = None,
    error_signature: str | None = None,
    what_happened: str = "",
    root_cause: str = "",
    prevention: str = "",
    verification: str = "",
    authors: list[str] | None = None,
    locale: str | None = None,
) -> tuple[LessonEntry, Path]:
    """Allocate a new `LL-*` ID, validate frontmatter, and write the Markdown file."""
    lesson_id = allocate_next_lesson_id(config, cwd)
    now_str = datetime.now().strftime("%Y-%m-%d %H:%M")

    version: str | None = None
    try:
        version = detect_project_version(cwd).version
    except VersionError:
        version = None

    # Validate via Pydantic before writing
    try:
        validated = LessonRecord(
            id=lesson_id,
            title=title,
            status="active",
            severity=severity,
            source_spec=source_spec,
            scope=scope or [],
            tags=tags or [],
            error_signature=error_signature,
            version=version,
            created=now_str,
            updated=now_str,
            authors=authors or [],
        )
    except ValidationError as exc:
        raise LessonError(f"Invalid lesson fields: {exc}") from exc

    ctx = LessonTemplateContext(
        id=validated.id,
        title=validated.title,
        status=validated.status,
        severity=validated.severity,
        source_spec=validated.source_spec,
        scope=validated.scope,
        tags=validated.tags,
        error_signature=validated.error_signature,
        version=validated.version,
        created=now_str,
        updated=now_str,
        authors=validated.authors,
        what_happened=what_happened,
        root_cause=root_cause,
        prevention=prevention,
        verification=verification,
    )
    rendered = render_lesson_document(config, cwd, ctx, locale=locale)

    lessons_dir = (cwd / config.resolved_lessons_dir()).resolve()
    lessons_dir.mkdir(parents=True, exist_ok=True)
    slug = _slugify(validated.title)
    target_path = lessons_dir / f"{validated.id}-{slug}.md"
    target_path.write_text(rendered, encoding="utf-8")
    return _parse_lesson_file(target_path, cwd), target_path


def _update_lesson_frontmatter(
    entry: LessonEntry,
    cwd: Path,
    *,
    status: LessonStatus,
    promoted_to: str | None = None,
    append_note: str | None = None,
) -> LessonEntry:
    path = (cwd / entry.file_path).resolve()
    raw = path.read_text(encoding="utf-8")
    match = _FRONTMATTER_RE.match(raw)
    if not match:
        raise LessonError(f"Lesson file '{entry.file_path}' is missing YAML frontmatter.")
    fm = yaml.safe_load(match.group(1))
    if not isinstance(fm, dict):
        raise LessonError(f"Frontmatter in '{entry.file_path}' must be a YAML mapping.")
    now_str = datetime.now().strftime("%Y-%m-%d %H:%M")
    fm["status"] = status
    fm["updated"] = now_str
    if promoted_to is not None:
        fm["promoted_to"] = promoted_to

    body = raw[match.end() :]
    if append_note:
        body = body.rstrip() + f"\n\n> {append_note}\n"

    dumped = yaml.safe_dump(
        fm, sort_keys=False, default_flow_style=False, allow_unicode=True
    ).strip()
    path.write_text(f"---\n{dumped}\n---\n{body}", encoding="utf-8")
    return _parse_lesson_file(path, cwd)


def retire_lesson(
    lesson_id: str,
    config: ProjectConfig,
    cwd: Path,
    *,
    reason: str | None = None,
) -> LessonEntry:
    """Transition a lesson to `retired` with an optional rationale note."""
    entry = get_lesson(lesson_id, config, cwd)
    note = f"Retired on {datetime.now().strftime('%Y-%m-%d')}: {reason.strip()}" if reason else None
    return _update_lesson_frontmatter(entry, cwd, status="retired", append_note=note)


def _extract_section_text(body: str, heading_prefix: str) -> str:
    lines = body.splitlines()
    collecting = False
    collected: list[str] = []
    for line in lines:
        stripped = line.strip()
        if stripped.startswith("## "):
            if collecting:
                break
            if heading_prefix.lower() in stripped.lower():
                collecting = True
            continue
        if collecting:
            collected.append(line)
    return "\n".join(collected).strip()


def promote_lesson(
    lesson_id: str,
    config: ProjectConfig,
    cwd: Path,
    *,
    to: Literal["rule", "decision"],
    yes: bool = False,
    interactive_confirm: Callable[[str], bool] | None = None,
) -> tuple[LessonEntry, Path]:
    """Promote an `LL-*` lesson into an `.agents/rules/` rule or `DEC-*` decision.

    Requires `yes=True` or an explicit `interactive_confirm(prompt) -> True` callback.
    """
    entry = get_lesson(lesson_id, config, cwd)
    if entry.status == "promoted":
        raise LessonError(
            f"Lesson '{entry.id}' is already promoted to '{entry.promoted_to or 'unknown'}'."
        )

    slug = _slugify(entry.title)
    if to == "rule":
        target_rel = f".agents/rules/lesson-{slug}.md"
        prompt = f"Promote {entry.id} into rule '{target_rel}'?"
    else:
        target_rel = f"{config.resolved_decisions_dir()}/DEC-*.md"
        prompt = f"Promote {entry.id} into an architectural decision in '{config.resolved_decisions_dir()}'?"

    if not yes:
        if interactive_confirm is None or not interactive_confirm(prompt):
            raise LessonError(
                f"Promotion of '{entry.id}' to {to} requires explicit confirmation. "
                "Pass --yes to confirm writing the target artifact."
            )

    prevention = _extract_section_text(entry.body, "3.") or entry.title
    root_cause = _extract_section_text(entry.body, "2.") or entry.title

    if to == "decision":
        specs, _ = discover_specs(config, cwd)
        known_ids = {s.id for s in specs}
        specs_list = (
            [entry.source_spec] if entry.source_spec and entry.source_spec in known_ids else []
        )
        decision_entry = add_standalone_decision(
            config,
            cwd,
            specs,
            choice=entry.title,
            reason=f"{root_cause}\n\nPrevention: {prevention}",
            rejected=[],
            scope=entry.scope,
            linked_specs=specs_list,
            authors=entry.authors,
        )
        promoted_ref = decision_entry.id
        target_path = (
            cwd / (decision_entry.file_path or config.resolved_decisions_dir())
        ).resolve()
    else:
        rules_dir = (cwd / ".agents" / "rules").resolve()
        rules_dir.mkdir(parents=True, exist_ok=True)
        target_path = rules_dir / f"lesson-{slug}.md"
        scope_block = (
            "\n".join(f"  - {pat}" for pat in entry.scope) if entry.scope else '  - "**/*"'
        )
        rule_md = (
            f"<!-- promoted-from: {entry.id} -->\n\n"
            f"# {entry.title}\n\n"
            f"Promoted from retrospective lesson `{entry.id}` (`{entry.file_path}`).\n\n"
            f"## Scope\n"
            f"{scope_block}\n\n"
            f"## Rule\n\n"
            f"{prevention}\n"
        )
        target_path.write_text(rule_md, encoding="utf-8")
        promoted_ref = target_path.resolve().relative_to(cwd.resolve()).as_posix()

    updated = _update_lesson_frontmatter(
        entry,
        cwd,
        status="promoted",
        promoted_to=promoted_ref,
        append_note=f"Promoted to `{promoted_ref}` on {datetime.now().strftime('%Y-%m-%d')}.",
    )
    return updated, target_path


def match_lessons_for_files(
    lessons: list[LessonEntry],
    touched_files: list[str] | None = None,
    *,
    limit: int = 5,
) -> list[LessonEntry]:
    """Rank and return top-N active lessons, prioritizing `touched_files` scope matches."""
    files = [_normalize_rel(f) for f in (touched_files or []) if f.strip()]
    scored: list[tuple[int, int, str, LessonEntry]] = []
    for item in lessons:
        if item.status != "active":
            continue
        matched = bool(files) and any(_matches_scope(f, item.scope) for f in files)
        # If touched_files is supplied, include matched scoped lessons and repo-wide (unscoped) lessons
        if files and item.scope and not matched:
            continue
        copy = item.model_copy(update={"matches_touched_files": matched})
        scored.append((1 if matched else 0, _SEVERITY_RANK.get(item.severity, 1), item.id, copy))

    scored.sort(key=lambda row: (-row[0], -row[1], row[2]))
    return [row[3] for row in scored[:limit]]


def _collect_repo_files(cwd: Path) -> list[str]:
    files: list[str] = []
    root = cwd.resolve()
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = [d for d in dirnames if d not in _SKIP_DIRS]
        base = Path(dirpath)
        for fname in filenames:
            try:
                rel = (base / fname).relative_to(root).as_posix()
            except ValueError:
                continue
            files.append(rel)
    return files


def match_error_signature(signature: str, text: str) -> bool:
    """Deterministically match an `error_signature` (substring or `re:<pattern>`) against text."""
    sig = signature.strip()
    if not sig or not text:
        return False
    if sig.startswith("re:"):
        pattern = sig[3:]
        if not pattern:
            return False
        try:
            return re.search(pattern, text, re.IGNORECASE) is not None
        except re.error:
            return False
    return sig.lower() in text.lower()


def find_dead_lesson_scopes(lessons: list[LessonEntry], cwd: Path) -> list[tuple[LessonEntry, str]]:
    """Return `(lesson, glob_pattern)` pairs for active lessons whose `scope:` matches 0 files."""
    active_scoped = [item for item in lessons if item.status == "active" and item.scope]
    if not active_scoped:
        return []
    repo_files = _collect_repo_files(cwd)
    dead: list[tuple[LessonEntry, str]] = []
    for item in active_scoped:
        for pat in item.scope:
            if not any(_matches_scope(rel, [pat]) for rel in repo_files):
                dead.append((item, pat))
    return dead
