"""Deterministic spec validator, Clarify ambiguity linter, and linked test runner."""

from __future__ import annotations

import os
import re
import shlex
import subprocess
import tempfile
import xml.etree.ElementTree as ET
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, Field

from spechatch.config import ProjectConfig
from spechatch.decisions import validate_decisions_integrity
from spechatch.specs import SpecError, SpecRecord, discover_specs

CLARIFY_MARKER = "[NEEDS CLARIFICATION]"
_FENCED_CODE_RE = re.compile(r"```.*?```", re.DOTALL)
_INLINE_CODE_RE = re.compile(r"`[^`\n]+`")


def _has_unresolved_clarification(markdown_text: str) -> bool:
    """Return True if a live `[NEEDS CLARIFICATION]` marker appears outside code spans."""
    without_fences = _FENCED_CODE_RE.sub("", markdown_text)
    without_inline = _INLINE_CODE_RE.sub("", without_fences)
    return CLARIFY_MARKER in without_inline


class ValidationIssue(BaseModel):
    """Single validation finding for a spec."""

    spec_id: str
    path: Path
    code: str
    message: str
    severity: Literal["error", "warning"] = "error"


class SpecCheckResult(BaseModel):
    """Aggregated check result for one spec."""

    spec_id: str
    kind: str
    status: str
    passed: bool
    issues: list[ValidationIssue] = Field(default_factory=list)


def _strip_test_node_id(target: str) -> str:
    """Strip pytest-style `::test_fn` node suffix to locate the underlying file."""
    return target.split("::", maxsplit=1)[0]


def parse_junit_counts(xml_path: Path) -> tuple[int, int]:
    """Parse a JUnit XML report and return `(executed_count, failed_count)`."""
    tree = ET.parse(xml_path)
    root = tree.getroot()
    suites = [root] if root.tag == "testsuite" else list(root.findall(".//testsuite"))
    if not suites:
        cases = list(root.findall(".//testcase"))
        failed = sum(
            1 for tc in cases if tc.find("failure") is not None or tc.find("error") is not None
        )
        return len(cases), failed

    total_tests = 0
    total_failed = 0
    for suite in suites:
        tests_attr = int(suite.attrib.get("tests", "0") or 0)
        failures_attr = int(suite.attrib.get("failures", "0") or 0)
        errors_attr = int(suite.attrib.get("errors", "0") or 0)
        skipped_attr = int(suite.attrib.get("skipped", "0") or 0)
        total_tests += max(0, tests_attr - skipped_attr)
        total_failed += failures_attr + errors_attr
    return total_tests, total_failed


def quote_command_arg(arg: str, *, is_windows: bool | None = None) -> str:
    """Quote a single CLI argument safely for POSIX or Windows shells."""
    windows = (os.name == "nt") if is_windows is None else is_windows
    if windows:
        return subprocess.list2cmdline([arg])
    return shlex.quote(arg)


def split_command_args(cmd_str: str, *, is_windows: bool | None = None) -> list[str]:
    """Split a command string into argv tokens without corrupting Windows backslashes."""
    windows = (os.name == "nt") if is_windows is None else is_windows
    if not windows:
        return shlex.split(cmd_str, posix=True)

    tokens: list[str] = []
    current: list[str] = []
    in_quotes = False
    i = 0
    n = len(cmd_str)
    while i < n:
        ch = cmd_str[i]
        if ch == '"':
            if in_quotes and i + 1 < n and cmd_str[i + 1] == '"':
                current.append('"')
                i += 2
                continue
            in_quotes = not in_quotes
        elif ch.isspace() and not in_quotes:
            if current:
                tokens.append("".join(current))
                current = []
        else:
            current.append(ch)
        i += 1
    if current:
        tokens.append("".join(current))
    return tokens


def _run_linked_tests(
    spec: SpecRecord,
    config: ProjectConfig,
    cwd: Path,
) -> list[ValidationIssue]:
    issues: list[ValidationIssue] = []
    for runner_name, targets in spec.linked_tests.items():
        if not targets:
            continue
        runner_cfg = config.tests.runners.get(runner_name)
        if runner_cfg is None:
            issues.append(
                ValidationIssue(
                    spec_id=spec.id,
                    path=spec.primary_file,
                    code="unknown_test_runner",
                    message=f"Test runner '{runner_name}' is not configured in tests.runners.",
                )
            )
            continue

        with tempfile.TemporaryDirectory() as tmpdir:
            report_path = Path(tmpdir) / f"{runner_name}.xml"
            targets_str = " ".join(quote_command_arg(t) for t in targets)
            cmd_str = runner_cfg.command.replace("{targets}", targets_str).replace(
                "{report}", quote_command_arg(str(report_path))
            )
            res = subprocess.run(
                split_command_args(cmd_str),
                cwd=cwd,
                capture_output=True,
                text=True,
                check=False,
            )
            if res.returncode != 0:
                issues.append(
                    ValidationIssue(
                        spec_id=spec.id,
                        path=spec.primary_file,
                        code="linked_test_failed",
                        message=(
                            f"Runner '{runner_name}' failed with exit code {res.returncode}: "
                            f"{cmd_str}"
                        ),
                    )
                )
            elif report_path.is_file():
                try:
                    executed_count, failed_count = parse_junit_counts(report_path)
                except (ET.ParseError, ValueError):
                    executed_count, failed_count = 1, 0
                if executed_count <= 0:
                    issues.append(
                        ValidationIssue(
                            spec_id=spec.id,
                            path=spec.primary_file,
                            code="zero_tests_executed",
                            message=(
                                f"Runner '{runner_name}' exited 0 but executed 0 tests "
                                f"(non-empty execution gate failed): {cmd_str}"
                            ),
                        )
                    )
                elif failed_count > 0:
                    issues.append(
                        ValidationIssue(
                            spec_id=spec.id,
                            path=spec.primary_file,
                            code="linked_test_failed",
                            message=(
                                f"Runner '{runner_name}' reported {failed_count} failed test(s) "
                                f"in JUnit report."
                            ),
                        )
                    )
    return issues


def validate_spec(
    spec: SpecRecord,
    config: ProjectConfig,
    cwd: Path,
    *,
    run_linked: bool = False,
) -> SpecCheckResult:
    """Run all deterministic structural, ambiguity, and test-link checks on a spec."""
    issues: list[ValidationIssue] = []

    if spec.kind not in config.paths.kinds:
        issues.append(
            ValidationIssue(
                spec_id=spec.id,
                path=spec.primary_file,
                code="unknown_kind",
                message=f"Kind '{spec.kind}' is not configured in paths.kinds.",
            )
        )

    status_def = config.statuses.definitions.get(spec.status)
    if status_def is None:
        issues.append(
            ValidationIssue(
                spec_id=spec.id,
                path=spec.primary_file,
                code="unknown_status",
                message=f"Status '{spec.status}' is not defined in statuses.definitions.",
            )
        )

    # Required multi-artifact check
    expected_artifacts = config.artifacts.get(spec.kind, ["single"])
    if expected_artifacts != ["single"] and spec.path.is_dir():
        for artifact in expected_artifacts:
            if not (spec.path / artifact).is_file():
                issues.append(
                    ValidationIssue(
                        spec_id=spec.id,
                        path=spec.path / artifact,
                        code="missing_artifact",
                        message=f"Required artifact '{artifact}' is missing in {spec.path.name}.",
                    )
                )

    # Clarify / ambiguity gate
    if status_def is not None and (
        status_def.requires_no_ambiguity or status_def.category in ("active", "complete")
    ):
        primary_text = spec.primary_file.read_text(encoding="utf-8")
        if _has_unresolved_clarification(primary_text):
            issues.append(
                ValidationIssue(
                    spec_id=spec.id,
                    path=spec.primary_file,
                    code="unresolved_clarification",
                    message=(
                        f"Spec contains unresolved '{CLARIFY_MARKER}' marker(s) while in "
                        f"status '{spec.status}'."
                    ),
                )
            )

    # Dead test-link check
    total_linked = 0
    for runner_name, targets in spec.linked_tests.items():
        for target in targets:
            total_linked += 1
            file_part = _strip_test_node_id(target)
            target_path = Path(file_part)
            resolved = target_path if target_path.is_absolute() else cwd / target_path
            if not resolved.exists():
                issues.append(
                    ValidationIssue(
                        spec_id=spec.id,
                        path=spec.primary_file,
                        code="dead_test_link",
                        message=f"Linked {runner_name} test target does not exist: {target}",
                    )
                )

    # Test-required gate
    tests_required = (
        spec.tests_required
        if spec.tests_required is not None
        else (spec.kind in config.tests.required)
    )
    if tests_required and status_def is not None and status_def.requires_test and total_linked == 0:
        issues.append(
            ValidationIssue(
                spec_id=spec.id,
                path=spec.primary_file,
                code="missing_linked_tests",
                message=(
                    f"Kind '{spec.kind}' requires >= 1 linked test target in frontmatter "
                    f"to hold status '{spec.status}'."
                ),
            )
        )

    if run_linked and not any(i.code == "dead_test_link" for i in issues):
        issues.extend(_run_linked_tests(spec, config, cwd))

    has_errors = any(i.severity == "error" for i in issues)
    return SpecCheckResult(
        spec_id=spec.id,
        kind=spec.kind,
        status=spec.status,
        passed=not has_errors,
        issues=issues,
    )


def validate_specs(
    config: ProjectConfig,
    cwd: Path,
    *,
    spec_id: str | None = None,
    run_linked: bool = False,
) -> list[SpecCheckResult]:
    """Validate one spec by ID or all discovered specs in the repository."""
    specs, parse_errors = discover_specs(config, cwd)
    results: list[SpecCheckResult] = []

    if spec_id is not None:
        matched = [s for s in specs if s.id == spec_id]
        if not matched:
            raise SpecError(f"Spec '{spec_id}' not found under '{config.paths.specs_dir}'.")
        return [validate_spec(matched[0], config, cwd, run_linked=run_linked)]

    for err in parse_errors:
        file_str = err.split(":", maxsplit=1)[0]
        results.append(
            SpecCheckResult(
                spec_id="<parse-error>",
                kind="unknown",
                status="unknown",
                passed=False,
                issues=[
                    ValidationIssue(
                        spec_id="<parse-error>",
                        path=Path(file_str),
                        code="frontmatter_parse_error",
                        message=err,
                    )
                ],
            )
        )

    for spec in specs:
        results.append(validate_spec(spec, config, cwd, run_linked=run_linked))

    decision_issues = validate_decisions_integrity(specs, config=config, cwd=cwd)
    if decision_issues:
        results.append(
            SpecCheckResult(
                spec_id="<decisions>",
                kind="decision",
                status="active",
                passed=False,
                issues=[
                    ValidationIssue(
                        spec_id=owner_id,
                        path=Path(path) if path else Path(config.resolved_decisions_dir()),
                        code=code,
                        message=message,
                    )
                    for code, message, owner_id, path in decision_issues
                ],
            )
        )

    return results
