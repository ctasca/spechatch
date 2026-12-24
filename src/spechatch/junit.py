"""Standard JUnit XML parser and spec-to-test regression attribution mapper."""

from __future__ import annotations

import subprocess
import tempfile
import xml.etree.ElementTree as ET
from pathlib import Path

from pydantic import BaseModel, Field

from spechatch.config import ProjectConfig
from spechatch.lessons import _SEVERITY_RANK, LessonEntry, match_error_signature
from spechatch.runner import quote_command_arg
from spechatch.specs import SpecRecord


class JUnitParseError(Exception):
    """Raised when a JUnit XML report is missing or malformed."""


class JUnitCase(BaseModel):
    """Single normalized test case parsed from a JUnit XML report."""

    classname: str = ""
    name: str
    file: str | None = None
    status: str  # "passed" | "failed" | "skipped"
    message: str | None = None
    details: str | None = None

    @property
    def display_id(self) -> str:
        if self.file:
            return f"{self.file}::{self.name}"
        if self.classname:
            return f"{self.classname}::{self.name}"
        return self.name

    @property
    def failure_text(self) -> str:
        parts = [p for p in (self.message, self.details) if p]
        return "\n".join(parts)


class LessonMatch(BaseModel):
    """Active `LL-*` lesson whose `error_signature` matched one or more failed JUnit cases."""

    lesson_id: str
    title: str
    severity: str
    file_path: str
    error_signature: str
    matched_tests: list[str] = Field(default_factory=list)


class SpecAttribution(BaseModel):
    """Aggregated JUnit execution results attributed to a single spec."""

    spec_id: str
    executed_count: int = 0
    failed_count: int = 0
    failed_tests: list[str] = Field(default_factory=list)


def parse_junit_files(paths: list[Path]) -> list[JUnitCase]:
    """Parse one or more JUnit XML files into normalized `JUnitCase` records."""
    cases: list[JUnitCase] = []
    for xml_path in paths:
        if not xml_path.is_file():
            raise JUnitParseError(f"JUnit XML file not found: {xml_path}")
        try:
            tree = ET.parse(xml_path)
        except ET.ParseError as exc:
            raise JUnitParseError(f"Malformed JUnit XML in {xml_path}: {exc}") from exc

        root = tree.getroot()
        for tc in root.findall(".//testcase"):
            classname = tc.attrib.get("classname", "").strip()
            name = tc.attrib.get("name", "").strip() or "unnamed"
            file_attr = tc.attrib.get("file")
            file_clean = file_attr.replace("\\", "/").lstrip("./") if file_attr else None

            failure = tc.find("failure")
            error = tc.find("error")
            skipped = tc.find("skipped")
            if failure is not None or error is not None:
                elem = failure if failure is not None else error
                attr_msg = (elem.attrib.get("message") or "").strip() if elem is not None else ""
                body_text = (elem.text or "").strip() if elem is not None else ""
                msg = attr_msg or body_text or None
                details = body_text or None
                status = "failed"
            elif skipped is not None:
                msg = None
                details = None
                status = "skipped"
            else:
                msg = None
                details = None
                status = "passed"

            cases.append(
                JUnitCase(
                    classname=classname,
                    name=name,
                    file=file_clean,
                    status=status,
                    message=msg,
                    details=details,
                )
            )
    return cases


def match_failed_cases_to_lessons(
    cases: list[JUnitCase],
    lessons: list[LessonEntry],
) -> list[LessonMatch]:
    """Match failed JUnit cases against active `LL-*` lessons with `error_signature`."""
    failed_cases = [c for c in cases if c.status == "failed" and c.failure_text]
    if not failed_cases:
        return []

    matches: list[LessonMatch] = []
    for lesson in lessons:
        if lesson.status != "active" or not lesson.error_signature:
            continue
        matched_tests: list[str] = []
        seen_tests: set[str] = set()
        for case in failed_cases:
            if match_error_signature(lesson.error_signature, case.failure_text):
                tid = case.display_id
                if tid not in seen_tests:
                    seen_tests.add(tid)
                    matched_tests.append(tid)
        if matched_tests:
            matches.append(
                LessonMatch(
                    lesson_id=lesson.id,
                    title=lesson.title,
                    severity=lesson.severity,
                    file_path=lesson.file_path,
                    error_signature=lesson.error_signature,
                    matched_tests=matched_tests,
                )
            )

    matches.sort(key=lambda m: (-_SEVERITY_RANK.get(m.severity, 1), m.lesson_id))
    return matches


def _normalize_target_to_module(file_path: str) -> str:
    clean = file_path.replace("\\", "/").lstrip("./")
    for ext in (".py", ".ts", ".tsx", ".js", ".jsx"):
        if clean.endswith(ext):
            clean = clean[: -len(ext)]
            break
    return clean.replace("/", ".")


def _case_matches_target(case: JUnitCase, raw_target: str) -> bool:
    target = raw_target.replace("\\", "/").lstrip("./")
    if "::" in target:
        file_part, func_part = target.split("::", maxsplit=1)
        func_leaf = func_part.split("::")[-1]
        if case.name != func_leaf and not case.name.startswith(f"{func_leaf}["):
            return False
    else:
        file_part = target

    if case.file and (case.file == file_part or case.file.endswith("/" + file_part)):
        return True

    target_mod = _normalize_target_to_module(file_part)
    if case.classname:
        cls_norm = case.classname.replace("/", ".")
        if cls_norm == target_mod or cls_norm.startswith(target_mod + "."):
            return True
        # Match bare filename stem (e.g. test_auth in tests.test_auth)
        stem = Path(file_part).stem
        if stem and (cls_norm == stem or cls_norm.endswith("." + stem)):
            return True
    return False


def attribute_cases_to_specs(
    cases: list[JUnitCase],
    specs: list[SpecRecord],
) -> list[SpecAttribution]:
    """Map JUnit test cases back to specs via `linked_tests` declarations."""
    attributions: list[SpecAttribution] = []

    for spec in specs:
        targets = [t for target_list in spec.linked_tests.values() for t in target_list]
        if not targets:
            continue

        executed = 0
        failed = 0
        failed_tests: list[str] = []
        for case in cases:
            if case.status == "skipped":
                continue
            if any(_case_matches_target(case, t) for t in targets):
                executed += 1
                if case.status == "failed":
                    failed += 1
                    failed_tests.append(case.display_id)

        if executed > 0:
            attributions.append(
                SpecAttribution(
                    spec_id=spec.id,
                    executed_count=executed,
                    failed_count=failed,
                    failed_tests=failed_tests,
                )
            )
    return attributions


def detect_git_commit_and_branch(cwd: Path) -> tuple[str | None, str | None]:
    """Return `(short_commit_sha, current_branch)` from Git, or `(None, None)` outside a repo."""
    commit: str | None = None
    branch: str | None = None
    try:
        c_proc = subprocess.run(
            ["git", "rev-parse", "--short", "HEAD"],
            cwd=cwd,
            capture_output=True,
            text=True,
            check=False,
        )
        if c_proc.returncode == 0 and c_proc.stdout.strip():
            commit = c_proc.stdout.strip()
        b_proc = subprocess.run(
            ["git", "branch", "--show-current"],
            cwd=cwd,
            capture_output=True,
            text=True,
            check=False,
        )
        if b_proc.returncode == 0 and b_proc.stdout.strip():
            branch = b_proc.stdout.strip()
    except OSError:
        pass
    return commit, branch


def run_configured_runners(
    config: ProjectConfig,
    cwd: Path,
    *,
    runner_filter: str | None = None,
) -> tuple[list[JUnitCase], list[str], bool]:
    """Execute configured `tests.runners` into temp JUnit XML files and return `(cases, errors, any_failed)`."""
    if not config.tests.runners:
        raise JUnitParseError(
            "No test runners configured under 'tests.runners' in spechatch.project.yml."
        )

    if runner_filter:
        if runner_filter not in config.tests.runners:
            valid = ", ".join(sorted(config.tests.runners.keys()))
            raise JUnitParseError(
                f"Unknown test runner '{runner_filter}'. Configured runners: {valid}"
            )
        selected = {runner_filter: config.tests.runners[runner_filter]}
    else:
        selected = dict(config.tests.runners)

    all_cases: list[JUnitCase] = []
    errors: list[str] = []
    any_failed = False

    with tempfile.TemporaryDirectory() as tmpdir:
        tmp_root = Path(tmpdir)
        for runner_name, runner_cfg in selected.items():
            report_path = tmp_root / f"{runner_name}.xml"
            cmd_str = (
                runner_cfg.command.replace("{targets}", "")
                .replace("{report}", quote_command_arg(str(report_path)))
                .strip()
            )
            proc = subprocess.run(
                cmd_str,
                shell=True,
                cwd=cwd,
                capture_output=True,
                text=True,
                check=False,
            )
            if proc.returncode != 0:
                any_failed = True

            if report_path.is_file():
                all_cases.extend(parse_junit_files([report_path]))
            elif proc.returncode != 0:
                detail = (proc.stderr or proc.stdout).strip().splitlines()
                tail = detail[-1] if detail else f"exit code {proc.returncode}"
                errors.append(
                    f"Runner '{runner_name}' failed without producing JUnit XML ({tail})."
                )

    return all_cases, errors, any_failed
