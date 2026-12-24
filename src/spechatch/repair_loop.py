"""Bounded Repair Loop, Stall Detection, and Human Review Package (000136)."""

from __future__ import annotations

import hashlib
import json
import re
from datetime import UTC, datetime
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, Field, ValidationError

from spechatch.config import ProjectConfig
from spechatch.lessons import collect_lessons, match_lessons_for_files
from spechatch.specs import (
    SpecError,
    SpecRecord,
    compute_constitution_hash,
    compute_upstream_invalidation,
    discover_specs,
)
from spechatch.verify import verify_repository

RunVerdict = Literal["accepted", "repair_needed", "blocked", "exhausted"]

_AC_CHECKBOX_RE = re.compile(r"^\s*-\s*\[([ xX])\]\s*\*\*(AC-\d+[^*]*)\*\*(.*)$")


class DefectItem(BaseModel):
    """Single deterministic defect work order item."""

    code: str
    source: str = "verify"
    path: str | None = None
    message: str
    action: str = ""


class AttemptRecord(BaseModel):
    """Single bounded repair loop attempt snapshot."""

    attempt_number: int = Field(ge=1)
    timestamp: str
    verdict: RunVerdict
    unresolved_count: int = Field(ge=0)
    resolved_delta: int = 0
    defect_fingerprint: str
    defects: list[DefectItem] = Field(default_factory=list)


class RunLedger(BaseModel):
    """Persisted per-spec attempt/defect ledger stored in `.spechatch/runs/<spec_id>.json`."""

    spec_id: str
    max_attempts: int = Field(default=5, ge=1)
    stall_threshold: int = Field(default=2, ge=1)
    verdict: RunVerdict = "repair_needed"
    needs_human: bool = False
    consecutive_stalls: int = Field(default=0, ge=0)
    attempts: list[AttemptRecord] = Field(default_factory=list)

    def compact_summary(self) -> dict[str, object]:
        latest = self.attempts[-1] if self.attempts else None
        return {
            "attempt": len(self.attempts),
            "max_attempts": self.max_attempts,
            "stall_threshold": self.stall_threshold,
            "verdict": self.verdict,
            "needs_human": self.needs_human,
            "consecutive_stalls": self.consecutive_stalls,
            "unresolved_count": latest.unresolved_count if latest else 0,
            "resolved_delta": latest.resolved_delta if latest else 0,
        }


class ReviewPackage(BaseModel):
    """Deterministic single-command Human Review Package for `in_review` checkpoints."""

    spec_id: str
    kind: str
    title: str
    status: str
    version: str | None = None
    epic_id: str | None = None
    content_hash: str = ""
    constitution_hash: str | None = None
    ac_checked: int = 0
    ac_total: int = 0
    unchecked_acs: list[str] = Field(default_factory=list)
    tasks_done: int = 0
    tasks_total: int = 0
    verify_passed: bool = True
    verify_findings: list[dict[str, object]] = Field(default_factory=list)
    needs_revalidation: bool = False
    stale_upstream_ids: list[str] = Field(default_factory=list)
    matched_lessons: list[dict[str, object]] = Field(default_factory=list)
    repair_loop: dict[str, object] | None = None


def _run_ledger_path(cwd: Path, spec_id: str) -> Path:
    safe_id = re.sub(r"[^A-Za-z0-9._-]+", "_", spec_id.strip()) or "unknown"
    return (cwd / ".spechatch" / "runs" / f"{safe_id}.json").resolve()


def resolve_spec_limits(config: ProjectConfig, spec: SpecRecord | None) -> tuple[int, int]:
    """Return `(max_attempts, stall_threshold)` honoring per-spec `limits:` overrides."""
    max_attempts = config.verify.max_attempts
    stall_threshold = config.verify.stall_threshold
    if spec is not None and spec.limits is not None:
        if spec.limits.max_attempts is not None:
            max_attempts = spec.limits.max_attempts
        if spec.limits.stall_threshold is not None:
            stall_threshold = spec.limits.stall_threshold
    return max_attempts, stall_threshold


def compute_defect_fingerprint(defects: list[DefectItem]) -> str:
    """Compute a deterministic 16-char SHA-256 fingerprint over a set of defects."""
    if not defects:
        return "0" * 16
    canonical = sorted((d.code, d.source, d.path or "", d.message.strip()) for d in defects)
    raw = json.dumps(canonical, separators=(",", ":"), ensure_ascii=True)
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()[:16]


def load_run_ledger(cwd: Path, spec_id: str) -> RunLedger | None:
    """Load `.spechatch/runs/<spec_id>.json`, returning `None` if absent or corrupted."""
    path = _run_ledger_path(cwd, spec_id)
    if not path.is_file():
        return None
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
        return RunLedger.model_validate(raw)
    except (OSError, json.JSONDecodeError, ValidationError):
        return None


def reset_run_ledger(cwd: Path, spec_id: str) -> bool:
    """Delete `.spechatch/runs/<spec_id>.json` if present."""
    path = _run_ledger_path(cwd, spec_id)
    if path.is_file():
        path.unlink()
        return True
    return False


def record_attempt(
    config: ProjectConfig,
    cwd: Path,
    spec: SpecRecord,
    defects: list[DefectItem],
) -> RunLedger:
    """Append a verification/test attempt, detect stalls/exhaustion, and persist the ledger."""
    max_attempts, stall_threshold = resolve_spec_limits(config, spec)
    existing = load_run_ledger(cwd, spec.id)
    attempts = list(existing.attempts) if existing is not None else []
    prev = attempts[-1] if attempts else None
    consecutive_stalls = existing.consecutive_stalls if existing is not None else 0

    unresolved = len(defects)
    fingerprint = compute_defect_fingerprint(defects)
    resolved_delta = (prev.unresolved_count - unresolved) if prev is not None else 0

    if unresolved == 0:
        verdict: RunVerdict = "accepted"
        needs_human = False
        consecutive_stalls = 0
    else:
        stalled_this_step = False
        if prev is not None and (
            unresolved >= prev.unresolved_count or fingerprint == prev.defect_fingerprint
        ):
            stalled_this_step = True
        consecutive_stalls = consecutive_stalls + 1 if stalled_this_step else 0

        attempt_num = len(attempts) + 1
        if attempt_num >= max_attempts:
            verdict = "exhausted"
            needs_human = True
        elif consecutive_stalls >= stall_threshold:
            verdict = "blocked"
            needs_human = True
        else:
            verdict = "repair_needed"
            needs_human = False

    record = AttemptRecord(
        attempt_number=len(attempts) + 1,
        timestamp=datetime.now(UTC).isoformat(),
        verdict=verdict,
        unresolved_count=unresolved,
        resolved_delta=resolved_delta,
        defect_fingerprint=fingerprint,
        defects=defects,
    )
    attempts.append(record)
    ledger = RunLedger(
        spec_id=spec.id,
        max_attempts=max_attempts,
        stall_threshold=stall_threshold,
        verdict=verdict,
        needs_human=needs_human,
        consecutive_stalls=consecutive_stalls,
        attempts=attempts,
    )

    path = _run_ledger_path(cwd, spec.id)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp_path = path.with_suffix(".json.tmp")
    tmp_path.write_text(
        json.dumps(ledger.model_dump(mode="json"), indent=2) + "\n", encoding="utf-8"
    )
    tmp_path.replace(path)
    return ledger


def _parse_acceptance_criteria(primary_file: Path) -> tuple[int, int, list[str]]:
    checked = 0
    total = 0
    unchecked: list[str] = []
    try:
        text = primary_file.read_text(encoding="utf-8")
    except OSError:
        return 0, 0, []
    for line in text.splitlines():
        m = _AC_CHECKBOX_RE.match(line)
        if not m:
            continue
        total += 1
        mark = m.group(1).strip().lower()
        label = m.group(2).strip()
        tail = m.group(3).strip()
        if mark == "x":
            checked += 1
        else:
            unchecked.append(f"{label} {tail}".strip())
    return checked, total, unchecked


def build_review_package(config: ProjectConfig, cwd: Path, spec_id: str) -> ReviewPackage:
    """Build a deterministic Human Review Package for an `in_review` checkpoint."""
    specs, _ = discover_specs(config, cwd)
    spec = next((s for s in specs if s.id == spec_id), None)
    if spec is None:
        raise SpecError(f"Spec '{spec_id}' not found.")

    ac_checked, ac_total, unchecked_acs = _parse_acceptance_criteria(spec.primary_file)
    report = verify_repository(config, cwd, spec_id=spec.id, check_roadmap=False)
    stale_map = compute_upstream_invalidation(specs, depth=config.verify.invalidation_depth)
    stale_upstreams = stale_map.get(spec.id, [])

    active_lessons, _ = collect_lessons(config, cwd, status="active")
    touched = [*spec.scope, *spec.files]
    matched = match_lessons_for_files(active_lessons, touched, limit=5)

    ledger = load_run_ledger(cwd, spec.id)
    return ReviewPackage(
        spec_id=spec.id,
        kind=spec.kind,
        title=spec.title,
        status=spec.status,
        version=spec.version,
        epic_id=spec.epic_id,
        content_hash=spec.content_hash,
        constitution_hash=compute_constitution_hash(config, cwd),
        ac_checked=ac_checked,
        ac_total=ac_total,
        unchecked_acs=unchecked_acs,
        tasks_done=spec.tasks_done,
        tasks_total=spec.tasks_total,
        verify_passed=report.passed,
        verify_findings=[f.model_dump(mode="json") for f in report.findings],
        needs_revalidation=bool(stale_upstreams),
        stale_upstream_ids=stale_upstreams,
        matched_lessons=[
            {
                "id": item.id,
                "severity": item.severity,
                "title": item.title,
                "file_path": item.file_path,
            }
            for item in matched
        ],
        repair_loop=ledger.compact_summary() if ledger is not None else None,
    )


def render_review_package_markdown(pkg: ReviewPackage) -> str:
    """Render a deterministic Markdown Human Review Package for `in_review` sign-off."""
    lines: list[str] = [
        f"# Human Review Package — `{pkg.spec_id}` ({pkg.title})",
        "",
        "## 1. Artifact Identity & Provenance",
        f"- **Kind:** `{pkg.kind}` | **Status:** `{pkg.status}` | **Version:** `{pkg.version or '-'}`",
        f"- **Epic:** `{pkg.epic_id or '-'}`",
        f"- **Content Hash:** `{pkg.content_hash}`",
        f"- **Constitution Hash:** `{pkg.constitution_hash or '-'}`",
        "",
        "## 2. Acceptance Criteria & Tasks",
        f"- **Acceptance Criteria:** `{pkg.ac_checked}/{pkg.ac_total}` checked",
        f"- **Atomic Tasks:** `{pkg.tasks_done}/{pkg.tasks_total}` done",
    ]
    if pkg.unchecked_acs:
        lines.append("- **Unchecked ACs:**")
        for ac in pkg.unchecked_acs:
            lines.append(f"  - [ ] {ac}")

    lines.extend(
        [
            "",
            "## 3. Verification, Staleness & Lessons",
            f"- **Verify Gate:** `{'PASS' if pkg.verify_passed else 'FAIL'}` ({len(pkg.verify_findings)} finding(s))",
            f"- **Upstream Revalidation:** `{'STALE (' + ', '.join(pkg.stale_upstream_ids) + ')' if pkg.needs_revalidation else 'clean'}`",
        ]
    )
    if pkg.verify_findings:
        for finding in pkg.verify_findings:
            lines.append(
                f"  - `[{finding.get('severity')}] {finding.get('code')}`: {finding.get('message')}"
            )
    if pkg.matched_lessons:
        lines.append("- **Relevant Active Lessons (`LL-*`):**")
        for les in pkg.matched_lessons:
            lines.append(
                f"  - `{les['id']}` (`{les['severity']}`): {les['title']} (`{les['file_path']}`)"
            )

    lines.extend(["", "## 4. Bounded Repair Loop Telemetry"])
    if pkg.repair_loop is not None:
        rl = pkg.repair_loop
        lines.append(
            f"- **Verdict:** `{rl['verdict']}` | **Attempt:** `{rl['attempt']}/{rl['max_attempts']}` "
            f"| **Needs Human:** `{rl['needs_human']}` | **Consecutive Stalls:** `{rl['consecutive_stalls']}`"
        )
    else:
        lines.append("- No repair loop attempts recorded.")

    lines.extend(
        [
            "",
            "## 5. Human Checkpoint Sign-Off",
            "- [ ] Acceptance Criteria verified and complete",
            "- [ ] Upstream dependencies & scoped `LL-*` lessons reviewed",
            f"- [ ] Approve transition to `done` (`spechatch transition {pkg.spec_id} done`)",
            "",
        ]
    )
    return "\n".join(lines)
