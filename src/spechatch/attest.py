"""Release Truth Bundle attestation & verification (`spechatch attest`).

Produces a deterministic, SHA-256-hashed JSON manifest capturing the repository's
Single Source of Truth (constitution hash, spec & decision content hashes, AC counts,
verification status, and optional JUnit/SARIF summaries) and verifies existing bundles
against tampering and repository drift.
"""

from __future__ import annotations

import hashlib
import json
import re
import subprocess
import xml.etree.ElementTree as ET
from datetime import UTC, datetime
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, Field, ValidationError

from spechatch.config import ProjectConfig
from spechatch.decisions import collect_decisions
from spechatch.roadmap import diff_roadmap
from spechatch.specs import SpecRecord, discover_specs
from spechatch.verify import VerifyFinding, verify_repository
from spechatch.versioning import detect_project_version


class AttestError(Exception):
    """Raised when Truth Bundle inputs (JUnit/SARIF/bundle) cannot be read or parsed."""


class GitAttestation(BaseModel):
    commit: str | None = None
    branch: str | None = None
    dirty: bool | None = None


class FileDigest(BaseModel):
    path: str
    exists: bool
    sha256: str | None = None


class RoadmapAttestation(FileDigest):
    has_drift: bool = False


class DecisionAttestation(BaseModel):
    id: str
    status: str
    title: str
    scope: list[str] = Field(default_factory=list)
    content_sha256: str


class DecisionsSummary(BaseModel):
    total: int
    active: int
    records: list[DecisionAttestation] = Field(default_factory=list)


class SpecAttestation(BaseModel):
    id: str
    kind: str
    status: str
    version: str | None = None
    title: str
    path: str
    content_sha256: str
    ac_checked: int = 0
    ac_total: int = 0
    tests_required: bool = False
    tests_paths: list[str] = Field(default_factory=list)
    links: list[str] = Field(default_factory=list)


class SpecsSummary(BaseModel):
    total: int
    by_status: dict[str, int] = Field(default_factory=dict)
    records: list[SpecAttestation] = Field(default_factory=list)


class VerificationAttestation(BaseModel):
    passed: bool
    findings_count: int
    lint_tests_enabled: bool = False
    findings: list[VerifyFinding] = Field(default_factory=list)


class JUnitAttestation(BaseModel):
    sources: list[str] = Field(default_factory=list)
    cases: int = 0
    passed: int = 0
    failures: int = 0
    errors: int = 0
    skipped: int = 0


class SarifAttestation(BaseModel):
    sources: list[str] = Field(default_factory=list)
    runs: int = 0
    findings_total: int = 0
    errors: int = 0
    warnings: int = 0
    notes: int = 0


class TruthBundle(BaseModel):
    schema_version: Literal[1] = 1
    project: str
    mode: str
    locale: str
    version: str | None = None
    generated_at: str
    git: GitAttestation
    constitution: FileDigest
    roadmap: RoadmapAttestation
    decisions: DecisionsSummary
    specs: SpecsSummary
    verification: VerificationAttestation
    junit: JUnitAttestation | None = None
    sarif: SarifAttestation | None = None
    bundle_sha256: str = ""


class AttestVerifyResult(BaseModel):
    passed: bool
    integrity_ok: bool
    drift_ok: bool
    bundle_path: str
    bundle_sha256: str | None = None
    computed_sha256: str | None = None
    mismatches: list[str] = Field(default_factory=list)


_AC_CHECKBOX_RE = re.compile(r"^\s*-\s*\[(?P<mark>[ xX])\]\s+\*\*AC-\d+:", re.MULTILINE)


def _sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _sha256_file(path: Path) -> str | None:
    if not path.is_file():
        return None
    return _sha256_bytes(path.read_bytes())


def _normalize_rel(path: Path, cwd: Path) -> str:
    try:
        return path.resolve().relative_to(cwd.resolve()).as_posix()
    except ValueError:
        return path.as_posix()


def _collect_git_metadata(cwd: Path) -> GitAttestation:
    def _run(args: list[str]) -> str | None:
        try:
            proc = subprocess.run(
                ["git", *args],
                cwd=cwd,
                capture_output=True,
                text=True,
                check=False,
            )
        except OSError:
            return None
        if proc.returncode != 0:
            return None
        return proc.stdout.strip()

    commit = _run(["rev-parse", "HEAD"])
    if not commit:
        return GitAttestation()
    branch = _run(["rev-parse", "--abbrev-ref", "HEAD"])
    porcelain = _run(["status", "--porcelain"])
    dirty = bool(porcelain) if porcelain is not None else None
    return GitAttestation(commit=commit, branch=branch or None, dirty=dirty)


def _count_acceptance_criteria(spec: SpecRecord) -> tuple[int, int]:
    if not spec.primary_file.is_file():
        return 0, 0
    try:
        text = spec.primary_file.read_text(encoding="utf-8")
    except OSError:
        return 0, 0
    checked = 0
    total = 0
    for match in _AC_CHECKBOX_RE.finditer(text):
        total += 1
        if match.group("mark").lower() == "x":
            checked += 1
    return checked, total


def _parse_junit_files(paths: list[Path], cwd: Path) -> JUnitAttestation:
    total_cases = 0
    total_failures = 0
    total_errors = 0
    total_skipped = 0
    sources: list[str] = []

    for p in paths:
        if not p.is_file():
            raise AttestError(f"JUnit XML file not found: {p}")
        sources.append(_normalize_rel(p, cwd))
        try:
            root = ET.parse(p).getroot()
        except ET.ParseError as exc:
            raise AttestError(f"Invalid JUnit XML in '{p}': {exc}") from exc

        suites = [root] if root.tag == "testsuite" else list(root.findall(".//testsuite"))
        if suites:
            for suite in suites:
                cases = list(suite.findall("testcase"))
                if cases:
                    total_cases += len(cases)
                    for tc in cases:
                        if tc.find("failure") is not None:
                            total_failures += 1
                        elif tc.find("error") is not None:
                            total_errors += 1
                        elif tc.find("skipped") is not None:
                            total_skipped += 1
                else:
                    total_cases += int(suite.attrib.get("tests", "0") or 0)
                    total_failures += int(suite.attrib.get("failures", "0") or 0)
                    total_errors += int(suite.attrib.get("errors", "0") or 0)
                    total_skipped += int(suite.attrib.get("skipped", "0") or 0)

    passed = max(0, total_cases - total_failures - total_errors - total_skipped)
    return JUnitAttestation(
        sources=sorted(sources),
        cases=total_cases,
        passed=passed,
        failures=total_failures,
        errors=total_errors,
        skipped=total_skipped,
    )


def _parse_sarif_files(paths: list[Path], cwd: Path) -> SarifAttestation:
    runs_count = 0
    findings_total = 0
    errors = 0
    warnings = 0
    notes = 0
    sources: list[str] = []

    for p in paths:
        if not p.is_file():
            raise AttestError(f"SARIF file not found: {p}")
        sources.append(_normalize_rel(p, cwd))
        try:
            payload = json.loads(p.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as exc:
            raise AttestError(f"Invalid SARIF JSON in '{p}': {exc}") from exc
        if not isinstance(payload, dict) or not isinstance(payload.get("runs"), list):
            raise AttestError(f"Invalid SARIF 2.1.0 document (missing 'runs' list): {p}")

        for run in payload["runs"]:
            if not isinstance(run, dict):
                continue
            runs_count += 1
            results = run.get("results") or []
            if not isinstance(results, list):
                continue
            for item in results:
                if not isinstance(item, dict):
                    continue
                findings_total += 1
                level = str(item.get("level", "warning")).lower()
                if level == "error":
                    errors += 1
                elif level == "note":
                    notes += 1
                else:
                    warnings += 1

    return SarifAttestation(
        sources=sorted(sources),
        runs=runs_count,
        findings_total=findings_total,
        errors=errors,
        warnings=warnings,
        notes=notes,
    )


def compute_bundle_sha256(bundle: TruthBundle) -> str:
    """Compute canonical SHA-256 digest excluding `bundle_sha256` and `generated_at`."""
    payload = bundle.model_dump(mode="json", exclude={"bundle_sha256", "generated_at"})
    canonical = json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    return _sha256_bytes(canonical.encode("utf-8"))


def build_truth_bundle(
    config: ProjectConfig,
    cwd: Path,
    *,
    junit_paths: list[Path] | None = None,
    sarif_paths: list[Path] | None = None,
    lint_tests: bool | None = None,
    version_override: str | None = None,
) -> TruthBundle:
    """Build a deterministic Truth Bundle for the repository at `cwd`."""
    resolved_version = version_override
    if resolved_version is None:
        try:
            ver_info = detect_project_version(cwd)
            resolved_version = ver_info.version
        except Exception:  # noqa: BLE001
            resolved_version = None

    constitution_path = (cwd / config.paths.constitution_file).resolve()
    constitution = FileDigest(
        path=config.paths.constitution_file.replace("\\", "/"),
        exists=constitution_path.is_file(),
        sha256=_sha256_file(constitution_path),
    )

    roadmap_path = (cwd / config.paths.roadmap_file).resolve()
    roadmap_drift, _ = diff_roadmap(config, cwd)
    roadmap = RoadmapAttestation(
        path=config.paths.roadmap_file.replace("\\", "/"),
        exists=roadmap_path.is_file(),
        sha256=_sha256_file(roadmap_path),
        has_drift=roadmap_drift,
    )

    specs, _ = discover_specs(config, cwd)
    all_decisions = collect_decisions(specs, status="all", config=config, cwd=cwd)
    decision_records: list[DecisionAttestation] = []
    active_decision_count = 0
    for dec in sorted(all_decisions, key=lambda d: d.id):
        if dec.status == "active":
            active_decision_count += 1
        dec_payload = json.dumps(
            {
                "id": dec.id,
                "status": dec.status,
                "choice": dec.choice,
                "reason": dec.reason,
                "rejected": dec.rejected,
                "scope": dec.scope,
            },
            sort_keys=True,
            separators=(",", ":"),
        )
        decision_records.append(
            DecisionAttestation(
                id=dec.id,
                status=dec.status,
                title=dec.choice,
                scope=sorted(dec.scope),
                content_sha256=_sha256_bytes(dec_payload.encode("utf-8")),
            )
        )

    by_status: dict[str, int] = {}
    spec_records: list[SpecAttestation] = []
    for spec in sorted(specs, key=lambda s: s.id):
        st = spec.status
        by_status[st] = by_status.get(st, 0) + 1
        ac_checked, ac_total = _count_acceptance_criteria(spec)
        linked_targets = sorted(
            {p.replace("\\", "/") for paths in spec.linked_tests.values() for p in paths}
        )
        spec_records.append(
            SpecAttestation(
                id=spec.id,
                kind=spec.kind,
                status=st,
                version=spec.version,
                title=spec.title,
                path=_normalize_rel(spec.primary_file, cwd),
                content_sha256=_sha256_file(spec.primary_file) or "",
                ac_checked=ac_checked,
                ac_total=ac_total,
                tests_required=bool(spec.tests_required),
                tests_paths=linked_targets,
                links=[f"{lnk.provider}:{lnk.ref}" for lnk in spec.links],
            )
        )

    effective_lint_tests = config.verify.lint_tests if lint_tests is None else lint_tests
    verify_report = verify_repository(
        config,
        cwd,
        lint_tests=effective_lint_tests,
    )
    verification = VerificationAttestation(
        passed=verify_report.passed,
        findings_count=len(verify_report.findings),
        lint_tests_enabled=effective_lint_tests,
        findings=verify_report.findings,
    )

    junit = _parse_junit_files(junit_paths, cwd) if junit_paths else None
    sarif = _parse_sarif_files(sarif_paths, cwd) if sarif_paths else None

    bundle = TruthBundle(
        project=config.project,
        mode=config.mode,
        locale=config.locale,
        version=resolved_version,
        generated_at=datetime.now(UTC).isoformat().replace("+00:00", "Z"),
        git=_collect_git_metadata(cwd),
        constitution=constitution,
        roadmap=roadmap,
        decisions=DecisionsSummary(
            total=len(decision_records),
            active=active_decision_count,
            records=decision_records,
        ),
        specs=SpecsSummary(
            total=len(spec_records),
            by_status=dict(sorted(by_status.items())),
            records=spec_records,
        ),
        verification=verification,
        junit=junit,
        sarif=sarif,
    )
    bundle.bundle_sha256 = compute_bundle_sha256(bundle)
    return bundle


def verify_truth_bundle(
    bundle_path: Path,
    config: ProjectConfig,
    cwd: Path,
) -> AttestVerifyResult:
    """Verify a Truth Bundle's SHA-256 integrity and compare against live repo truth."""
    rel_bundle = _normalize_rel(bundle_path, cwd)
    if not bundle_path.is_file():
        return AttestVerifyResult(
            passed=False,
            integrity_ok=False,
            drift_ok=False,
            bundle_path=rel_bundle,
            mismatches=[f"Truth bundle file not found: {bundle_path}"],
        )

    try:
        raw = json.loads(bundle_path.read_text(encoding="utf-8"))
        bundle = TruthBundle.model_validate(raw)
    except (OSError, json.JSONDecodeError, ValidationError) as exc:
        return AttestVerifyResult(
            passed=False,
            integrity_ok=False,
            drift_ok=False,
            bundle_path=rel_bundle,
            mismatches=[f"Invalid Truth Bundle JSON: {exc}"],
        )

    mismatches: list[str] = []
    computed = compute_bundle_sha256(bundle)
    integrity_ok = bool(bundle.bundle_sha256) and bundle.bundle_sha256 == computed
    if not integrity_ok:
        mismatches.append(
            f"Bundle SHA-256 mismatch (tampered): expected '{bundle.bundle_sha256}', "
            f"computed '{computed}'."
        )

    # Compare live constitution & spec content hashes against bundle
    live_const_sha = _sha256_file((cwd / config.paths.constitution_file).resolve())
    if live_const_sha != bundle.constitution.sha256:
        mismatches.append(
            f"Constitution hash drift: bundle has '{bundle.constitution.sha256}', "
            f"live repo has '{live_const_sha}'."
        )

    live_specs, _ = discover_specs(config, cwd)
    live_map = {s.id: (_sha256_file(s.primary_file) or "") for s in live_specs}
    bundle_map = {s.id: s.content_sha256 for s in bundle.specs.records}

    for sid, b_sha in sorted(bundle_map.items()):
        if sid not in live_map:
            mismatches.append(f"Spec '{sid}' present in bundle is missing from live repository.")
        elif live_map[sid] != b_sha:
            mismatches.append(
                f"Spec '{sid}' content drift: bundle has '{b_sha[:12]}', "
                f"live repo has '{live_map[sid][:12]}'."
            )
    for sid in sorted(live_map):
        if sid not in bundle_map:
            mismatches.append(f"Spec '{sid}' in live repository is not attested in bundle.")

    drift_ok = len(mismatches) == (0 if integrity_ok else 1)
    return AttestVerifyResult(
        passed=integrity_ok and drift_ok,
        integrity_ok=integrity_ok,
        drift_ok=drift_ok,
        bundle_path=rel_bundle,
        bundle_sha256=bundle.bundle_sha256 or None,
        computed_sha256=computed,
        mismatches=mismatches,
    )
