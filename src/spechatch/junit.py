"""Standard JUnit XML parser and spec-to-test regression attribution mapper."""

from __future__ import annotations

import xml.etree.ElementTree as ET
from pathlib import Path

from pydantic import BaseModel, Field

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

    @property
    def display_id(self) -> str:
        if self.file:
            return f"{self.file}::{self.name}"
        if self.classname:
            return f"{self.classname}::{self.name}"
        return self.name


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
                msg = (
                    (elem.attrib.get("message") or elem.text or "").strip()
                    if elem is not None
                    else None
                )
                status = "failed"
            elif skipped is not None:
                msg = None
                status = "skipped"
            else:
                msg = None
                status = "passed"

            cases.append(
                JUnitCase(
                    classname=classname,
                    name=name,
                    file=file_clean,
                    status=status,
                    message=msg,
                )
            )
    return cases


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
