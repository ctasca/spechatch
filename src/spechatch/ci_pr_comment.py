"""Deterministic, offline PR summary comment renderer (`spechatch ci pr-comment`) (000156)."""

from __future__ import annotations

from importlib.metadata import PackageNotFoundError
from importlib.metadata import version as pkg_version
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, Field

from spechatch.ci_init import (
    _select_touched_specs,
    count_acceptance_criteria,
    get_changed_files_since,
)
from spechatch.config import ProjectConfig
from spechatch.decisions import collect_decisions, scope_matches_path
from spechatch.lessons import collect_lessons
from spechatch.security_audit import SecurityFinding, run_security_audit
from spechatch.specs import discover_specs
from spechatch.verify import CoverageSummary, VerifyFinding, verify_repository

STICKY_PR_COMMENT_MARKER = "<!-- spechatch:pr-comment -->"

_LESSON_SEVERITY_RANK: dict[str, int] = {"high": 3, "medium": 2, "low": 1}


def _get_spechatch_version() -> str:
    try:
        return pkg_version("spechatch")
    except PackageNotFoundError:
        return "0.0.0-dev"


def _escape_md_cell(text: str) -> str:
    """Sanitize a string so it cannot break a GitHub-Flavored Markdown table cell."""
    collapsed = " ".join(text.splitlines()).strip()
    return collapsed.replace("|", "\\|")


class PRCommentSpecRow(BaseModel):
    """Per-spec summary row rendered into the PR comment."""

    id: str
    kind: str
    title: str
    status: str
    version: str | None = None
    points: int | None = None
    ac_done: int = 0
    ac_total: int = 0
    path: str


class PRCommentDecisionRow(BaseModel):
    """Active architectural decision governing files changed in the PR."""

    id: str
    choice: str
    scope: list[str] = Field(default_factory=list)
    matched_files: list[str] = Field(default_factory=list)


class PRCommentLessonRow(BaseModel):
    """Active retrospective lesson governing files changed in the PR."""

    id: str
    severity: str
    title: str
    scope: list[str] = Field(default_factory=list)
    matched_files: list[str] = Field(default_factory=list)


class PRCommentSecuritySummary(BaseModel):
    """Optional offline security audit summary included via `--include-security`."""

    passed: bool
    error_count: int = 0
    warning_count: int = 0
    summary_by_severity: dict[str, int] = Field(default_factory=dict)
    findings: list[SecurityFinding] = Field(default_factory=list)


class PRCommentReport(BaseModel):
    """Structured report backing `spechatch ci pr-comment` Markdown and JSON output."""

    project: str
    mode: str
    verdict: Literal["PASS", "WARN", "FAIL"]
    passed: bool
    commit: str | None = None
    base_ref: str | None = None
    specs_checked: int = 0
    changed_files: list[str] = Field(default_factory=list)
    touched_specs: list[PRCommentSpecRow] = Field(default_factory=list)
    error_count: int = 0
    warning_count: int = 0
    coverage: CoverageSummary | None = None
    findings: list[VerifyFinding] = Field(default_factory=list)
    decisions: list[PRCommentDecisionRow] = Field(default_factory=list)
    lessons: list[PRCommentLessonRow] = Field(default_factory=list)
    security: PRCommentSecuritySummary | None = None
    spechatch_version: str = Field(default_factory=_get_spechatch_version)


def build_pr_comment_report(
    config: ProjectConfig,
    cwd: Path,
    *,
    diff_base: str | None = None,
    check_roadmap: bool = True,
    lint_tests: bool | None = None,
    include_security: bool = False,
    locale: str | None = None,
    global_env: Path | None = None,
    coverage: bool | None = None,
    allow_orphan: bool = False,
) -> PRCommentReport:
    """Run offline verification and assemble a deterministic PR comment report."""
    report = verify_repository(
        config,
        cwd,
        staged=False,
        diff_base=diff_base,
        run_linked=False,
        check_roadmap=check_roadmap,
        lint_tests=lint_tests,
        locale=locale,
        coverage=coverage,
        allow_orphan=allow_orphan,
    )
    changed_files = get_changed_files_since(cwd, diff_base) if diff_base else []

    specs, _ = discover_specs(config, cwd)
    selected = _select_touched_specs(specs, cwd, changed_files, config=config)

    touched_rows: list[PRCommentSpecRow] = []
    for spec in selected:
        ac_done, ac_total = count_acceptance_criteria(spec.primary_file)
        points = spec.estimate if spec.estimate is not None else spec.task_points_total
        touched_rows.append(
            PRCommentSpecRow(
                id=spec.id,
                kind=spec.kind,
                title=spec.title,
                status=spec.status,
                version=spec.version,
                points=points,
                ac_done=ac_done,
                ac_total=ac_total,
                path=spec.primary_file.relative_to(cwd).as_posix(),
            )
        )

    matched_decisions: list[PRCommentDecisionRow] = []
    matched_lessons: list[PRCommentLessonRow] = []
    if changed_files:
        active_decisions = collect_decisions(specs, status="active", config=config, cwd=cwd)
        for dec in active_decisions:
            if not dec.scope:
                continue
            hits = [
                cf for cf in changed_files if scope_matches_path(dec.scope, cf, match_empty=False)
            ]
            if hits:
                matched_decisions.append(
                    PRCommentDecisionRow(
                        id=dec.id,
                        choice=dec.choice,
                        scope=list(dec.scope),
                        matched_files=hits,
                    )
                )
        matched_decisions.sort(key=lambda d: d.id)

        active_lessons, _ = collect_lessons(config, cwd, status="active")
        for lesson in active_lessons:
            if not lesson.scope:
                continue
            hits = [
                cf
                for cf in changed_files
                if scope_matches_path(lesson.scope, cf, match_empty=False)
            ]
            if hits:
                matched_lessons.append(
                    PRCommentLessonRow(
                        id=lesson.id,
                        severity=lesson.severity,
                        title=lesson.title,
                        scope=list(lesson.scope),
                        matched_files=hits,
                    )
                )
        matched_lessons.sort(
            key=lambda item: (-_LESSON_SEVERITY_RANK.get(item.severity, 1), item.id)
        )

    security_summary: PRCommentSecuritySummary | None = None
    if include_security:
        sec_report = run_security_audit(config, cwd, global_env=global_env)
        sec_errors = sum(1 for f in sec_report.findings if f.severity in ("critical", "high"))
        sec_warnings = len(sec_report.findings) - sec_errors
        security_summary = PRCommentSecuritySummary(
            passed=sec_report.passed,
            error_count=sec_errors,
            warning_count=sec_warnings,
            summary_by_severity=dict(sec_report.summary_by_severity),
            findings=list(sec_report.findings),
        )

    error_count = sum(1 for f in report.findings if f.severity == "error")
    warning_count = sum(1 for f in report.findings if f.severity == "warning")
    overall_passed = report.passed and (
        security_summary.passed if security_summary is not None else True
    )
    if not overall_passed:
        verdict: Literal["PASS", "WARN", "FAIL"] = "FAIL"
    elif warning_count > 0 or (security_summary is not None and security_summary.warning_count > 0):
        verdict = "WARN"
    else:
        verdict = "PASS"

    return PRCommentReport(
        project=config.project,
        mode=report.mode,
        verdict=verdict,
        passed=overall_passed,
        commit=report.commit,
        base_ref=diff_base,
        specs_checked=report.specs_checked,
        changed_files=changed_files,
        touched_specs=touched_rows,
        error_count=error_count,
        warning_count=warning_count,
        coverage=report.coverage,
        findings=list(report.findings),
        decisions=matched_decisions,
        lessons=matched_lessons,
        security=security_summary,
    )


def render_pr_comment_markdown(report: PRCommentReport, *, include_footer: bool = True) -> str:
    """Render a deterministic, sticky GitHub-Flavored Markdown PR summary comment."""
    badge_map = {
        "PASS": "✅ PASS",
        "WARN": "⚠️ WARN",
        "FAIL": "❌ FAIL",
    }
    badge = badge_map[report.verdict]

    lines: list[str] = [
        STICKY_PR_COMMENT_MARKER,
        f"## SpecHatch PR Verification — {badge}",
        "",
        f"- **Project:** `{report.project}` (`mode: {report.mode}`)",
    ]
    if report.commit:
        lines.append(f"- **Commit:** `{report.commit}`")
    if report.base_ref:
        lines.append(
            f"- **Diff Base:** `{report.base_ref}` ({len(report.changed_files)} changed file(s))"
        )
    lines.append(
        f"- **Verification:** `{report.specs_checked}` spec(s) checked · "
        f"`{report.error_count}` error(s) · `{report.warning_count}` warning(s)"
    )
    if report.coverage is not None:
        cov = report.coverage
        lines.append(
            f"- **Spec Coverage:** `{cov.covered_count}/{cov.total_source_files}` modified source "
            f"files governed (`{cov.coverage_pct:.1f}%`) · `{cov.orphan_count}` orphan file(s)"
        )
    lines.append("")

    if report.touched_specs:
        heading = "### Touched Specs" if report.changed_files else "### Active Specs"
        lines.extend(
            [
                heading,
                "",
                "| ID | Kind | Title | Status | Points | ACs |",
                "| :--- | :--- | :--- | :--- | :---: | :---: |",
            ]
        )
        for spec in report.touched_specs:
            pts = f"`{spec.points}`" if spec.points is not None else "—"
            acs = f"`{spec.ac_done}/{spec.ac_total}`" if spec.ac_total > 0 else "—"
            title = _escape_md_cell(spec.title)
            lines.append(
                f"| `{spec.id}` | `{spec.kind}` | {title} | `{spec.status}` | {pts} | {acs} |"
            )
        lines.append("")
    elif report.base_ref:
        lines.extend(["_No specs touched in this diff._", ""])

    if report.findings:
        lines.extend(
            [
                "<details>",
                (
                    f"<summary>Verification Findings "
                    f"({report.error_count} error(s), {report.warning_count} warning(s))</summary>"
                ),
                "",
            ]
        )
        for finding in report.findings:
            icon = "❌" if finding.severity == "error" else "⚠️"
            spec_part = f" (`{finding.spec_id}`)" if finding.spec_id else ""
            lines.append(f"- {icon} **`{finding.code}`**{spec_part}: {finding.message}")
            meta_parts: list[str] = []
            if finding.expected is not None:
                meta_parts.append(f"expected=`{finding.expected}`")
            if finding.current is not None:
                meta_parts.append(f"current=`{finding.current}`")
            if finding.commit is not None:
                meta_parts.append(f"commit=`{finding.commit}`")
            if meta_parts:
                lines.append(f"  - {' · '.join(meta_parts)}")
        lines.extend(["", "</details>", ""])

    if report.decisions:
        lines.extend(["### Governed Architectural Decisions (`DEC-*`)", ""])
        for dec in report.decisions:
            files_label = f"{len(dec.matched_files)} file(s)"
            lines.append(f"- **`{dec.id}`**: {_escape_md_cell(dec.choice)} _({files_label})_")
        lines.append("")

    if report.lessons:
        lines.extend(["### Governed Lessons Learned (`LL-*`)", ""])
        for lesson in report.lessons:
            files_label = f"{len(lesson.matched_files)} file(s)"
            lines.append(
                f"- **`{lesson.id}`** `[{lesson.severity}]`: "
                f"{_escape_md_cell(lesson.title)} _({files_label})_"
            )
        lines.append("")

    if report.security is not None:
        sec_badge = "✅ Passed" if report.security.passed else "❌ Failed"
        lines.extend(
            [
                f"### Security Audit — {sec_badge}",
                "",
                (
                    f"- **Findings:** `{report.security.error_count}` high/critical · "
                    f"`{report.security.warning_count}` medium/low/info"
                ),
                "",
            ]
        )
        if report.security.findings:
            lines.extend(
                [
                    "<details>",
                    f"<summary>Security Findings ({len(report.security.findings)})</summary>",
                    "",
                ]
            )
            for sf in report.security.findings:
                s_icon = "❌" if sf.severity in ("critical", "high") else "⚠️"
                loc = f" (`{sf.file}`)" if sf.file else ""
                lines.append(f"- {s_icon} **`{sf.code}`** `[{sf.severity}]`{loc}: {sf.message}")
            lines.extend(["", "</details>", ""])

    if include_footer:
        lines.extend(
            [
                "---",
                "",
                f"*Verified by [SpecHatch](https://spechatch.dev) v{report.spechatch_version}*",
            ]
        )

    return "\n".join(lines).rstrip() + "\n"
