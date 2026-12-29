"""Staged Git verification, roadmap drift check, and spec-to-implementation drift guard."""

from __future__ import annotations

import fnmatch
import subprocess
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, Field

from spechatch.agent_compiler import check_agent_compiler_drift
from spechatch.changelog import sync_changelog
from spechatch.config import ProjectConfig
from spechatch.decisions import (
    check_stale_decision_scopes,
    collect_decisions,
    scope_matches_path,
    validate_decisions_integrity,
)
from spechatch.lessons import (
    collect_lessons,
    find_dead_lesson_scopes,
    match_lessons_for_files,
)
from spechatch.links import find_unsafe_link_issues
from spechatch.roadmap import diff_roadmap
from spechatch.runner import validate_specs
from spechatch.specs import SpecRecord, compute_upstream_invalidation, discover_specs
from spechatch.test_lint import lint_linked_tests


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


IMPLEMENTATION_KINDS: frozenset[str] = frozenset({"spec", "bugfix", "hotfix"})

_SCOPE_CREEP_EXCLUDED_PATTERNS: tuple[str, ...] = (
    "tests/**",
    "test/**",
    "docs/**",
    ".github/**",
    ".agents/**",
    ".cursor/**",
    ".claude/**",
    ".codex/**",
    ".windsurf/**",
    ".spechatch/**",
    "README.md",
    "CHANGELOG.md",
    ".gitignore",
    ".env.example",
    ".dockerignore",
    "Makefile",
    "Justfile",
    "Taskfile.yml",
    "Dockerfile",
    "pyproject.toml",
    "uv.lock",
    "package.json",
    "package-lock.json",
    "pnpm-lock.yaml",
    "yarn.lock",
    "Cargo.lock",
    "go.sum",
    "poetry.lock",
    "composer.lock",
    "Gemfile.lock",
)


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


def get_diff_files(cwd: Path, base: str) -> list[str]:
    """Return repo-relative files changed on HEAD relative to merge-base with ``base``."""
    ref = base.strip()
    if not ref:
        raise VerifyError("Diff base ref must be non-empty.")
    proc = subprocess.run(
        ["git", "diff", "--name-only", "--diff-filter=ACMRD", f"{ref}...HEAD"],
        cwd=cwd,
        capture_output=True,
        text=True,
        check=False,
    )
    if proc.returncode != 0:
        detail = proc.stderr.strip() or proc.stdout.strip() or f"invalid git ref '{ref}'"
        raise VerifyError(f"Failed to inspect Git diff against '{ref}...HEAD': {detail}")
    return [_normalize_rel(line.strip()) for line in proc.stdout.splitlines() if line.strip()]


def _path_covered_by_spec(spec: SpecRecord, rel_path: str) -> bool:
    if spec.scope and scope_matches_path(spec.scope, rel_path, match_empty=False):
        return True
    patterns = [_normalize_rel(p) for p in (*spec.files, *spec.contracts)]
    return any(rel_path == pat or fnmatch.fnmatch(rel_path, pat) for pat in patterns)


def detect_spec_drift(
    config: ProjectConfig,
    specs: list[SpecRecord],
    staged_files: list[str],
    *,
    enable_live_spec_drift: bool | None = None,
) -> list[VerifyFinding]:
    """Detect code edits to files owned by `complete` specs without a spec update."""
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
    # If the commit/diff already updates or adds a spec file, drift is explicitly tracked
    if staged_spec_changes:
        return []

    non_spec_staged = [f for f in staged_files if not f.startswith(specs_prefix)]
    if not non_spec_staged:
        return []

    complete_file_specs: list[SpecRecord] = []
    complete_scoped_specs: list[SpecRecord] = []
    active_impl_specs: list[SpecRecord] = []
    for spec in specs:
        status_def = config.statuses.definitions.get(spec.status)
        if status_def is None:
            continue
        if status_def.category == "complete":
            if spec.files or spec.contracts:
                complete_file_specs.append(spec)
            if spec.kind in IMPLEMENTATION_KINDS and spec.scope:
                complete_scoped_specs.append(spec)
        elif status_def.category == "active" and spec.kind in IMPLEMENTATION_KINDS:
            active_impl_specs.append(spec)

    live_enabled = (
        config.verify.live_spec_drift if enable_live_spec_drift is None else enable_live_spec_drift
    )
    severity: Literal["error", "warning"] = "warning" if config.mode == "advisory" else "error"
    findings: list[VerifyFinding] = []
    flagged_pairs: set[tuple[str, str]] = set()

    for staged_file in non_spec_staged:
        for spec in complete_file_specs:
            patterns = [_normalize_rel(p) for p in (*spec.files, *spec.contracts)]
            if any(staged_file == pat or fnmatch.fnmatch(staged_file, pat) for pat in patterns):
                flagged_pairs.add((spec.id, staged_file))
                findings.append(
                    VerifyFinding(
                        code="spec_drift",
                        severity=severity,
                        spec_id=spec.id,
                        path=staged_file,
                        message=(
                            f"Staged file '{staged_file}' is owned by completed spec '{spec.id}' "
                            "but no spec revision or new spec is staged. Run 'spechatch revise' "
                            "or stage the spec update first."
                        ),
                    )
                )

    if live_enabled and complete_scoped_specs:
        for staged_file in non_spec_staged:
            # Multi-commit branch safety: suppress living_spec_drift if an active spec covers this file
            if any(_path_covered_by_spec(active, staged_file) for active in active_impl_specs):
                continue
            for spec in complete_scoped_specs:
                if (spec.id, staged_file) in flagged_pairs:
                    continue
                if scope_matches_path(spec.scope, staged_file, match_empty=False):
                    flagged_pairs.add((spec.id, staged_file))
                    findings.append(
                        VerifyFinding(
                            code="living_spec_drift",
                            severity=severity,
                            spec_id=spec.id,
                            path=staged_file,
                            message=(
                                f"Changed file '{staged_file}' matches completed spec '{spec.id}' "
                                "scope but no spec revision or new spec is in the diff. "
                                "Run 'spechatch revise' or include a linked spec/bugfix/hotfix."
                            ),
                        )
                    )
    return findings


def _is_housekeeping_path(rel_path: str, specs_prefix: str) -> bool:
    if rel_path.startswith(specs_prefix):
        return True
    return scope_matches_path(list(_SCOPE_CREEP_EXCLUDED_PATTERNS), rel_path, match_empty=False)


def _spec_touched_in_diff(spec: SpecRecord, cwd: Path, changed_files: list[str]) -> bool:
    try:
        spec_rel = _normalize_rel(spec.path.resolve().relative_to(cwd.resolve()).as_posix())
    except ValueError:
        spec_rel = _normalize_rel(spec.path.as_posix())
    spec_dir_prefix = spec_rel.rstrip("/") + "/"
    return any(f == spec_rel or f.startswith(spec_dir_prefix) for f in changed_files)


def detect_spec_scope_creep(
    config: ProjectConfig,
    specs: list[SpecRecord],
    changed_files: list[str],
    *,
    cwd: Path,
    spec_id: str | None = None,
    strict_scope: bool = False,
    enable_live_spec_drift: bool | None = None,
) -> list[VerifyFinding]:
    """Flag production file edits outside active specs' declared `scope:` globs."""
    if not changed_files:
        return []

    live_enabled = (
        config.verify.live_spec_drift if enable_live_spec_drift is None else enable_live_spec_drift
    )
    effective_strict = strict_scope or config.verify.strict_scope
    if not live_enabled and spec_id is None and not strict_scope:
        return []

    target_specs: list[SpecRecord]
    if spec_id is not None:
        matched = [s for s in specs if s.id == spec_id]
        if not matched:
            raise VerifyError(f"Spec '{spec_id}' not found for --spec scope check.")
        if not matched[0].scope:
            return []
        target_specs = matched
    else:
        active_impl = [
            s
            for s in specs
            if s.kind in IMPLEMENTATION_KINDS
            and (sd := config.statuses.definitions.get(s.status)) is not None
            and sd.category == "active"
        ]
        if not active_impl:
            return []
        touched_active = [s for s in active_impl if _spec_touched_in_diff(s, cwd, changed_files)]
        if touched_active:
            if any(not s.scope for s in touched_active):
                return []
            target_specs = touched_active
        else:
            # Team-safety: skip automatic scope-creep check if any active spec on disk is unscoped
            if any(not s.scope for s in active_impl):
                return []
            target_specs = active_impl

    specs_prefix = _normalize_rel(config.paths.specs_dir).rstrip("/") + "/"
    production_files = [f for f in changed_files if not _is_housekeeping_path(f, specs_prefix)]
    if not production_files:
        return []

    union_scopes = [pat for s in target_specs for pat in s.scope]
    target_ids = ", ".join(s.id for s in target_specs)
    owner_spec_id = target_specs[0].id if len(target_specs) == 1 else None
    severity: Literal["error", "warning"] = "error" if effective_strict else "warning"

    findings: list[VerifyFinding] = []
    for rel_path in production_files:
        if not scope_matches_path(union_scopes, rel_path, match_empty=False):
            findings.append(
                VerifyFinding(
                    code="spec_scope_creep",
                    severity=severity,
                    spec_id=owner_spec_id,
                    path=rel_path,
                    message=(
                        f"Changed file '{rel_path}' is outside declared scope of active spec(s) "
                        f"[{target_ids}]. Update spec 'scope:' or move unrelated edits to their own spec."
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
    diff_base: str | None = None,
    spec_id: str | None = None,
    strict_scope: bool = False,
    lint_tests: bool | None = None,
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
        if config.changelog.auto_sync:
            cl_res = sync_changelog(config, cwd, dry_run=True)
            if cl_res.changed:
                findings.append(
                    VerifyFinding(
                        code="changelog_drift",
                        message=(
                            f"{config.paths.changelog_file} is out of date. "
                            f"Run 'spechatch changelog -o {config.paths.changelog_file}' to update it."
                        ),
                        severity=default_severity,
                        path=config.paths.changelog_file,
                    )
                )

    specs, _ = discover_specs(config, cwd)
    for spec in specs:
        for lnk in spec.links:
            for issue_msg in find_unsafe_link_issues(lnk.url):
                findings.append(
                    VerifyFinding(
                        code="unsafe_external_link",
                        message=issue_msg,
                        severity=default_severity,
                        spec_id=spec.id,
                        path=str(spec.primary_file),
                    )
                )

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

    active_lessons, _lesson_errors = collect_lessons(config, cwd, status="active")
    for lesson, dead_pat in find_dead_lesson_scopes(active_lessons, cwd):
        findings.append(
            VerifyFinding(
                code="dead_lesson_scope",
                message=(
                    f"Active lesson {lesson.id} ('{lesson.title}') has scope glob '{dead_pat}' "
                    "matching 0 repository files. Update its scope or run "
                    f"'spechatch lessons retire {lesson.id}'."
                ),
                severity="warning",
                spec_id=lesson.source_spec,
                path=lesson.file_path,
            )
        )

    stale_map = compute_upstream_invalidation(specs, depth=config.verify.invalidation_depth)
    specs_by_id = {s.id: s for s in specs}
    for stale_id, stale_upstreams in stale_map.items():
        if spec_id is not None and stale_id != spec_id:
            continue
        stale_spec = specs_by_id.get(stale_id)
        sev: Literal["error", "warning"] = (
            "error"
            if (
                config.verify.block_stale_done
                and stale_spec is not None
                and stale_spec.status == "done"
            )
            else "warning"
        )
        findings.append(
            VerifyFinding(
                code="upstream_needs_revalidation",
                message=(
                    f"Spec {stale_id} needs revalidation: upstream dependency hash(es) changed "
                    f"({', '.join(stale_upstreams)}). Review upstream changes and run "
                    f"'spechatch revalidate {stale_id}'."
                ),
                severity=sev,
                spec_id=stale_id,
                path=str(stale_spec.primary_file) if stale_spec is not None else None,
            )
        )

    staged_list: list[str] = []
    if changed_files is not None:
        staged_list = [_normalize_rel(f) for f in changed_files]
    else:
        seen_paths: set[str] = set()
        if staged:
            for item in get_staged_files(cwd):
                if item not in seen_paths:
                    seen_paths.add(item)
                    staged_list.append(item)
        if diff_base is not None:
            for item in get_diff_files(cwd, diff_base):
                if item not in seen_paths:
                    seen_paths.add(item)
                    staged_list.append(item)

    if staged_list:
        findings.extend(detect_spec_drift(config, specs, staged_list))
        findings.extend(
            detect_spec_scope_creep(
                config,
                specs,
                staged_list,
                cwd=cwd,
                spec_id=spec_id,
                strict_scope=strict_scope,
            )
        )
        findings.extend(detect_active_decision_scopes(specs, staged_list, config=config, cwd=cwd))
        matched_lessons = [
            item
            for item in match_lessons_for_files(active_lessons, staged_list, limit=10)
            if item.matches_touched_files
        ]
        for lesson in matched_lessons:
            findings.append(
                VerifyFinding(
                    code="active_lesson_scope",
                    message=(
                        f"Active lesson {lesson.id} [{lesson.severity}] applies to touched files: "
                        f"{lesson.title} (see {lesson.file_path})."
                    ),
                    severity="warning",
                    spec_id=lesson.source_spec,
                    path=lesson.file_path,
                )
            )

    effective_lint_tests = config.verify.lint_tests if lint_tests is None else lint_tests
    if effective_lint_tests:
        diff_scope = set(staged_list) if (staged_list and spec_id is None) else None
        for tl_finding in lint_linked_tests(
            config,
            specs,
            cwd,
            spec_id=spec_id,
            only_files=diff_scope,
        ):
            findings.append(
                VerifyFinding(
                    code=tl_finding.code,
                    message=tl_finding.message,
                    severity=default_severity,
                    spec_id=tl_finding.spec_id,
                    path=f"{tl_finding.path}:{tl_finding.line}",
                )
            )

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
