"""Deterministic, zero-LLM spec comprehension engine (`spechatch understand`)."""

from __future__ import annotations

import re
import subprocess
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, Field

from spechatch.config import ProjectConfig
from spechatch.hatch import _extractor_by_extension, _is_in_test_dir, _read_text_safe
from spechatch.links import ExternalLink
from spechatch.specs import SpecRecord, discover_specs, parse_frontmatter

AudienceMode = Literal["technical", "non-technical"]
OutputFormat = Literal["text", "markdown", "json"]

_HEADING_RE = re.compile(r"^(#{1,6})\s+(.+?)\s*$")
_AC_LINE_RE = re.compile(
    r"^\s*-\s*\[([ xX])\]\s*(?:\*\*)?(AC-\d+):?(?:\*\*)?\s*(.+?)\s*$",
    re.MULTILINE,
)
_THEN_RE = re.compile(r"(?:\*\*)?\bTHEN\b(?:\*\*)?[:\s]+(.+)", re.IGNORECASE)
_MD_LINK_RE = re.compile(r"\[([^\]]+)\]\([^)]+\)")
_CODE_SPAN_RE = re.compile(r"`([^`]+)`")
_BOLD_RE = re.compile(r"\*\*([^*]+)\*\*")
_TEST_FN_RE = re.compile(
    r"(?:^\s*(?:async\s+)?def\s+test_[A-Za-z0-9_]+\s*\(|"
    r"^\s*(?:it|test)\s*\(|"
    r"^\s*func\s+Test[A-Za-z0-9_]*\s*\(|"
    r"^\s*#\[(?:tokio::)?test\]|"
    r"^\s*public\s+function\s+test[A-Za-z0-9_]*\s*\()",
    re.MULTILINE,
)


class UnderstandError(Exception):
    """Raised when `spechatch understand` cannot resolve a requested spec ID."""


class CommitEvidence(BaseModel):
    """Single Git commit associated with a specification or epic."""

    sha: str
    date: str
    author: str
    subject: str
    files_changed: int = 0
    insertions: int = 0
    deletions: int = 0
    files: list[str] = Field(default_factory=list)


class AcceptanceCriterionSummary(BaseModel):
    """Single Acceptance Criterion extracted from a specification document."""

    id: str
    checked: bool
    text: str
    outcome: str


class ChildSpecSummary(BaseModel):
    """Rolled-up summary of a child spec linked to an Epic."""

    id: str
    kind: str
    title: str
    status: str
    closed_reason: str | None = None
    version: str | None = None
    invariant: bool = False
    ac_done: int = 0
    ac_total: int = 0
    summary: str = ""


class TestFileSummary(BaseModel):
    """Linked or Git-attributed test file with deterministic test function count."""

    path: str
    test_count: int = 0


class CodeSurfaceSummary(BaseModel):
    """Implemented code surfaces extracted via `hatch.py` for a source file."""

    path: str
    language: str
    endpoints: list[str] = Field(default_factory=list)
    commands: list[str] = Field(default_factory=list)
    models: list[str] = Field(default_factory=list)
    public_symbols: list[str] = Field(default_factory=list)


class UnderstandingReport(BaseModel):
    """Structured comprehension evidence bundle for a spec, epic, bugfix, or hotfix."""

    id: str
    kind: str
    title: str
    status: str
    closed_reason: str | None = None
    version: str | None = None
    invariant: bool = False
    epic_id: str | None = None
    links: list[ExternalLink] = Field(default_factory=list)
    depends_on: list[str] = Field(default_factory=list)
    authors: list[str] = Field(default_factory=list)
    summary: str = ""
    plain_summary: str = ""
    plan_highlights: list[str] = Field(default_factory=list)
    tasks_done: int = 0
    tasks_total: int = 0
    acceptance_criteria: list[AcceptanceCriterionSummary] = Field(default_factory=list)
    children: list[ChildSpecSummary] = Field(default_factory=list)
    files: list[str] = Field(default_factory=list)
    contracts: list[str] = Field(default_factory=list)
    decisions: list[str] = Field(default_factory=list)
    code_surfaces: list[CodeSurfaceSummary] = Field(default_factory=list)
    tests: list[TestFileSummary] = Field(default_factory=list)
    commits: list[CommitEvidence] = Field(default_factory=list)
    total_insertions: int = 0
    total_deletions: int = 0


def _clean_plain_text(raw: str) -> str:
    """Strip Markdown formatting and inline code ticks for stakeholder-friendly prose."""
    text = _MD_LINK_RE.sub(r"\1", raw)
    text = _BOLD_RE.sub(r"\1", text)
    text = _CODE_SPAN_RE.sub(r"\1", text)
    text = re.sub(r"\s+", " ", text).strip()
    return text


def _extract_summary_from_body(body: str) -> str:
    """Extract the opening summary/intent paragraph(s) from a spec Markdown body."""
    lines = body.splitlines()
    collecting = False
    collected: list[str] = []

    for line in lines:
        stripped = line.strip()
        m_head = _HEADING_RE.match(stripped)
        if m_head:
            level = len(m_head.group(1))
            if level == 1:
                continue
            if level == 2:
                if not collecting:
                    collecting = True
                    continue
                break
            if collecting:
                break
        if collecting:
            if stripped.startswith("```"):
                break
            if stripped:
                collected.append(stripped)
            elif collected:
                # Stop after first paragraph + immediate list if already substantial
                if len(" ".join(collected)) >= 120:
                    break

    if not collected:
        # Fallback: first non-heading non-empty paragraph
        for line in lines:
            stripped = line.strip()
            if not stripped or stripped.startswith("#"):
                if collected:
                    break
                continue
            collected.append(stripped)

    return " ".join(collected).strip()


def _extract_acceptance_criteria(body: str) -> list[AcceptanceCriterionSummary]:
    """Parse numbered `AC-*` checklist items and their plain-English `THEN` outcomes."""
    items: list[AcceptanceCriterionSummary] = []
    for match in _AC_LINE_RE.finditer(body):
        checked = match.group(1).lower() == "x"
        ac_id = match.group(2)
        raw_text = match.group(3).strip()
        cleaned = _clean_plain_text(raw_text)
        m_then = _THEN_RE.search(raw_text)
        if m_then:
            outcome = _clean_plain_text(m_then.group(1))
            # Capitalize first letter for readable bullet output
            if outcome and outcome[0].islower():
                outcome = outcome[0].upper() + outcome[1:]
        else:
            outcome = cleaned
        items.append(
            AcceptanceCriterionSummary(
                id=ac_id,
                checked=checked,
                text=cleaned,
                outcome=outcome,
            )
        )
    return items


def _extract_plan_highlights(spec_path: Path) -> list[str]:
    """Extract concise bullet/heading highlights from `plan.md`, if present."""
    if not spec_path.is_dir():
        return []
    plan_file = spec_path / "plan.md"
    if not plan_file.is_file():
        return []
    try:
        text = plan_file.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return []

    highlights: list[str] = []
    in_code = False
    for line in text.splitlines():
        stripped = line.strip()
        if stripped.startswith("```"):
            in_code = not in_code
            continue
        if in_code:
            continue
        if stripped.startswith(("- ", "* ")):
            item = _clean_plain_text(stripped[2:])
            if item:
                highlights.append(item)
                if len(highlights) >= 8:
                    break
    return highlights


def _resolve_target_record(records: list[SpecRecord], raw_id: str) -> SpecRecord:
    needle = raw_id.strip()
    if not needle:
        raise UnderstandError("Spec ID must not be empty.")
    needle_lower = needle.lower()
    for rec in records:
        if rec.id.lower() == needle_lower:
            return rec
    # Allow shorthand numeric lookup (e.g. `92` -> `000092`)
    if needle.isdigit():
        padded = needle.zfill(6)
        for rec in records:
            if rec.id == padded:
                return rec
    raise UnderstandError(f"Spec '{raw_id}' not found in workspace.")


def _collect_git_commits(cwd: Path, target_ids: list[str]) -> list[CommitEvidence]:
    """Query local Git history for commits referencing any ID in `target_ids`."""
    if not target_ids:
        return []
    escaped = "|".join(re.escape(tid) for tid in target_ids)
    # Match `(000092`, `spec 000092`, `BUG-0015`, `E-0006`, etc. as whole tokens
    grep_pattern = f"(^|[^A-Za-z0-9_-])({escaped})([^A-Za-z0-9_-]|$)"

    proc = subprocess.run(
        [
            "git",
            "log",
            "--no-merges",
            "--extended-regexp",
            "--regexp-ignore-case",
            f"--grep={grep_pattern}",
            "--date=short",
            "--format=__SPECHATCH_COMMIT__%n%h%n%ad%n%an%n%s",
            "--numstat",
        ],
        cwd=cwd,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        check=False,
    )
    if proc.returncode != 0 or not proc.stdout.strip():
        return []

    commits: list[CommitEvidence] = []
    blocks = proc.stdout.split("__SPECHATCH_COMMIT__\n")
    for block in blocks:
        raw_lines = [ln for ln in block.splitlines() if ln.strip()]
        if len(raw_lines) < 4:
            continue
        sha, date_str, author, subject = raw_lines[0], raw_lines[1], raw_lines[2], raw_lines[3]
        insertions = 0
        deletions = 0
        files: list[str] = []
        for stat_line in raw_lines[4:]:
            parts = stat_line.split("\t")
            if len(parts) < 3:
                continue
            ins_raw, del_raw, path_raw = parts[0], parts[1], parts[2]
            if ins_raw.isdigit():
                insertions += int(ins_raw)
            if del_raw.isdigit():
                deletions += int(del_raw)
            files.append(path_raw.strip())
        commits.append(
            CommitEvidence(
                sha=sha.strip(),
                date=date_str.strip(),
                author=author.strip(),
                subject=subject.strip(),
                files_changed=len(files),
                insertions=insertions,
                deletions=deletions,
                files=files,
            )
        )
    return commits


def _extract_code_surfaces(cwd: Path, rel_paths: list[str]) -> list[CodeSurfaceSummary]:
    """Run `hatch.py` language extractors on existing non-test source files."""
    ext_map = _extractor_by_extension()
    surfaces: list[CodeSurfaceSummary] = []

    for rel_str in sorted(set(rel_paths)):
        fpath = (cwd / rel_str).resolve()
        if not fpath.is_file():
            continue
        ext = fpath.suffix.lower()
        extractor = ext_map.get(ext)
        if extractor is None:
            continue
        rel_path = Path(rel_str)
        if extractor.is_test_file(fpath) or _is_in_test_dir(rel_path):
            continue
        text = _read_text_safe(fpath)
        if not text:
            continue
        extracted = extractor.extract(fpath, text)
        endpoints = [f"{ep.method} {ep.path}" for ep in extracted.endpoints]
        commands = [cmd.name for cmd in extracted.commands]
        models = [m.name for m in extracted.models]
        symbols = sorted(set(extracted.public_symbols))[:15]
        if endpoints or commands or models or symbols:
            surfaces.append(
                CodeSurfaceSummary(
                    path=rel_str,
                    language=extractor.language,
                    endpoints=endpoints,
                    commands=commands,
                    models=models,
                    public_symbols=symbols,
                )
            )
    return surfaces


def _count_linked_tests(cwd: Path, test_paths: list[str]) -> list[TestFileSummary]:
    """Count deterministic test functions across linked and Git-touched test files."""
    results: list[TestFileSummary] = []
    for rel_str in sorted(set(test_paths)):
        fpath = (cwd / rel_str).resolve()
        count = 0
        if fpath.is_file():
            text = _read_text_safe(fpath)
            if text:
                count = len(_TEST_FN_RE.findall(text))
        results.append(TestFileSummary(path=rel_str, test_count=count))
    return results


def _collect_linked_test_paths(record: SpecRecord) -> list[str]:
    paths: list[str] = []
    for entries in record.linked_tests.values():
        for entry in entries:
            cleaned = entry.strip()
            if cleaned:
                paths.append(cleaned)
    return paths


def understand_spec(
    config: ProjectConfig,
    cwd: Path,
    spec_id: str,
    *,
    include_git: bool = True,
) -> UnderstandingReport:
    """Gather deterministic comprehension evidence for a spec, epic, bugfix, or hotfix."""
    resolved_cwd = cwd.resolve()
    records, _errors = discover_specs(config, resolved_cwd)
    target = _resolve_target_record(records, spec_id)

    raw_text = target.primary_file.read_text(encoding="utf-8", errors="replace")
    _, body = parse_frontmatter(raw_text)
    summary = _extract_summary_from_body(body)
    plain_summary = _clean_plain_text(summary)
    acs = _extract_acceptance_criteria(body)
    plan_highlights = _extract_plan_highlights(target.path)

    all_files: set[str] = set(target.files)
    all_contracts: set[str] = set(target.contracts)
    all_decisions: set[str] = {d.id for d in target.decisions}
    all_test_paths: set[str] = set(_collect_linked_test_paths(target))
    target_ids_for_git: list[str] = [target.id]

    children: list[ChildSpecSummary] = []
    tasks_done = target.tasks_done
    tasks_total = target.tasks_total

    if target.kind == "epic":
        child_records = sorted(
            (r for r in records if (r.epic_id or "").lower() == target.id.lower()),
            key=lambda r: r.id,
        )
        for child in child_records:
            target_ids_for_git.append(child.id)
            child_raw = child.primary_file.read_text(encoding="utf-8", errors="replace")
            _, child_body = parse_frontmatter(child_raw)
            child_summary = _clean_plain_text(_extract_summary_from_body(child_body))
            child_acs = _extract_acceptance_criteria(child_body)
            children.append(
                ChildSpecSummary(
                    id=child.id,
                    kind=child.kind,
                    title=child.title,
                    status=child.status,
                    version=child.version,
                    invariant=child.invariant,
                    ac_done=sum(1 for a in child_acs if a.checked),
                    ac_total=len(child_acs),
                    summary=child_summary,
                )
            )
            tasks_done += child.tasks_done
            tasks_total += child.tasks_total
            all_files.update(child.files)
            all_contracts.update(child.contracts)
            all_decisions.update(d.id for d in child.decisions)
            all_test_paths.update(_collect_linked_test_paths(child))
            for child_ac in child_acs:
                acs.append(
                    AcceptanceCriterionSummary(
                        id=f"{child.id}/{child_ac.id}",
                        checked=child_ac.checked,
                        text=child_ac.text,
                        outcome=child_ac.outcome,
                    )
                )

    commits = _collect_git_commits(resolved_cwd, target_ids_for_git) if include_git else []
    ext_map = _extractor_by_extension()
    specs_prefix = config.paths.specs_dir.strip("/") + "/"

    for commit in commits:
        for rel_file in commit.files:
            if rel_file.startswith(specs_prefix) or rel_file in (
                "README.md",
                "pyproject.toml",
                "uv.lock",
            ):
                continue
            fpath = resolved_cwd / rel_file
            ext = fpath.suffix.lower()
            extractor = ext_map.get(ext)
            if extractor is not None and (
                extractor.is_test_file(fpath) or _is_in_test_dir(Path(rel_file))
            ):
                all_test_paths.add(rel_file)
            elif extractor is not None:
                all_files.add(rel_file)

    code_surfaces = _extract_code_surfaces(resolved_cwd, sorted(all_files))
    tests = _count_linked_tests(resolved_cwd, sorted(all_test_paths))

    return UnderstandingReport(
        id=target.id,
        kind=target.kind,
        title=target.title,
        status=target.status,
        closed_reason=target.closed_reason,
        version=target.version,
        invariant=target.invariant,
        epic_id=target.epic_id,
        links=list(target.links),
        depends_on=list(target.depends_on),
        authors=list(target.authors),
        summary=summary,
        plain_summary=plain_summary,
        plan_highlights=plan_highlights,
        tasks_done=tasks_done,
        tasks_total=tasks_total,
        acceptance_criteria=acs,
        children=children,
        files=sorted(all_files),
        contracts=sorted(all_contracts),
        decisions=sorted(all_decisions),
        code_surfaces=code_surfaces,
        tests=tests,
        commits=commits,
        total_insertions=sum(c.insertions for c in commits),
        total_deletions=sum(c.deletions for c in commits),
    )


def _render_non_technical(report: UnderstandingReport, *, markdown: bool) -> str:
    h1 = "# " if markdown else ""
    h2 = "## " if markdown else ""
    lines: list[str] = []

    lines.append(f"{h1}{report.id} — {report.title}")
    status_notes: list[str] = []
    if report.version:
        status_notes.append(f"shipped in v{report.version}")
    if report.invariant:
        status_notes.append("Live Invariant")
    ver_part = f" ({' · '.join(status_notes)})" if status_notes else ""
    ac_done = sum(1 for ac in report.acceptance_criteria if ac.checked)
    ac_total = len(report.acceptance_criteria)
    total_tests = sum(t.test_count for t in report.tests)

    lines.append(f"Status: {report.status}{ver_part}")
    if report.closed_reason:
        lines.append(f"Closed reason: {report.closed_reason}")
    if report.children:
        done_children = sum(1 for c in report.children if c.status == "done")
        lines.append(
            f"Delivery progress: {done_children}/{len(report.children)} work items complete"
        )
    if ac_total:
        lines.append(f"Verification: {ac_done}/{ac_total} acceptance criteria verified")
    if report.tests:
        lines.append(
            f"Automated checks: {total_tests} test case(s) across {len(report.tests)} test suite(s)"
        )
    lines.append("")

    if report.plain_summary:
        lines.append(f"{h2}Overview")
        lines.append(report.plain_summary)
        lines.append("")

    if report.links:
        lines.append(f"{h2}External Links")
        for lnk in report.links:
            label = f" — {lnk.title}" if lnk.title else ""
            link_str = lnk.markdown_link() if markdown else f"{lnk.ref} ({lnk.url})"
            lines.append(f"- [{lnk.provider}/{lnk.kind}] {link_str}{label}")
        lines.append("")

    if report.children:
        lines.append(f"{h2}Delivered Capabilities")
        for child in report.children:
            child_notes: list[str] = []
            if child.version:
                child_notes.append(f"shipped in v{child.version}")
            if child.invariant:
                child_notes.append("Live Invariant")
            child_ver = f" ({' · '.join(child_notes)})" if child_notes else ""
            lines.append(f"- {child.title} [{child.status}{child_ver}]")
            if child.summary:
                lines.append(f"  {child.summary}")
        lines.append("")

    if report.acceptance_criteria:
        lines.append(f"{h2}What Changed")
        for ac in report.acceptance_criteria:
            state = "Verified" if ac.checked else "Pending"
            lines.append(f"- [{state}] {ac.outcome}")
        lines.append("")

    if not report.commits and report.status in ("draft", "clarified", "approved"):
        lines.append("Note: This item has not been implemented in code yet.")

    return "\n".join(lines).rstrip() + "\n"


def _render_technical(report: UnderstandingReport, *, markdown: bool) -> str:
    h1 = "# " if markdown else ""
    h2 = "## " if markdown else ""
    lines: list[str] = []

    lines.append(f"{h1}{report.id} ({report.kind}) — {report.title}")
    meta_parts = [f"status={report.status}"]
    if report.version:
        meta_parts.append(f"shipped_in=v{report.version}")
    if report.invariant:
        meta_parts.append("scope=live_invariant")
    if report.epic_id:
        meta_parts.append(f"epic={report.epic_id}")
    if report.depends_on:
        meta_parts.append(f"depends_on={','.join(report.depends_on)}")
    if report.authors:
        meta_parts.append(f"authors={','.join(report.authors)}")
    lines.append("Metadata: " + " | ".join(meta_parts))
    if report.closed_reason:
        lines.append(f"Closed reason: {report.closed_reason}")
    lines.append("")

    if report.summary:
        lines.append(f"{h2}Summary")
        lines.append(report.plain_summary)
        lines.append("")

    if report.links:
        lines.append(f"{h2}External Links")
        for lnk in report.links:
            label = f" — {lnk.title}" if lnk.title else ""
            link_str = lnk.markdown_link() if markdown else f"{lnk.ref} ({lnk.url})"
            lines.append(f"- [{lnk.provider}/{lnk.kind}] {link_str} ({lnk.relation}){label}")
        lines.append("")

    if report.children:
        lines.append(f"{h2}Epic Child Specs ({len(report.children)})")
        for child in report.children:
            c_ver = f" shipped_in=v{child.version}" if child.version else ""
            c_inv = " · live invariant" if child.invariant else ""
            lines.append(
                f"- {child.id} [{child.status}{c_ver}{c_inv}] {child.title} "
                f"(ACs: {child.ac_done}/{child.ac_total})"
            )
        lines.append("")

    if report.plan_highlights or report.decisions or report.contracts:
        lines.append(f"{h2}Architecture & Contracts")
        if report.decisions:
            lines.append(f"- Linked decisions: {', '.join(report.decisions)}")
        if report.contracts:
            lines.append(f"- Public contracts: {', '.join(report.contracts)}")
        for hl in report.plan_highlights:
            lines.append(f"- {hl}")
        lines.append("")

    lines.append(f"{h2}Code Footprint")
    if report.files:
        diff_note = (
            f" (+{report.total_insertions}/-{report.total_deletions} lines across {len(report.commits)} commit(s))"
            if report.commits
            else ""
        )
        lines.append(f"Files ({len(report.files)}){diff_note}:")
        for fpath in report.files:
            lines.append(f"- {fpath}")
    else:
        lines.append("No implementation source files recorded or detected yet.")

    if report.code_surfaces:
        lines.append("")
        lines.append("Extracted Code Surfaces:")
        for surf in report.code_surfaces:
            details: list[str] = []
            if surf.endpoints:
                details.append(f"endpoints={', '.join(surf.endpoints[:5])}")
            if surf.commands:
                details.append(f"commands={', '.join(surf.commands[:5])}")
            if surf.models:
                details.append(f"models={', '.join(surf.models[:5])}")
            if surf.public_symbols and not details:
                details.append(f"symbols={', '.join(surf.public_symbols[:6])}")
            lines.append(f"- {surf.path} ({surf.language}): {'; '.join(details)}")
    lines.append("")

    ac_done = sum(1 for ac in report.acceptance_criteria if ac.checked)
    ac_total = len(report.acceptance_criteria)
    lines.append(f"{h2}Verification & Acceptance Criteria ({ac_done}/{ac_total})")
    if report.tasks_total:
        lines.append(f"Tasks: {report.tasks_done}/{report.tasks_total} done")
    for ac in report.acceptance_criteria:
        mark = "x" if ac.checked else " "
        lines.append(f"- [{mark}] {ac.id}: {ac.text}")
    if report.tests:
        lines.append("")
        lines.append("Linked Tests:")
        for tf in report.tests:
            lines.append(f"- {tf.path} ({tf.test_count} test(s))")
    lines.append("")

    lines.append(f"{h2}Git Commits ({len(report.commits)})")
    if report.commits:
        for c in report.commits:
            lines.append(
                f"- {c.sha} ({c.date}, {c.author}): {c.subject} "
                f"[+{c.insertions}/-{c.deletions}, {c.files_changed} file(s)]"
            )
    else:
        lines.append("No matching Git commits found.")

    return "\n".join(lines).rstrip() + "\n"


def render_understanding_report(
    report: UnderstandingReport,
    *,
    audience: AudienceMode = "technical",
    fmt: OutputFormat = "text",
) -> str:
    """Render an `UnderstandingReport` in `text`, `markdown`, or `json` format."""
    if fmt == "json":
        return report.model_dump_json(indent=2) + "\n"
    is_md = fmt == "markdown"
    if audience == "non-technical":
        return _render_non_technical(report, markdown=is_md)
    return _render_technical(report, markdown=is_md)
