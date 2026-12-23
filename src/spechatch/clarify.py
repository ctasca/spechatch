"""Deterministic SDD Clarify ambiguity audit, Q&A resolution, and status transition (`spechatch clarify`)."""

from __future__ import annotations

import re
from datetime import datetime
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, Field

from spechatch.config import ProjectConfig
from spechatch.specs import SpecRecord, discover_specs

_CLARIFICATION_RE = re.compile(r"\[NEEDS CLARIFICATION(?:\s*:\s*([^\]]*))?\]", re.IGNORECASE)
_INLINE_CODE_RE = re.compile(r"`[^`]*`")
_TBD_TODO_RE = re.compile(r"\b(TBD|TODO)\b")
_AC_LINE_RE = re.compile(r"^\s*-\s*\[[ xX]\]\s+\*\*(?:I)?AC-([^*]+)\*\*:?\s*(.*)$")
_VAGUE_TERMS_RE = re.compile(
    r"\b(fast|quickly|easy|easily|appropriate|appropriately|user-friendly|intuitive|"
    r"handle properly|properly handled|reasonable|reasonably|efficient|efficiently|etc\.)\b",
    re.IGNORECASE,
)
_OUT_OF_SCOPE_RE = re.compile(
    r"^#{2,4}\s+.*("
    r"out of scope|non-goals|"
    r"außerhalb des umfangs|nicht-ziele|"
    r"fuera de alcance|exclusiones|"
    r"hors périmètre|hors perimetre|"
    r"fuori ambito|esclusioni"
    r")",
    re.IGNORECASE | re.MULTILINE,
)
_STATUS_LINE_RE = re.compile(r"^(status\s*:\s*).*$", re.MULTILINE)
_UPDATED_LINE_RE = re.compile(r"^(updated\s*:\s*).*$", re.MULTILINE)


class ClarifyError(Exception):
    """Raised when a spec cannot be found or cannot transition to `clarified`."""


class ClarificationMarker(BaseModel):
    """Single numbered `[NEEDS CLARIFICATION...]` marker discovered in a spec."""

    index: int
    file: str
    line: int
    question: str
    raw: str


class ClarifyFinding(BaseModel):
    """Single ambiguity or completeness finding discovered during `spechatch clarify`."""

    code: str
    severity: Literal["error", "warning"]
    message: str
    file: str
    line: int | None = None


class ClarifyReport(BaseModel):
    """Structured result returned by `audit_spec_clarity()` and `apply_clarifications()`."""

    spec_id: str
    kind: str
    title: str
    status: str
    primary_file: str
    ready_for_clarified: bool
    markers: list[ClarificationMarker] = Field(default_factory=list)
    findings: list[ClarifyFinding] = Field(default_factory=list)
    resolved_count: int = 0
    transitioned_to_clarified: bool = False


def _find_spec(config: ProjectConfig, cwd: Path, spec_id: str) -> SpecRecord:
    specs, _ = discover_specs(config, cwd)
    for spec in specs:
        if spec.id == spec_id:
            return spec
    raise ClarifyError(f"Spec '{spec_id}' not found under {config.paths.specs_dir}.")


def _spec_files_to_scan(spec: SpecRecord) -> list[Path]:
    files = [spec.primary_file]
    if spec.primary_file.name == "specification.md":
        plan = spec.primary_file.parent / "plan.md"
        if plan.is_file():
            files.append(plan)
    return files


def audit_spec_clarity(config: ProjectConfig, cwd: Path, spec_id: str) -> ClarifyReport:
    """Audit a specification for ambiguities, vague ACs, and missing clarify dimensions."""
    spec = _find_spec(config, cwd, spec_id)
    scan_files = _spec_files_to_scan(spec)

    markers: list[ClarificationMarker] = []
    findings: list[ClarifyFinding] = []
    ac_count = 0

    for fpath in scan_files:
        rel_path = fpath.relative_to(cwd).as_posix()
        text = fpath.read_text(encoding="utf-8")
        in_code_block = False

        for lineno, line in enumerate(text.splitlines(), start=1):
            stripped = line.strip()
            if stripped.startswith("```"):
                in_code_block = not in_code_block
                continue
            if in_code_block:
                continue

            prose_line = _INLINE_CODE_RE.sub("", line)

            for match in _CLARIFICATION_RE.finditer(prose_line):
                q = (match.group(1) or "").strip() or "Clarification required"
                markers.append(
                    ClarificationMarker(
                        index=len(markers) + 1,
                        file=rel_path,
                        line=lineno,
                        question=q,
                        raw=match.group(0),
                    )
                )
                findings.append(
                    ClarifyFinding(
                        code="needs_clarification",
                        severity="error",
                        message=f"Unresolved marker #{len(markers)}: {q}",
                        file=rel_path,
                        line=lineno,
                    )
                )

            if _TBD_TODO_RE.search(prose_line) and not _CLARIFICATION_RE.search(prose_line):
                findings.append(
                    ClarifyFinding(
                        code="tbd_or_todo",
                        severity="warning",
                        message="Found 'TBD'/'TODO' placeholder; replace with a concrete decision or [NEEDS CLARIFICATION: ...].",
                        file=rel_path,
                        line=lineno,
                    )
                )

            ac_match = _AC_LINE_RE.match(line)
            if ac_match:
                ac_count += 1
                ac_id = ac_match.group(1).rstrip(": ").strip()
                ac_body = ac_match.group(2)
                upper_body = ac_body.upper()
                missing_clauses = [kw for kw in ("GIVEN", "WHEN", "THEN") if kw not in upper_body]
                if missing_clauses:
                    findings.append(
                        ClarifyFinding(
                            code="ac_missing_bdd_clauses",
                            severity="warning",
                            message=(
                                f"AC-{ac_id} is missing BDD clause(s): {', '.join(missing_clauses)} "
                                "(expected GIVEN / WHEN / THEN)."
                            ),
                            file=rel_path,
                            line=lineno,
                        )
                    )
                vague = _VAGUE_TERMS_RE.findall(ac_body)
                if vague:
                    terms = ", ".join(sorted({v.lower() for v in vague}))
                    findings.append(
                        ClarifyFinding(
                            code="ac_vague_language",
                            severity="warning",
                            message=(
                                f"AC-{ac_id} contains vague/untestable wording ({terms}); "
                                "replace with a measurable, observable outcome."
                            ),
                            file=rel_path,
                            line=lineno,
                        )
                    )

    primary_rel = spec.primary_file.relative_to(cwd).as_posix()
    primary_text = spec.primary_file.read_text(encoding="utf-8")

    tests_required = (
        spec.tests_required
        if spec.tests_required is not None
        else (spec.kind in config.tests.required)
    )
    if tests_required and ac_count == 0:
        findings.append(
            ClarifyFinding(
                code="missing_acceptance_criteria",
                severity="error",
                message="No numbered Acceptance Criteria ('- [ ] **AC-1:** ...') found.",
                file=primary_rel,
            )
        )

    if spec.kind in ("spec", "epic") and not _OUT_OF_SCOPE_RE.search(primary_text):
        findings.append(
            ClarifyFinding(
                code="missing_out_of_scope",
                severity="warning",
                message="No 'Out of Scope' / 'Non-Goals' section found; explicit non-goals prevent scope creep.",
                file=primary_rel,
            )
        )

    has_errors = any(f.severity == "error" for f in findings)
    return ClarifyReport(
        spec_id=spec.id,
        kind=spec.kind,
        title=spec.title,
        status=spec.status,
        primary_file=primary_rel,
        ready_for_clarified=not has_errors and len(markers) == 0,
        markers=markers,
        findings=findings,
    )


def _append_clarifications_log(text: str, qa_pairs: list[tuple[str, str]], today: str) -> str:
    entries = [f"- **Q:** {q}\n  **A ({today}):** {a}" for q, a in qa_pairs]
    block = "\n".join(entries)
    if re.search(r"^##\s+Clarifications\s*$", text, re.MULTILINE):
        return text.rstrip() + "\n" + block + "\n"
    return text.rstrip() + "\n\n## Clarifications\n\n" + block + "\n"


def _set_frontmatter_status(text: str, new_status: str, updated_ts: str) -> str:
    if not text.startswith("---"):
        return text
    end_idx = text.find("\n---", 3)
    if end_idx == -1:
        return text
    fm = text[3:end_idx]
    body = text[end_idx:]

    if _STATUS_LINE_RE.search(fm):
        fm = _STATUS_LINE_RE.sub(rf"\g<1>{new_status}", fm, count=1)
    else:
        fm = fm.rstrip() + f"\nstatus: {new_status}"

    if _UPDATED_LINE_RE.search(fm):
        fm = _UPDATED_LINE_RE.sub(rf"\g<1>'{updated_ts}'", fm, count=1)
    else:
        fm = fm.rstrip() + f"\nupdated: '{updated_ts}'"

    return "---" + fm + body


def apply_clarifications(
    config: ProjectConfig,
    cwd: Path,
    spec_id: str,
    *,
    answers: dict[int, str] | None = None,
    mark_clarified: bool = False,
) -> ClarifyReport:
    """Resolve numbered `[NEEDS CLARIFICATION...]` markers, log Q&A, and optionally mark `clarified`."""
    initial = audit_spec_clarity(config, cwd, spec_id)
    spec = _find_spec(config, cwd, spec_id)

    resolved_count = 0
    qa_pairs: list[tuple[str, str]] = []
    answer_map = answers or {}

    if answer_map:
        unknown_indices = sorted(idx for idx in answer_map if idx < 1 or idx > len(initial.markers))
        if unknown_indices:
            raise ClarifyError(
                f"Invalid marker index(es) {unknown_indices}; "
                f"spec '{spec_id}' has {len(initial.markers)} clarification marker(s)."
            )

        # Group markers to resolve by file and replace from bottom-to-top per file
        by_file: dict[str, list[ClarificationMarker]] = {}
        for marker in initial.markers:
            if marker.index in answer_map:
                by_file.setdefault(marker.file, []).append(marker)

        for rel_file, file_markers in by_file.items():
            fpath = cwd / rel_file
            lines = fpath.read_text(encoding="utf-8").splitlines(keepends=True)
            for marker in sorted(file_markers, key=lambda m: m.line, reverse=True):
                ans = answer_map[marker.index].strip()
                if not ans:
                    raise ClarifyError(f"Answer for marker #{marker.index} cannot be empty.")
                line_idx = marker.line - 1
                if 0 <= line_idx < len(lines) and marker.raw in lines[line_idx]:
                    lines[line_idx] = lines[line_idx].replace(marker.raw, ans, 1)
                    resolved_count += 1
                    qa_pairs.append((marker.question, ans))
            fpath.write_text("".join(lines), encoding="utf-8", newline="\n")

        if qa_pairs:
            today = datetime.now().strftime("%Y-%m-%d")
            primary_text = spec.primary_file.read_text(encoding="utf-8")
            updated_text = _append_clarifications_log(primary_text, qa_pairs, today)
            spec.primary_file.write_text(updated_text, encoding="utf-8", newline="\n")

    re_audit = audit_spec_clarity(config, cwd, spec_id)
    re_audit.resolved_count = resolved_count

    if mark_clarified:
        if not re_audit.ready_for_clarified:
            raise ClarifyError(
                f"Spec '{spec_id}' still has {len(re_audit.markers)} unresolved clarification "
                f"marker(s) or blocking findings; resolve them before marking clarified."
            )
        now_ts = datetime.now().strftime("%Y-%m-%d %H:%M")
        primary_text = spec.primary_file.read_text(encoding="utf-8")
        new_text = _set_frontmatter_status(primary_text, "clarified", now_ts)
        spec.primary_file.write_text(new_text, encoding="utf-8", newline="\n")
        re_audit = audit_spec_clarity(config, cwd, spec_id)
        re_audit.resolved_count = resolved_count
        re_audit.transitioned_to_clarified = True

    return re_audit
