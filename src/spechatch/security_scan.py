"""Layer 2 configurable external security scanner orchestrator and SARIF 2.1.0 exporter."""

from __future__ import annotations

import json
import shlex
import shutil
import subprocess
from importlib.metadata import PackageNotFoundError, version
from pathlib import Path
from typing import Any, Literal

from pydantic import BaseModel, Field

from spechatch.config import ProjectConfig, SecurityScannerConfig
from spechatch.security_audit import (
    SEVERITY_RANK,
    SecurityAuditReport,
    SecurityFinding,
    Severity,
    redact_secrets_in_text,
    run_security_audit,
)

ScannerStatus = Literal["passed", "failed", "missing", "error"]

SARIF_SCHEMA_URL = "https://raw.githubusercontent.com/oasis-tcs/sarif-spec/main/sarif-2.1/schema/sarif-schema-2.1.0.json"


class SecurityScanError(Exception):
    """Raised when `spechatch security scan` arguments or scanner names are invalid."""


class ScannerRunResult(BaseModel):
    """Execution summary for a single configured external security scanner."""

    name: str
    command: str
    format: str
    exit_code: int | None = None
    status: ScannerStatus
    findings_count: int = 0
    error: str | None = None


class SecurityScanReport(BaseModel):
    """Structured result returned by `run_security_scan()`."""

    project: str
    passed: bool
    fail_on: Severity
    include_audit: bool = False
    scanners_run: list[ScannerRunResult] = Field(default_factory=list)
    summary_by_severity: dict[str, int] = Field(default_factory=dict)
    findings: list[SecurityFinding] = Field(default_factory=list)


def _redact_finding(finding: SecurityFinding) -> SecurityFinding:
    return finding.model_copy(
        update={
            "message": redact_secrets_in_text(finding.message),
            "remediation": redact_secrets_in_text(finding.remediation),
            "redacted_preview": (
                redact_secrets_in_text(finding.redacted_preview)
                if finding.redacted_preview is not None
                else None
            ),
        }
    )


def _normalize_severity(raw: str | None, fallback: Severity) -> Severity:
    if not raw:
        return fallback
    val = raw.strip().lower()
    if val in {"critical", "fatal"}:
        return "critical"
    if val in {"high", "error"}:
        return "high"
    if val in {"medium", "moderate", "warning", "warn"}:
        return "medium"
    if val in {"low", "info", "note"}:
        return "low"
    return fallback


def _rel_path(cwd: Path, raw_path: str | None) -> str:
    if not raw_path:
        return "."
    p = Path(raw_path)
    if p.is_absolute():
        try:
            return p.relative_to(cwd).as_posix()
        except ValueError:
            return p.as_posix()
    return p.as_posix()


def _parse_ruff_json(
    scanner_name: str,
    cwd: Path,
    stdout: str,
    default_severity: Severity,
) -> list[SecurityFinding]:
    data = json.loads(stdout) if stdout.strip() else []
    if not isinstance(data, list):
        return []
    findings: list[SecurityFinding] = []
    for item in data:
        if not isinstance(item, dict):
            continue
        code = str(item.get("code") or "ruff")
        msg = str(item.get("message") or "Ruff security finding")
        loc = item.get("location") or {}
        row = loc.get("row") if isinstance(loc, dict) else None
        findings.append(
            SecurityFinding(
                code=f"{scanner_name}:{code}",
                category="scanner",
                severity=default_severity,
                message=msg,
                file=_rel_path(cwd, item.get("filename")),
                line=int(row) if isinstance(row, int) else None,
                remediation=f"Resolve ruff rule `{code}` reported by scanner `{scanner_name}`.",
            )
        )
    return findings


def _parse_pip_audit_json(
    scanner_name: str,
    stdout: str,
    default_severity: Severity,
) -> list[SecurityFinding]:
    data = json.loads(stdout) if stdout.strip() else {}
    deps = data.get("dependencies", []) if isinstance(data, dict) else []
    findings: list[SecurityFinding] = []
    for dep in deps:
        if not isinstance(dep, dict):
            continue
        pkg = str(dep.get("name") or "unknown")
        ver = str(dep.get("version") or "?")
        for vuln in dep.get("vulns") or []:
            if not isinstance(vuln, dict):
                continue
            vid = str(vuln.get("id") or "VULN")
            desc = str(vuln.get("description") or f"Vulnerability {vid} in {pkg}=={ver}").strip()
            fixes = vuln.get("fix_versions") or []
            fix_hint = (
                f"Upgrade `{pkg}` to {', '.join(str(f) for f in fixes)}."
                if fixes
                else f"Review advisory `{vid}` for `{pkg}=={ver}`."
            )
            findings.append(
                SecurityFinding(
                    code=f"{scanner_name}:{vid}",
                    category="scanner",
                    severity=_normalize_severity(vuln.get("severity"), default_severity),
                    message=f"{pkg}=={ver}: {desc}",
                    file="pyproject.toml",
                    remediation=fix_hint,
                )
            )
    return findings


def _parse_npm_audit_json(
    scanner_name: str,
    stdout: str,
    default_severity: Severity,
) -> list[SecurityFinding]:
    data = json.loads(stdout) if stdout.strip() else {}
    vulns = data.get("vulnerabilities", {}) if isinstance(data, dict) else {}
    if not isinstance(vulns, dict):
        return []
    findings: list[SecurityFinding] = []
    for pkg, info in vulns.items():
        if not isinstance(info, dict):
            continue
        sev = _normalize_severity(info.get("severity"), default_severity)
        via = info.get("via") or []
        titles: list[str] = []
        if isinstance(via, list):
            for entry in via:
                if isinstance(entry, dict) and entry.get("title"):
                    titles.append(str(entry["title"]))
                elif isinstance(entry, str):
                    titles.append(entry)
        detail = "; ".join(titles) if titles else f"Vulnerable package `{pkg}`"
        findings.append(
            SecurityFinding(
                code=f"{scanner_name}:{pkg}",
                category="scanner",
                severity=sev,
                message=f"{pkg} ({info.get('range', '*')}): {detail}",
                file="package.json",
                remediation=f"Run `npm audit fix` or upgrade `{pkg}` to a patched version.",
            )
        )
    return findings


def _parse_bandit_json(
    scanner_name: str,
    cwd: Path,
    stdout: str,
    default_severity: Severity,
) -> list[SecurityFinding]:
    data = json.loads(stdout) if stdout.strip() else {}
    results = data.get("results", []) if isinstance(data, dict) else []
    findings: list[SecurityFinding] = []
    for item in results:
        if not isinstance(item, dict):
            continue
        test_id = str(item.get("test_id") or "BANDIT")
        sev = _normalize_severity(item.get("issue_severity"), default_severity)
        line_no = item.get("line_number")
        findings.append(
            SecurityFinding(
                code=f"{scanner_name}:{test_id}",
                category="scanner",
                severity=sev,
                message=str(item.get("issue_text") or f"Bandit finding {test_id}"),
                file=_rel_path(cwd, item.get("filename")),
                line=int(line_no) if isinstance(line_no, int) else None,
                remediation=str(item.get("more_info") or f"Address Bandit check `{test_id}`."),
            )
        )
    return findings


def _parse_sarif_json(
    scanner_name: str,
    cwd: Path,
    stdout: str,
    default_severity: Severity,
) -> list[SecurityFinding]:
    data = json.loads(stdout) if stdout.strip() else {}
    runs = data.get("runs", []) if isinstance(data, dict) else []
    findings: list[SecurityFinding] = []
    for run in runs:
        if not isinstance(run, dict):
            continue
        for res in run.get("results") or []:
            if not isinstance(res, dict):
                continue
            rule_id = str(res.get("ruleId") or "sarif")
            level = res.get("level")
            msg_obj = res.get("message") or {}
            msg = (
                str(msg_obj.get("text"))
                if isinstance(msg_obj, dict) and msg_obj.get("text")
                else f"Finding {rule_id}"
            )
            file_path = "."
            line_no: int | None = None
            locations = res.get("locations") or []
            if isinstance(locations, list) and locations:
                phys = (
                    locations[0].get("physicalLocation") if isinstance(locations[0], dict) else None
                )
                if isinstance(phys, dict):
                    art = phys.get("artifactLocation") or {}
                    if isinstance(art, dict) and art.get("uri"):
                        file_path = _rel_path(cwd, str(art["uri"]))
                    reg = phys.get("region") or {}
                    if isinstance(reg, dict) and isinstance(reg.get("startLine"), int):
                        line_no = int(reg["startLine"])
            findings.append(
                SecurityFinding(
                    code=f"{scanner_name}:{rule_id}",
                    category="scanner",
                    severity=_normalize_severity(level, default_severity),
                    message=msg,
                    file=file_path,
                    line=line_no,
                    remediation=f"Resolve SARIF rule `{rule_id}` reported by `{scanner_name}`.",
                )
            )
    return findings


def _parse_exit_code(
    scanner_name: str,
    exit_code: int,
    stdout: str,
    stderr: str,
    default_severity: Severity,
) -> list[SecurityFinding]:
    if exit_code == 0:
        return []
    combined = (stderr.strip() or stdout.strip() or f"Exited with code {exit_code}").splitlines()
    snippet = " | ".join(line.strip() for line in combined[:3] if line.strip())
    return [
        SecurityFinding(
            code=f"{scanner_name}:exit-{exit_code}",
            category="scanner",
            severity=default_severity,
            message=f"Scanner `{scanner_name}` failed (exit {exit_code}): {snippet}",
            file=".",
            remediation=f"Inspect and resolve issues reported by `{scanner_name}`.",
        )
    ]


def _extract_leading_executable(command: str) -> str | None:
    try:
        tokens = shlex.split(command)
    except ValueError:
        return None
    if not tokens:
        return None
    return tokens[0]


def _execute_single_scanner(
    name: str,
    cfg: SecurityScannerConfig,
    cwd: Path,
) -> tuple[ScannerRunResult, list[SecurityFinding]]:
    lead = _extract_leading_executable(cfg.command)
    if lead and "/" not in lead and "\\" not in lead and shutil.which(lead) is None:
        return (
            ScannerRunResult(
                name=name,
                command=cfg.command,
                format=cfg.format,
                exit_code=None,
                status="missing",
                findings_count=0,
                error=f"Executable '{lead}' not found on PATH.",
            ),
            [],
        )

    try:
        proc = subprocess.run(
            cfg.command,
            cwd=cwd,
            shell=True,
            capture_output=True,
            text=True,
            timeout=cfg.timeout_seconds,
            check=False,
        )
    except subprocess.TimeoutExpired:
        return (
            ScannerRunResult(
                name=name,
                command=cfg.command,
                format=cfg.format,
                exit_code=None,
                status="error",
                findings_count=0,
                error=f"Scanner timed out after {cfg.timeout_seconds}s.",
            ),
            [],
        )
    except OSError as exc:
        return (
            ScannerRunResult(
                name=name,
                command=cfg.command,
                format=cfg.format,
                exit_code=None,
                status="missing",
                findings_count=0,
                error=str(exc),
            ),
            [],
        )

    if proc.returncode == 127:
        return (
            ScannerRunResult(
                name=name,
                command=cfg.command,
                format=cfg.format,
                exit_code=127,
                status="missing",
                findings_count=0,
                error=redact_secrets_in_text(
                    proc.stderr.strip() or "Command not found (exit 127)."
                ),
            ),
            [],
        )

    try:
        if cfg.format == "ruff-json":
            findings = _parse_ruff_json(name, cwd, proc.stdout, cfg.severity)
        elif cfg.format == "pip-audit-json":
            findings = _parse_pip_audit_json(name, proc.stdout, cfg.severity)
        elif cfg.format == "npm-audit-json":
            findings = _parse_npm_audit_json(name, proc.stdout, cfg.severity)
        elif cfg.format == "bandit-json":
            findings = _parse_bandit_json(name, cwd, proc.stdout, cfg.severity)
        elif cfg.format == "sarif":
            findings = _parse_sarif_json(name, cwd, proc.stdout, cfg.severity)
        else:
            findings = _parse_exit_code(
                name, proc.returncode, proc.stdout, proc.stderr, cfg.severity
            )
    except json.JSONDecodeError as exc:
        if proc.returncode == 0:
            findings = []
        else:
            return (
                ScannerRunResult(
                    name=name,
                    command=cfg.command,
                    format=cfg.format,
                    exit_code=proc.returncode,
                    status="error",
                    findings_count=0,
                    error=redact_secrets_in_text(f"Failed to parse {cfg.format} output: {exc}"),
                ),
                [],
            )

    redacted_findings = [_redact_finding(f) for f in findings]
    status: ScannerStatus = "passed" if not redacted_findings and proc.returncode == 0 else "failed"
    return (
        ScannerRunResult(
            name=name,
            command=cfg.command,
            format=cfg.format,
            exit_code=proc.returncode,
            status=status,
            findings_count=len(redacted_findings),
        ),
        redacted_findings,
    )


def run_security_scan(
    config: ProjectConfig,
    cwd: Path,
    *,
    scanner_names: list[str] | None = None,
    include_audit: bool = False,
    fail_on: Severity | None = None,
    allow_missing: bool = False,
    global_env: Path | None = None,
) -> SecurityScanReport:
    """Execute configured external security scanners and optionally merge Layer 1 audit findings."""
    effective_fail_on: Severity = fail_on or config.security.fail_on
    configured = config.security.scanners

    if scanner_names:
        unknown = [n for n in scanner_names if n not in configured]
        if unknown:
            raise SecurityScanError(
                f"Unknown security scanner(s): {', '.join(unknown)}. "
                f"Configured: {', '.join(sorted(configured)) or '(none)'}."
            )
        selected = [(n, configured[n]) for n in scanner_names]
    else:
        selected = list(configured.items())

    scanners_run: list[ScannerRunResult] = []
    findings: list[SecurityFinding] = []

    if include_audit:
        audit_report = run_security_audit(
            config,
            cwd,
            fail_on=effective_fail_on,
            global_env=global_env,
        )
        findings.extend(audit_report.findings)

    for name, scanner_cfg in selected:
        run_result, scanner_findings = _execute_single_scanner(name, scanner_cfg, cwd)
        scanners_run.append(run_result)
        findings.extend(scanner_findings)

    summary: dict[str, int] = {"critical": 0, "high": 0, "medium": 0, "low": 0}
    for f in findings:
        summary[f.severity] = summary.get(f.severity, 0) + 1

    threshold = SEVERITY_RANK[effective_fail_on]
    has_blocking_finding = any(SEVERITY_RANK[f.severity] >= threshold for f in findings)
    has_scanner_error = any(r.status == "error" for r in scanners_run)
    has_blocking_missing = (not allow_missing) and any(r.status == "missing" for r in scanners_run)

    return SecurityScanReport(
        project=config.project,
        passed=not (has_blocking_finding or has_scanner_error or has_blocking_missing),
        fail_on=effective_fail_on,
        include_audit=include_audit,
        scanners_run=scanners_run,
        summary_by_severity=summary,
        findings=findings,
    )


def _sarif_level(severity: Severity) -> str:
    if severity in ("critical", "high"):
        return "error"
    if severity == "medium":
        return "warning"
    return "note"


def render_sarif(report: SecurityAuditReport | SecurityScanReport) -> dict[str, Any]:
    """Render a `SecurityAuditReport` or `SecurityScanReport` as SARIF 2.1.0 JSON."""
    try:
        pkg_ver = version("spechatch")
    except PackageNotFoundError:
        pkg_ver = "0.1.0"

    rules_by_id: dict[str, dict[str, Any]] = {}
    results: list[dict[str, Any]] = []

    for finding in report.findings:
        safe_message = redact_secrets_in_text(finding.message)
        safe_remediation = redact_secrets_in_text(finding.remediation)
        if finding.code not in rules_by_id:
            rules_by_id[finding.code] = {
                "id": finding.code,
                "shortDescription": {"text": safe_message},
                "help": {"text": safe_remediation},
                "properties": {
                    "category": finding.category,
                    "severity": finding.severity,
                },
            }
        phys: dict[str, Any] = {"artifactLocation": {"uri": finding.file}}
        if finding.line is not None and finding.line > 0:
            phys["region"] = {"startLine": finding.line}
        result_props: dict[str, Any] = {
            "category": finding.category,
            "severity": finding.severity,
            "remediation": safe_remediation,
        }
        if finding.redacted_preview is not None:
            result_props["redacted_preview"] = redact_secrets_in_text(finding.redacted_preview)
        results.append(
            {
                "ruleId": finding.code,
                "level": _sarif_level(finding.severity),
                "message": {"text": safe_message},
                "locations": [{"physicalLocation": phys}],
                "properties": result_props,
            }
        )

    return {
        "$schema": SARIF_SCHEMA_URL,
        "version": "2.1.0",
        "runs": [
            {
                "tool": {
                    "driver": {
                        "name": "spechatch",
                        "version": pkg_ver,
                        "informationUri": "https://spechatch.dev",
                        "rules": list(rules_by_id.values()),
                    }
                },
                "results": results,
            }
        ],
    }
