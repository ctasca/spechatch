"""Staged Git verification, roadmap drift check, and spec-to-implementation drift guard."""

from __future__ import annotations

import fnmatch
import subprocess
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, Field

from spechatch.agent_compiler import check_agent_compiler_drift
from spechatch.config import ProjectConfig
from spechatch.decisions import (
    check_stale_decision_scopes,
    collect_decisions,
    scope_matches_path,
    validate_decisions_integrity,
)
from spechatch.roadmap import diff_roadmap
from spechatch.runner import validate_specs
from spechatch.specs import SpecRecord, discover_specs


class VerifyError(Exception):
    """Raised when repository verification cannot inspect Git state."""


class VerifyFinding(BaseModel):
    """Single verification finding emitted by `spechatch verify`."""

    code: str
    message: str
    severity: Literal["error", "warning"] = "error"
    spec_id: str | None = None
    path: str | None = None


class VerifyReport(BaseModel):
    """Aggregated report returned by `verify_repository()`."""

    passed: bool
    mode: str
    specs_checked: int
    staged_files: list[str] = Field(default_factory=list)
    findings: list[VerifyFinding] = Field(default_factory=list)


def _normalize_rel(path_str: str) -> str:
    return path_str.replace("\\", "/").lstrip("./")


def get_staged_files(cwd: Path) -> list[str]:
    """Return repo-relative paths of files currently staged in Git."""
    proc = subprocess.run(
        ["git", "diff", "--cached", "--name-only", "--diff-filter=ACMRD"],
        cwd=cwd,
        capture_output=True,
        text=True,
        check=False,
    )
    if proc.returncode != 0:
        detail = proc.stderr.strip() or proc.stdout.strip() or "not a git repository"
        raise VerifyError(f"Failed to inspect staged Git files: {detail}")
    return [_normalize_rel(line.strip()) for line in proc.stdout.splitlines() if line.strip()]


def detect_spec_drift(
    config: ProjectConfig,
    specs: list[SpecRecord],
    staged_files: list[str],
) -> list[VerifyFinding]:
    """Detect staged code edits to files owned by `complete` specs without a spec update."""
    if not staged_files:
        return []

    specs_prefix = _normalize_rel(config.paths.specs_dir).rstrip("/") + "/"
    roadmap_rel = _normalize_rel(config.paths.roadmap_file)
    constitution_rel = _normalize_rel(config.paths.constitution_file)

    staged_spec_changes = [
        f
        for f in staged_files
        if f.startswith(specs_prefix) and f not in (roadmap_rel, constitution_rel)
    ]
    # If the commit already updates or adds a spec file, drift is explicitly tracked
    if staged_spec_changes:
        return []

    non_spec_staged = [f for f in staged_files if not f.startswith(specs_prefix)]
    if not non_spec_staged:
        return []

    complete_specs: list[SpecRecord] = []
    for spec in specs:
        status_def = config.statuses.definitions.get(spec.status)
        if status_def is not None and status_def.category == "complete":
            if spec.files or spec.contracts:
                complete_specs.append(spec)

    findings: list[VerifyFinding] = []
    for staged_file in non_spec_staged:
        for spec in complete_specs:
            patterns = [_normalize_rel(p) for p in (*spec.files, *spec.contracts)]
            if any(staged_file == pat or fnmatch.fnmatch(staged_file, pat) for pat in patterns):
                findings.append(
                    VerifyFinding(
                        code="spec_drift",
                        severity="warning" if config.mode == "advisory" else "error",
                        spec_id=spec.id,
                        path=staged_file,
                        message=(
                            f"Staged file '{staged_file}' is owned by completed spec '{spec.id}' "
                            "but no spec revision or new spec is staged. Run 'spechatch revise' "
                            "or stage the spec update first."
                        ),
                    )
                )
    return findings


def detect_active_decision_scopes(
    specs: list[SpecRecord],
    staged_files: list[str],
    *,
    config: ProjectConfig | None = None,
    cwd: Path | None = None,
) -> list[VerifyFinding]:
    """Emit non-blocking warnings when staged files match an active decision's `scope`."""
    if not staged_files:
        return []
    active_entries = collect_decisions(specs, status="active", config=config, cwd=cwd)
    findings: list[VerifyFinding] = []
    for staged_file in staged_files:
        for dec in active_entries:
            if not dec.scope:
                continue
            if scope_matches_path(dec.scope, staged_file, match_empty=False):
                rejected_part = f" Rejected: {', '.join(dec.rejected)}." if dec.rejected else ""
                spec_ctx = f" (spec {dec.spec_id})" if dec.spec_id else ""
                findings.append(
                    VerifyFinding(
                        code="active_decision_scope",
                        severity="warning",
                        spec_id=dec.spec_id,
                        path=staged_file,
                        message=(
                            f"Staged file '{staged_file}' is governed by active decision "
                            f"{dec.id}{spec_ctx}: {dec.choice}.{rejected_part} "
                            f"Reason: {dec.reason}"
                        ),
                    )
                )
    return findings


def verify_repository(
    config: ProjectConfig,
    cwd: Path,
    *,
    staged: bool = False,
    run_linked: bool = False,
    check_roadmap: bool = True,
    changed_files: list[str] | None = None,
    locale: str | None = None,
) -> VerifyReport:
    """Run spec validation, roadmap drift, and optional staged spec-implementation drift checks."""
    findings: list[VerifyFinding] = []
    default_severity: Literal["error", "warning"] = (
        "warning" if config.mode == "advisory" else "error"
    )

    spec_results = validate_specs(config, cwd, run_linked=run_linked)
    for res in spec_results:
        for issue in res.issues:
            findings.append(
                VerifyFinding(
                    code=issue.code,
                    message=issue.message,
                    severity="warning" if config.mode == "advisory" else issue.severity,
                    spec_id=issue.spec_id,
                    path=str(issue.path),
                )
            )

    if check_roadmap:
        has_drift, _ = diff_roadmap(config, cwd, locale=locale)
        if has_drift:
            findings.append(
                VerifyFinding(
                    code="roadmap_drift",
                    message=(
                        f"{config.paths.roadmap_file} is out of date. "
                        "Run 'spechatch roadmap sync' to update it."
                    ),
                    severity=default_severity,
                    path=config.paths.roadmap_file,
                )
            )

    specs, _ = discover_specs(config, cwd)
    for code, message, spec_id, path in validate_decisions_integrity(specs, config=config, cwd=cwd):
        findings.append(
            VerifyFinding(
                code=code,
                message=message,
                severity=default_severity,
                spec_id=spec_id,
                path=path,
            )
        )

    active_decisions = collect_decisions(specs, status="active", config=config, cwd=cwd)
    for code, message, owner_id, path in check_stale_decision_scopes(active_decisions, cwd):
        findings.append(
            VerifyFinding(
                code=code,
                message=message,
                severity="warning",
                spec_id=owner_id,
                path=path,
            )
        )

    staged_list: list[str] = []
    if changed_files is not None:
        staged_list = [_normalize_rel(f) for f in changed_files]
    elif staged:
        staged_list = get_staged_files(cwd)

    if staged_list:
        findings.extend(detect_spec_drift(config, specs, staged_list))
        findings.extend(detect_active_decision_scopes(specs, staged_list, config=config, cwd=cwd))

    if config.agents.compiler.enabled and not config.agents.compiler.gitignore_targets:
        drifted_targets = check_agent_compiler_drift(config, cwd)
        if drifted_targets:
            drift_sev: Literal["error", "warning"] = (
                "error" if config.mode == "strict" else "warning"
            )
            for rel_path in drifted_targets:
                findings.append(
                    VerifyFinding(
                        code="agent_compiler_drift",
                        severity=drift_sev,
                        message=(
                            f"Compiled agent target '{rel_path}' is out of sync with canonical sources. "
                            "Run 'spechatch agents sync' to recompile."
                        ),
                        path=rel_path,
                    )
                )

    has_errors = any(f.severity == "error" for f in findings)
    return VerifyReport(
        passed=not has_errors,
        mode=config.mode,
        specs_checked=len(spec_results),
        staged_files=staged_list,
        findings=findings,
    )
