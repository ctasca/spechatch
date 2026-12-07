"""Spec template conformance inspector (`spechatch inspect`)."""

from __future__ import annotations

import re
from pathlib import Path
from typing import Literal

import yaml
from pydantic import BaseModel, Field

from spechatch.config import ProjectConfig
from spechatch.i18n import normalize_locale
from spechatch.specs import SpecRecord, discover_specs
from spechatch.templates import TemplateContext, render_spec_artifacts

_H2_RE = re.compile(r"^##\s+(.+?)\s*$")
_LEADING_NUM_RE = re.compile(r"^\d+(?:\.\d+)*\.?\s*[-—:]?\s*")
_TRAILING_PAREN_RE = re.compile(r"\s*\([^)]*\)\s*$")
_ANGLE_PLACEHOLDER_RE = re.compile(r"<[a-z][a-z0-9 _-]{2,40}>")
_REQUIRED_FRONTMATTER_KEYS: tuple[str, ...] = (
    "id",
    "kind",
    "title",
    "status",
    "created",
    "updated",
)
_TERMINAL_STATUSES: frozenset[str] = frozenset({"done", "archived", "rejected", "deprecated"})


class InspectError(Exception):
    """Raised when `spechatch inspect` arguments or spec IDs are invalid."""


class InspectFinding(BaseModel):
    """Single template conformance issue discovered on a spec."""

    spec_id: str
    kind: str
    code: str
    severity: Literal["error", "warning"]
    message: str
    file: str
    expected: str | None = None
    found: str | None = None


class SpecInspectResult(BaseModel):
    """Conformance inspection summary for a single specification."""

    spec_id: str
    kind: str
    title: str
    status: str
    conforms: bool
    findings: list[InspectFinding] = Field(default_factory=list)


class InspectReport(BaseModel):
    """Aggregate template conformance report returned by `inspect_specs()`."""

    project: str
    locale: str
    passed: bool
    strict: bool = False
    specs_inspected: int = 0
    non_conforming_count: int = 0
    results: list[SpecInspectResult] = Field(default_factory=list)


def _strip_frontmatter(text: str) -> tuple[dict[str, object], str]:
    if not text.startswith("---"):
        return {}, text
    end_idx = text.find("\n---", 3)
    if end_idx == -1:
        return {}, text
    raw_fm = text[3:end_idx]
    body = text[end_idx + 4 :]
    try:
        parsed = yaml.safe_load(raw_fm)
    except yaml.YAMLError:
        parsed = {}
    return (parsed if isinstance(parsed, dict) else {}), body


def _normalize_h2(raw_heading: str) -> str:
    cleaned = raw_heading.strip().strip("#").strip()
    cleaned = _LEADING_NUM_RE.sub("", cleaned).strip()
    cleaned = _TRAILING_PAREN_RE.sub("", cleaned).strip()
    cleaned = re.sub(r"\s+", " ", cleaned)
    return cleaned.lower()


def _extract_h2_headings(text: str) -> list[tuple[str, str]]:
    """Return list of `(raw_heading, normalized_heading)` outside frontmatter & code blocks."""
    _, body = _strip_frontmatter(text)
    headings: list[tuple[str, str]] = []
    in_code = False
    for line in body.splitlines():
        if line.strip().startswith("```"):
            in_code = not in_code
            continue
        if in_code:
            continue
        m = _H2_RE.match(line)
        if m:
            raw = m.group(1).strip()
            headings.append((raw, _normalize_h2(raw)))
    return headings


def _extract_template_placeholder_lines(template_text: str) -> set[str]:
    """Return non-structural template body lines that signal unfilled boilerplate if left verbatim."""
    _, body = _strip_frontmatter(template_text)
    placeholders: set[str] = set()
    in_code = False
    for line in body.splitlines():
        stripped = line.strip()
        if stripped.startswith("```"):
            in_code = not in_code
            continue
        if in_code or not stripped:
            continue
        if stripped.startswith("#") or stripped in {"---", "***", "___"}:
            continue
        # Ignore short structural bullets like "- [ ] **T1:**" without angle brackets
        if len(stripped) >= 12 or _ANGLE_PLACEHOLDER_RE.search(stripped):
            placeholders.add(stripped)
    return placeholders


def _is_terminal_status(config: ProjectConfig, status: str) -> bool:
    defn = config.statuses.definitions.get(status)
    if defn is not None:
        return defn.category in ("complete", "closed")
    return status in _TERMINAL_STATUSES


def _inspect_single_spec(
    config: ProjectConfig,
    cwd: Path,
    spec: SpecRecord,
    *,
    locale: str,
    strict: bool,
) -> SpecInspectResult:
    findings: list[InspectFinding] = []
    dummy_ctx = TemplateContext(
        id=spec.id,
        kind=spec.kind,
        title=spec.title,
        status=spec.status,
        created="2026-01-01 00:00",
        updated="2026-01-01 00:00",
        tests_required=bool(spec.tests_required),
    )
    expected_artifacts = render_spec_artifacts(config, cwd, dummy_ctx, locale=locale)

    # Map artifact key -> (actual_path, expected_template_text)
    artifact_pairs: list[tuple[Path, str, bool]] = []
    if "" in expected_artifacts:
        artifact_pairs.append((spec.primary_file, expected_artifacts[""], True))
    else:
        spec_dir = spec.primary_file.parent
        for idx, (art_name, tmpl_text) in enumerate(expected_artifacts.items()):
            art_path = spec_dir / art_name
            is_primary = art_path == spec.primary_file or idx == 0
            if not art_path.is_file():
                rel = art_path.relative_to(cwd).as_posix()
                findings.append(
                    InspectFinding(
                        spec_id=spec.id,
                        kind=spec.kind,
                        code="missing_artifact",
                        severity="error",
                        message=f"Required template artifact `{art_name}` is missing.",
                        file=rel,
                        expected=art_name,
                    )
                )
            else:
                artifact_pairs.append((art_path, tmpl_text, is_primary))

    for art_path, tmpl_text, is_primary in artifact_pairs:
        rel = art_path.relative_to(cwd).as_posix()
        actual_text = art_path.read_text(encoding="utf-8")

        # 1. Frontmatter completeness on primary file
        if is_primary:
            fm, _ = _strip_frontmatter(actual_text)
            tmpl_fm, _ = _strip_frontmatter(tmpl_text)
            required_keys = [k for k in _REQUIRED_FRONTMATTER_KEYS if k in tmpl_fm]
            if not required_keys:
                required_keys = list(_REQUIRED_FRONTMATTER_KEYS)
            for key in required_keys:
                if key not in fm or fm[key] in (None, ""):
                    findings.append(
                        InspectFinding(
                            spec_id=spec.id,
                            kind=spec.kind,
                            code="missing_frontmatter_key",
                            severity="error",
                            message=f"Missing required frontmatter key `{key}`.",
                            file=rel,
                            expected=key,
                        )
                    )

        # 2. Required H2 sections from template
        expected_h2 = _extract_h2_headings(tmpl_text)
        actual_h2_norm = {norm for _, norm in _extract_h2_headings(actual_text)}
        for raw_h2, norm_h2 in expected_h2:
            if norm_h2 not in actual_h2_norm:
                findings.append(
                    InspectFinding(
                        spec_id=spec.id,
                        kind=spec.kind,
                        code="missing_section",
                        severity="error",
                        message=f"Missing required template section `## {raw_h2}`.",
                        file=rel,
                        expected=f"## {raw_h2}",
                    )
                )

        # 3. Unfilled template boilerplate lines
        tmpl_placeholders = _extract_template_placeholder_lines(tmpl_text)
        if tmpl_placeholders:
            _, actual_body = _strip_frontmatter(actual_text)
            in_code = False
            for line in actual_body.splitlines():
                stripped = line.strip()
                if stripped.startswith("```"):
                    in_code = not in_code
                    continue
                if in_code or not stripped:
                    continue
                if stripped in tmpl_placeholders:
                    findings.append(
                        InspectFinding(
                            spec_id=spec.id,
                            kind=spec.kind,
                            code="unfilled_placeholder",
                            severity="warning",
                            message=f"Unfilled template placeholder left in spec: `{stripped[:80]}`.",
                            file=rel,
                            found=stripped,
                        )
                    )

    has_error = any(f.severity == "error" for f in findings)
    has_warning = any(f.severity == "warning" for f in findings)
    conforms = not (has_error or (strict and has_warning))

    return SpecInspectResult(
        spec_id=spec.id,
        kind=spec.kind,
        title=spec.title,
        status=spec.status,
        conforms=conforms,
        findings=findings,
    )


def inspect_specs(
    config: ProjectConfig,
    cwd: Path,
    *,
    spec_id: str | None = None,
    spec_ids: list[str] | None = None,
    kind: str | None = None,
    active_only: bool = False,
    strict: bool = False,
    locale: str | None = None,
) -> InspectReport:
    """Inspect one, several, or all specifications against their configured templates."""
    effective_locale = normalize_locale(locale if locale is not None else config.locale)
    specs, _ = discover_specs(config, cwd)

    requested_ids: list[str] = []
    if spec_ids:
        requested_ids.extend(spec_ids)
    elif spec_id is not None:
        requested_ids.append(spec_id)

    if requested_ids:
        by_id = {s.id: s for s in specs}
        missing = [sid for sid in requested_ids if sid not in by_id]
        if missing:
            if len(missing) == 1:
                raise InspectError(f"Spec '{missing[0]}' not found under {config.paths.specs_dir}.")
            raise InspectError(
                f"Specs not found under {config.paths.specs_dir}: {', '.join(missing)}."
            )
        selected = [by_id[sid] for sid in requested_ids]
    else:
        selected = specs
        if kind is not None:
            selected = [s for s in selected if s.kind == kind]
        if active_only:
            selected = [s for s in selected if not _is_terminal_status(config, s.status)]

    results = [
        _inspect_single_spec(config, cwd, s, locale=effective_locale, strict=strict)
        for s in selected
    ]
    non_conforming = sum(1 for r in results if not r.conforms)
    return InspectReport(
        project=config.project,
        locale=effective_locale,
        passed=non_conforming == 0,
        strict=strict,
        specs_inspected=len(results),
        non_conforming_count=non_conforming,
        results=results,
    )
