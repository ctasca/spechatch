"""Offline-first Fibonacci complexity estimation, task roll-ups, and calibration anchors."""

from __future__ import annotations

from datetime import datetime
from pathlib import Path
from typing import Any

import yaml
from pydantic import BaseModel, Field

from spechatch.config import ProjectConfig
from spechatch.specs import (
    FIBONACCI_DECK,
    SpecRecord,
    discover_specs,
    parse_frontmatter,
    sum_task_points,
)


class EstimateError(Exception):
    """Raised on invalid Fibonacci estimates, missing specs, or missing task points."""


class EstimateUpdateResult(BaseModel):
    """Result returned when setting, rolling up, or clearing a spec estimate."""

    spec_id: str
    kind: str
    title: str
    previous_estimate: int | None = None
    estimate: int | None = None
    raw_task_sum: int | None = None
    split_recommended: bool = False
    path: str


class CalibrationAnchor(BaseModel):
    """Completed spec serving as a reference anchor for a Fibonacci card."""

    id: str
    kind: str
    title: str
    estimate: int
    version: str | None = None
    tasks_total: int = 0


class CalibrationReport(BaseModel):
    """Grouped calibration anchors from completed specs for Planning Poker rounds."""

    total_estimated_done: int = 0
    deck: list[int] = Field(default_factory=lambda: list(FIBONACCI_DECK))
    anchors_by_card: dict[str, list[CalibrationAnchor]] = Field(default_factory=dict)


def validate_fibonacci_card(value: int) -> int:
    """Validate that `value` is a member of the strict Fibonacci deck."""
    if value not in FIBONACCI_DECK:
        raise EstimateError(
            f"Invalid Fibonacci estimate '{value}'. Allowed deck: {list(FIBONACCI_DECK)}."
        )
    return value


def nearest_fibonacci(total: int) -> int:
    """Round a positive integer sum up to the nearest Fibonacci deck card (capped at 21)."""
    if total <= 0:
        raise EstimateError("Task point total must be positive.")
    for card in FIBONACCI_DECK:
        if card >= total:
            return card
    return FIBONACCI_DECK[-1]


def _find_spec(config: ProjectConfig, cwd: Path, spec_id: str) -> SpecRecord:
    specs, _ = discover_specs(config, cwd)
    target = spec_id.strip().upper()
    for spec in specs:
        if spec.id.upper() == target:
            return spec
    raise EstimateError(f"Spec '{spec_id}' not found under '{config.paths.specs_dir}'.")


def _write_frontmatter_estimate(primary_file: Path, estimate: int | None) -> int | None:
    text = primary_file.read_text(encoding="utf-8")
    fm, body = parse_frontmatter(text)
    if fm is None:
        raise EstimateError(f"{primary_file}: missing YAML frontmatter.")

    previous_raw: Any = fm.get("estimate")
    previous: int | None = int(previous_raw) if isinstance(previous_raw, int) else None

    if estimate is None:
        fm.pop("estimate", None)
    else:
        fm["estimate"] = estimate
    fm["updated"] = datetime.now().strftime("%Y-%m-%d %H:%M")

    dumped = yaml.safe_dump(fm, sort_keys=False, allow_unicode=True).rstrip("\n")
    primary_file.write_text(f"---\n{dumped}\n---\n{body}", encoding="utf-8")
    return previous


def set_spec_estimate(
    config: ProjectConfig,
    cwd: Path,
    spec_id: str,
    points: int,
) -> EstimateUpdateResult:
    """Validate and persist a Fibonacci `estimate:` value in a spec's frontmatter."""
    validated = validate_fibonacci_card(points)
    spec = _find_spec(config, cwd, spec_id)
    previous = _write_frontmatter_estimate(spec.primary_file, validated)
    try:
        rel = spec.primary_file.resolve().relative_to(cwd.resolve()).as_posix()
    except ValueError:
        rel = spec.primary_file.as_posix()
    return EstimateUpdateResult(
        spec_id=spec.id,
        kind=spec.kind,
        title=spec.title,
        previous_estimate=previous,
        estimate=validated,
        split_recommended=validated >= 13,
        path=rel,
    )


def estimate_spec_from_tasks(
    config: ProjectConfig,
    cwd: Path,
    spec_id: str,
) -> EstimateUpdateResult:
    """Sum `[N]` Fibonacci tags in `tasks.md`, round up to Fibonacci deck, and persist."""
    spec = _find_spec(config, cwd, spec_id)
    raw_sum = sum_task_points(spec.path)
    if raw_sum is None:
        raise EstimateError(
            f"No task point markers found in '{spec.id}' tasks.md. "
            "Annotate tasks like `- [ ] **T1 — ...** [3]` and re-run."
        )
    card = nearest_fibonacci(raw_sum)
    previous = _write_frontmatter_estimate(spec.primary_file, card)
    try:
        rel = spec.primary_file.resolve().relative_to(cwd.resolve()).as_posix()
    except ValueError:
        rel = spec.primary_file.as_posix()
    return EstimateUpdateResult(
        spec_id=spec.id,
        kind=spec.kind,
        title=spec.title,
        previous_estimate=previous,
        estimate=card,
        raw_task_sum=raw_sum,
        split_recommended=card >= 13,
        path=rel,
    )


def clear_spec_estimate(
    config: ProjectConfig,
    cwd: Path,
    spec_id: str,
) -> EstimateUpdateResult:
    """Remove `estimate:` from a spec's YAML frontmatter."""
    spec = _find_spec(config, cwd, spec_id)
    previous = _write_frontmatter_estimate(spec.primary_file, None)
    try:
        rel = spec.primary_file.resolve().relative_to(cwd.resolve()).as_posix()
    except ValueError:
        rel = spec.primary_file.as_posix()
    return EstimateUpdateResult(
        spec_id=spec.id,
        kind=spec.kind,
        title=spec.title,
        previous_estimate=previous,
        estimate=None,
        split_recommended=False,
        path=rel,
    )


def build_calibration_anchors(
    config: ProjectConfig,
    cwd: Path,
    *,
    limit_per_card: int = 3,
) -> CalibrationReport:
    """Build deterministic Fibonacci calibration anchors from completed specs."""
    specs, _ = discover_specs(config, cwd)
    complete_statuses = {
        name for name, defn in config.statuses.definitions.items() if defn.category == "complete"
    } or {"done"}

    grouped: dict[str, list[CalibrationAnchor]] = {}
    total = 0
    for spec in sorted(specs, key=lambda s: s.id, reverse=True):
        if spec.status not in complete_statuses or spec.estimate is None:
            continue
        total += 1
        key = str(spec.estimate)
        bucket = grouped.setdefault(key, [])
        if len(bucket) < limit_per_card:
            bucket.append(
                CalibrationAnchor(
                    id=spec.id,
                    kind=spec.kind,
                    title=spec.title,
                    estimate=spec.estimate,
                    version=spec.version,
                    tasks_total=spec.tasks_total,
                )
            )

    ordered = {str(card): grouped[str(card)] for card in FIBONACCI_DECK if str(card) in grouped}
    return CalibrationReport(
        total_estimated_done=total,
        anchors_by_card=ordered,
    )
