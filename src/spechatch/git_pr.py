"""Offline-first Git PR title & configurable template-driven description generator."""

from __future__ import annotations

import re
import subprocess
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, Field

from spechatch.config import ProjectConfig
from spechatch.decisions import collect_decisions, scope_matches_path
from spechatch.i18n import DEFAULT_LOCALE, normalize_locale, t
from spechatch.specs import SpecRecord, discover_specs

_CONVENTIONAL_RE = re.compile(
    r"^(?P<type>feat|fix|docs|style|refactor|perf|test|build|ci|chore|revert)"
    r"(?:\((?P<scope>[^)]+)\))?!?\s*:\s*(?P<desc>.+)$",
    re.IGNORECASE,
)
_SPEC_ID_RE = re.compile(
    r"\b(?:spec\s+)?(?P<id>(?:E|BUG|HF|BS|NTH|CR)-\d{4}|\d{6})\b",
    re.IGNORECASE,
)
_SEMVER_RE = re.compile(r"\bv(?P<ver>\d+\.\d+\.\d+(?:[-+][0-9A-Za-z.-]+)?)\b")
_AC_CHECKBOX_RE = re.compile(r"^\s*-\s*\[([ xX])\]\s+\*\*AC-\d+:", re.MULTILINE)
_PLACEHOLDER_RE = re.compile(r"\{\{([a-z0-9_]+)\}\}")
_UNCHECKED_BOX_RE = re.compile(r"^(\s*-\s*)\[ \]", re.MULTILINE)
_SHORTSTAT_FILES_RE = re.compile(r"(\d+)\s+files?\s+changed")
_SHORTSTAT_INS_RE = re.compile(r"(\d+)\s+insertions?\(\+\)")
_SHORTSTAT_DEL_RE = re.compile(r"(\d+)\s+deletions?\(-\)")
_RELATED_SPEC_LINE_RE = re.compile(
    r"^(\s*-\s*\*\*Related\s+Spec[^*]*:\*\*).*$",
    re.IGNORECASE,
)
_PLACEHOLDER_BULLET_RE = re.compile(r"^\s*-\s*\.\.\.\s*$")


class GitPrError(Exception):
    """Raised when Git PR generation fails due to invalid repo, ref, or template."""


class GitCommitInfo(BaseModel):
    """Parsed metadata for a single Git commit in the PR range."""

    sha: str
    subject: str
    commit_type: str = "other"
    scope: str | None = None
    description: str
    spec_ids: list[str] = Field(default_factory=list)
    versions: list[str] = Field(default_factory=list)


class PrSpecSummary(BaseModel):
    """Summary of a SpecHatch spec/bugfix/hotfix/epic included in the PR range."""

    id: str
    kind: str
    title: str
    status: str
    version: str | None = None
    path: str
    ac_done: int = 0
    ac_total: int = 0


class DiffStatSummary(BaseModel):
    """Structured Git diffstat summary for the PR range."""

    files_changed: int = 0
    insertions: int = 0
    deletions: int = 0
    summary: str = ""
    files: list[str] = Field(default_factory=list)


class PrGenerationResult(BaseModel):
    """Structured output returned by `generate_pr_content`."""

    from_branch: str
    to_branch: str
    template_source: str
    render_mode: Literal["placeholder", "markdown", "builtin"]
    title: str
    description: str
    version_range: str | None = None
    specs: list[PrSpecSummary] = Field(default_factory=list)
    decisions: list[str] = Field(default_factory=list)
    commits: list[GitCommitInfo] = Field(default_factory=list)
    diff_stat: DiffStatSummary = Field(default_factory=DiffStatSummary)


def _run_git(repo_root: Path, args: list[str]) -> subprocess.CompletedProcess[str]:
    try:
        return subprocess.run(
            ["git", *args],
            cwd=str(repo_root),
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            check=False,
        )
    except FileNotFoundError as exc:
        raise GitPrError("Git executable not found on PATH.") from exc
    except OSError as exc:
        raise GitPrError(f"Failed to execute git: {exc}") from exc


def _ensure_git_repo(repo_root: Path) -> None:
    proc = _run_git(repo_root, ["rev-parse", "--is-inside-work-tree"])
    if proc.returncode != 0 or proc.stdout.strip().lower() != "true":
        raise GitPrError(f"Not a Git repository: {repo_root}")


def _ref_exists(repo_root: Path, ref: str) -> bool:
    proc = _run_git(repo_root, ["rev-parse", "--verify", f"{ref}^{{commit}}"])
    return proc.returncode == 0


def resolve_from_branch(
    repo_root: Path,
    explicit: str | None,
    config: ProjectConfig | None,
) -> str:
    """Resolve source branch via CLI flag -> config.git.default_from_branch -> current HEAD."""
    if explicit and explicit.strip():
        return explicit.strip()
    if config is not None and config.git.default_from_branch:
        return config.git.default_from_branch
    proc = _run_git(repo_root, ["rev-parse", "--abbrev-ref", "HEAD"])
    if proc.returncode != 0:
        raise GitPrError("Unable to determine current Git branch (HEAD is unborn or invalid).")
    branch = proc.stdout.strip()
    if branch == "HEAD":
        sha_proc = _run_git(repo_root, ["rev-parse", "--short", "HEAD"])
        if sha_proc.returncode != 0 or not sha_proc.stdout.strip():
            raise GitPrError("Unable to resolve detached HEAD commit.")
        return sha_proc.stdout.strip()
    return branch


def resolve_to_branch(
    repo_root: Path,
    explicit: str | None,
    config: ProjectConfig | None,
    *,
    from_branch: str | None = None,
) -> str:
    """Resolve target base branch via CLI flag -> Gitflow merge/base defaults -> auto-detect.

    When `git.default_merge_branch` is configured (e.g. `develop`) alongside
    `git.default_base_branch` (e.g. `main`):
    - Branches other than `default_merge_branch` target `default_merge_branch`.
    - `from_branch == default_merge_branch` targets `default_base_branch` (release PR).
    """
    if explicit and explicit.strip():
        return explicit.strip()

    if config is not None:
        merge_branch = config.git.default_merge_branch
        base_branch = config.git.default_base_branch
        if merge_branch:
            if from_branch == merge_branch:
                if base_branch:
                    return base_branch
            else:
                return merge_branch
        elif base_branch:
            return base_branch

    origin_head = _run_git(repo_root, ["symbolic-ref", "--short", "refs/remotes/origin/HEAD"])
    if origin_head.returncode == 0:
        candidate = origin_head.stdout.strip()
        if candidate.startswith("origin/"):
            candidate = candidate.removeprefix("origin/")
        if candidate and candidate != from_branch and _ref_exists(repo_root, candidate):
            return candidate

    for candidate in ("develop", "main", "master"):
        if candidate != from_branch and _ref_exists(repo_root, candidate):
            return candidate

    for candidate in ("develop", "main", "master"):
        if _ref_exists(repo_root, candidate):
            return candidate

    raise GitPrError(
        "Unable to auto-detect target base branch. Pass --to-branch <branch> or set "
        "git.default_base_branch in spechatch.project.yml."
    )


def _semver_sort_key(version: str) -> tuple[int, int, int, str]:
    cleaned = version.lstrip("v")
    parts = cleaned.split("-", 1)
    core = parts[0].split(".")
    nums = [int(p) if p.isdigit() else 0 for p in core[:3]]
    while len(nums) < 3:
        nums.append(0)
    suffix = parts[1] if len(parts) > 1 else ""
    return (nums[0], nums[1], nums[2], suffix)


def _parse_commits(repo_root: Path, to_branch: str, from_branch: str) -> list[GitCommitInfo]:
    rev_range = f"{to_branch}..{from_branch}"
    proc = _run_git(repo_root, ["log", "--no-merges", "--format=%h%x1f%s", rev_range])
    if proc.returncode != 0:
        err = proc.stderr.strip() or f"Failed to read git log for range {rev_range}."
        raise GitPrError(err)

    lines = [line for line in proc.stdout.splitlines() if line.strip()]
    if not lines:
        fallback = _run_git(repo_root, ["log", "--format=%h%x1f%s", rev_range])
        if fallback.returncode == 0:
            lines = [line for line in fallback.stdout.splitlines() if line.strip()]

    commits: list[GitCommitInfo] = []
    for line in lines:
        if "\x1f" not in line:
            continue
        sha, subject = line.split("\x1f", 1)
        subject = subject.strip()
        conv = _CONVENTIONAL_RE.match(subject)
        if conv:
            commit_type = conv.group("type").lower()
            scope = conv.group("scope").strip() if conv.group("scope") else None
            description = conv.group("desc").strip()
        else:
            commit_type = "other"
            scope = None
            description = subject

        spec_ids: list[str] = []
        for match in _SPEC_ID_RE.finditer(subject):
            sid = match.group("id").upper()
            if sid not in spec_ids:
                spec_ids.append(sid)

        versions: list[str] = []
        for match in _SEMVER_RE.finditer(subject):
            ver = match.group("ver")
            if ver not in versions:
                versions.append(ver)

        commits.append(
            GitCommitInfo(
                sha=sha.strip(),
                subject=subject,
                commit_type=commit_type,
                scope=scope,
                description=description,
                spec_ids=spec_ids,
                versions=versions,
            )
        )
    return commits


def _collect_diff_stat(repo_root: Path, to_branch: str, from_branch: str) -> DiffStatSummary:
    triple_dot = f"{to_branch}...{from_branch}"
    double_dot = f"{to_branch}..{from_branch}"

    names_proc = _run_git(repo_root, ["diff", "--name-only", triple_dot])
    diff_range = triple_dot
    if names_proc.returncode != 0:
        names_proc = _run_git(repo_root, ["diff", "--name-only", double_dot])
        diff_range = double_dot

    files = (
        [line.strip().replace("\\", "/") for line in names_proc.stdout.splitlines() if line.strip()]
        if names_proc.returncode == 0
        else []
    )

    stat_proc = _run_git(repo_root, ["diff", "--shortstat", diff_range])
    stat_text = stat_proc.stdout.strip() if stat_proc.returncode == 0 else ""

    files_changed = len(files)
    insertions = 0
    deletions = 0
    if stat_text:
        m_files = _SHORTSTAT_FILES_RE.search(stat_text)
        m_ins = _SHORTSTAT_INS_RE.search(stat_text)
        m_del = _SHORTSTAT_DEL_RE.search(stat_text)
        if m_files:
            files_changed = int(m_files.group(1))
        if m_ins:
            insertions = int(m_ins.group(1))
        if m_del:
            deletions = int(m_del.group(1))

    return DiffStatSummary(
        files_changed=files_changed,
        insertions=insertions,
        deletions=deletions,
        summary=stat_text,
        files=files,
    )


def _count_spec_acs(primary_file: Path) -> tuple[int, int]:
    try:
        text = primary_file.read_text(encoding="utf-8")
    except OSError:
        return (0, 0)
    matches = _AC_CHECKBOX_RE.findall(text)
    done = sum(1 for mark in matches if mark.lower() == "x")
    return (done, len(matches))


def _enrich_specs_and_decisions(
    repo_root: Path,
    config: ProjectConfig | None,
    commits: list[GitCommitInfo],
    changed_files: list[str],
) -> tuple[list[PrSpecSummary], list[str]]:
    if config is None:
        return ([], [])

    all_specs, _ = discover_specs(config, repo_root)
    specs_by_id: dict[str, SpecRecord] = {s.id.upper(): s for s in all_specs}

    matched_ids: list[str] = []
    for commit in commits:
        for sid in commit.spec_ids:
            if sid in specs_by_id and sid not in matched_ids:
                matched_ids.append(sid)

    normalized_changed = [f.replace("\\", "/").lstrip("./") for f in changed_files]
    for spec in all_specs:
        try:
            spec_rel = spec.path.resolve().relative_to(repo_root.resolve()).as_posix()
        except ValueError:
            spec_rel = spec.path.as_posix()
        prefix = f"{spec_rel}/" if spec.path.is_dir() else spec_rel
        for changed in normalized_changed:
            if changed == spec_rel or (spec.path.is_dir() and changed.startswith(prefix)):
                sid = spec.id.upper()
                if sid not in matched_ids:
                    matched_ids.append(sid)
                break

    pr_specs: list[PrSpecSummary] = []
    for sid in matched_ids:
        rec = specs_by_id[sid]
        ac_done, ac_total = _count_spec_acs(rec.primary_file)
        try:
            rel_path = rec.primary_file.resolve().relative_to(repo_root.resolve()).as_posix()
        except ValueError:
            rel_path = rec.primary_file.as_posix()
        pr_specs.append(
            PrSpecSummary(
                id=rec.id,
                kind=rec.kind,
                title=rec.title,
                status=rec.status,
                version=rec.version,
                path=rel_path,
                ac_done=ac_done,
                ac_total=ac_total,
            )
        )

    matched_decisions: list[str] = []
    if normalized_changed:
        decisions = collect_decisions(all_specs, status="active", config=config, cwd=repo_root)
        for dec in decisions:
            if not dec.scope:
                continue
            if any(
                scope_matches_path(dec.scope, changed, match_empty=False)
                for changed in normalized_changed
            ):
                label = f"`{dec.id}` — {dec.choice}"
                if label not in matched_decisions:
                    matched_decisions.append(label)

    return (pr_specs, matched_decisions)


def _compute_version_range(
    commits: list[GitCommitInfo],
    specs: list[PrSpecSummary],
) -> str | None:
    versions: set[str] = set()
    for commit in commits:
        versions.update(commit.versions)
    for spec in specs:
        if spec.version:
            versions.add(spec.version.lstrip("v"))
    if not versions:
        return None
    ordered = sorted(versions, key=_semver_sort_key)
    if len(ordered) == 1:
        return f"v{ordered[0]}"
    return f"v{ordered[0]} -> v{ordered[-1]}"


def _synthesize_title(
    from_branch: str,
    to_branch: str,
    commits: list[GitCommitInfo],
    specs: list[PrSpecSummary],
    version_range: str | None,
) -> str:
    if not commits:
        return f"chore: merge {from_branch} into {to_branch}"

    is_release = (from_branch == "develop" and to_branch in ("main", "master")) or (
        len(specs) > 1 and version_range is not None
    )
    if is_release:
        suffix = f" ({version_range})" if version_range else ""
        return f"chore(release): merge {from_branch} into {to_branch}{suffix}"

    if len(specs) == 1:
        spec = specs[0]
        primary = commits[0]
        if spec.kind in ("bugfix", "hotfix"):
            ctype = "fix"
        elif spec.kind == "brainstorm":
            ctype = "docs"
        else:
            ctype = primary.commit_type if primary.commit_type != "other" else "feat"
        scope_part = f"({primary.scope})" if primary.scope else ""
        meta = f"{spec.id}, v{spec.version.lstrip('v')}" if spec.version else spec.id
        return f"{ctype}{scope_part}: {spec.title} ({meta})"

    return commits[0].subject


def _resolve_template(
    repo_root: Path,
    explicit_template: str | None,
    config: ProjectConfig | None,
) -> tuple[str | None, str]:
    """Return `(template_text_or_none, template_source_label)`."""
    if explicit_template is not None:
        candidate = Path(explicit_template)
        resolved = candidate if candidate.is_absolute() else repo_root / candidate
        if not resolved.is_file():
            raise GitPrError(f"PR template file not found: {explicit_template}")
        try:
            rel = resolved.resolve().relative_to(repo_root.resolve()).as_posix()
        except ValueError:
            rel = resolved.as_posix()
        return (resolved.read_text(encoding="utf-8"), rel)

    if config is not None and config.git.pr_template:
        candidate = Path(config.git.pr_template)
        resolved = candidate if candidate.is_absolute() else repo_root / candidate
        if not resolved.is_file():
            raise GitPrError(f"Configured git.pr_template file not found: {config.git.pr_template}")
        try:
            rel = resolved.resolve().relative_to(repo_root.resolve()).as_posix()
        except ValueError:
            rel = resolved.as_posix()
        return (resolved.read_text(encoding="utf-8"), rel)

    templates_dir = config.paths.templates_dir if config is not None else ".spechatch/templates"
    auto_candidates = [
        repo_root / templates_dir / "pr-description.md",
        repo_root / ".github" / "PULL_REQUEST_TEMPLATE.md",
        repo_root / ".github" / "pull_request_template.md",
    ]
    for candidate in auto_candidates:
        if candidate.is_file():
            try:
                rel = candidate.resolve().relative_to(repo_root.resolve()).as_posix()
            except ValueError:
                rel = candidate.as_posix()
            return (candidate.read_text(encoding="utf-8"), rel)

    return (None, "built-in")


def _build_summary_text(
    from_branch: str,
    to_branch: str,
    commits: list[GitCommitInfo],
    specs: list[PrSpecSummary],
    version_range: str | None,
    locale: str,
) -> str:
    if not commits:
        return t("git_pr.no_commits", locale=locale, from_branch=from_branch, to_branch=to_branch)

    if specs:
        spec_list = ", ".join(f"`{s.id}` ({s.title})" for s in specs[:5])
        if len(specs) > 5:
            spec_list += f", +{len(specs) - 5} more"
        ver_part = f" ({version_range})" if version_range else ""
        return (
            f"Merges `{from_branch}` into `{to_branch}`{ver_part} "
            f"with {len(commits)} commit(s) covering {spec_list}."
        )

    ver_part = f" ({version_range})" if version_range else ""
    return (
        f"Merges `{from_branch}` into `{to_branch}`{ver_part} "
        f"with {len(commits)} commit(s): {commits[0].subject}."
    )


def _build_changes_bullets(
    commits: list[GitCommitInfo],
    specs: list[PrSpecSummary],
    diff_stat: DiffStatSummary,
    *,
    include_spec_ac: bool,
    include_diff_stat: bool,
    locale: str,
) -> str:
    if not commits:
        return f"- {t('git_pr.no_changes_bullet', locale=locale)}"

    lines: list[str] = []
    if specs:
        for spec in specs:
            ver_part = f" (`v{spec.version.lstrip('v')}`)" if spec.version else ""
            ac_part = (
                f" — AC: {spec.ac_done}/{spec.ac_total}"
                if include_spec_ac and spec.ac_total > 0
                else ""
            )
            lines.append(f"- **{spec.id}** ({spec.kind}){ver_part}: {spec.title}{ac_part}")

    grouped: dict[str, list[GitCommitInfo]] = {}
    for commit in commits:
        grouped.setdefault(commit.commit_type, []).append(commit)

    group_order = [
        ("feat", t("git_pr.group_feat", locale=locale)),
        ("fix", t("git_pr.group_fix", locale=locale)),
        ("docs", t("git_pr.group_docs", locale=locale)),
        ("refactor", t("git_pr.group_refactor", locale=locale)),
        ("test", t("git_pr.group_test", locale=locale)),
        ("chore", t("git_pr.group_chore", locale=locale)),
    ]
    seen_types: set[str] = set()
    for ctype, label in group_order:
        items = grouped.get(ctype)
        if not items:
            continue
        seen_types.add(ctype)
        for item in items:
            lines.append(f"- **{label}:** {item.subject} (`{item.sha}`)")

    for ctype, items in grouped.items():
        if ctype in seen_types:
            continue
        other_label = t("git_pr.group_other", locale=locale)
        for item in items:
            lines.append(f"- **{other_label}:** {item.subject} (`{item.sha}`)")

    if include_diff_stat and diff_stat.summary:
        lines.append(f"- **{t('git_pr.diff_stat_label', locale=locale)}:** {diff_stat.summary}")

    return "\n".join(lines)


def _build_specs_table(specs: list[PrSpecSummary], *, include_spec_ac: bool) -> str:
    if not specs:
        return "_None_"
    header = "| ID | Kind | Title | Status | Version | AC |"
    sep = "| :--- | :--- | :--- | :--- | :--- | :--- |"
    rows = [header, sep]
    for s in specs:
        ac_col = f"{s.ac_done}/{s.ac_total}" if include_spec_ac and s.ac_total > 0 else "—"
        ver_col = f"v{s.version.lstrip('v')}" if s.version else "—"
        rows.append(f"| `{s.id}` | {s.kind} | {s.title} | `{s.status}` | {ver_col} | {ac_col} |")
    return "\n".join(rows)


def _build_ac_summary(specs: list[PrSpecSummary]) -> str:
    lines = [
        f"- `{s.id}`: {s.ac_done}/{s.ac_total} Acceptance Criteria checked"
        for s in specs
        if s.ac_total > 0
    ]
    return "\n".join(lines) if lines else "_None_"


def _apply_auto_check(markdown: str, *, auto_check: bool) -> str:
    if not auto_check:
        return markdown
    return _UNCHECKED_BOX_RE.sub(r"\1[x]", markdown)


def _is_html_comment_line(line: str) -> bool:
    """Return True if `line` is a standalone HTML comment placeholder (no regex)."""
    stripped = line.strip()
    return stripped.startswith("<!--") and stripped.endswith("-->") and len(stripped) >= 7


def _render_smart_markdown_template(
    template_text: str,
    *,
    summary_text: str,
    spec_ids_str: str,
    changes_md: str,
    auto_check: bool,
) -> str:
    lines = template_text.splitlines()
    out: list[str] = []
    current_section: str | None = None
    summary_inserted = False
    changes_inserted = False

    for line in lines:
        stripped = line.strip()
        if stripped.startswith("## "):
            heading = stripped[3:].strip().lower()
            if "summary" in heading:
                current_section = "summary"
            elif "change" in heading:
                current_section = "changes"
            else:
                current_section = "other"
            out.append(line)
            continue

        if current_section == "summary":
            if _is_html_comment_line(line) and not summary_inserted:
                out.append(summary_text)
                summary_inserted = True
                continue
            spec_line_match = _RELATED_SPEC_LINE_RE.match(line)
            if spec_line_match:
                if not summary_inserted:
                    out.append(summary_text)
                    out.append("")
                    summary_inserted = True
                out.append(f"{spec_line_match.group(1)} {spec_ids_str}")
                continue

        if (
            current_section == "changes"
            and _PLACEHOLDER_BULLET_RE.match(line)
            and not changes_inserted
        ):
            out.extend(changes_md.splitlines())
            changes_inserted = True
            continue

        out.append(line)

    rendered = "\n".join(out).rstrip() + "\n"
    return _apply_auto_check(rendered, auto_check=auto_check)


def _render_builtin_template(
    *,
    locale: str,
    summary_text: str,
    spec_ids_str: str,
    changes_md: str,
    decisions: list[str],
    auto_check: bool,
) -> str:
    box = "x" if auto_check else " "
    parts: list[str] = [
        f"## {t('git_pr.summary_heading', locale=locale)}",
        "",
        summary_text,
        "",
        f"- **{t('git_pr.related_specs_label', locale=locale)}:** {spec_ids_str}",
        "",
        f"## {t('git_pr.changes_heading', locale=locale)}",
        "",
        changes_md,
    ]
    if decisions:
        parts.extend(
            [
                "",
                f"## {t('git_pr.decisions_heading', locale=locale)}",
                "",
                *[f"- {d}" for d in decisions],
            ]
        )
    parts.extend(
        [
            "",
            f"## {t('git_pr.verification_heading', locale=locale)}",
            "",
            f"- [{box}] {t('git_pr.check_ac', locale=locale)}",
            f"- [{box}] {t('git_pr.check_verify', locale=locale)}",
            f"- [{box}] {t('git_pr.check_tests', locale=locale)}",
            "",
        ]
    )
    return "\n".join(parts)


def generate_pr_content(
    repo_root: Path,
    *,
    config: ProjectConfig | None = None,
    from_branch: str | None = None,
    to_branch: str | None = None,
    template_path: str | None = None,
    auto_check_override: bool | None = None,
    locale: str | None = None,
) -> PrGenerationResult:
    """Generate a deterministic PR title and template-rendered Markdown description."""
    _ensure_git_repo(repo_root)

    resolved_locale = normalize_locale(
        locale or (config.locale if config is not None else DEFAULT_LOCALE)
    )
    resolved_from = resolve_from_branch(repo_root, from_branch, config)
    resolved_to = resolve_to_branch(repo_root, to_branch, config, from_branch=resolved_from)

    if not _ref_exists(repo_root, resolved_from):
        raise GitPrError(f"Source branch or ref does not exist: '{resolved_from}'.")
    if not _ref_exists(repo_root, resolved_to):
        raise GitPrError(f"Target base branch or ref does not exist: '{resolved_to}'.")

    template_text, template_source = _resolve_template(repo_root, template_path, config)

    commits = _parse_commits(repo_root, resolved_to, resolved_from)
    diff_stat = _collect_diff_stat(repo_root, resolved_to, resolved_from)
    specs, decisions = _enrich_specs_and_decisions(repo_root, config, commits, diff_stat.files)
    version_range = _compute_version_range(commits, specs)

    include_diff_stat = config.git.include_diff_stat if config is not None else True
    include_spec_ac = config.git.include_spec_ac if config is not None else True
    auto_check = (
        auto_check_override
        if auto_check_override is not None
        else (config.git.auto_check_checklist if config is not None else True)
    )

    title = _synthesize_title(resolved_from, resolved_to, commits, specs, version_range)
    summary_text = _build_summary_text(
        resolved_from, resolved_to, commits, specs, version_range, resolved_locale
    )
    spec_ids_str = ", ".join(f"`{s.id}`" for s in specs) if specs else "`N/A`"
    changes_md = _build_changes_bullets(
        commits,
        specs,
        diff_stat,
        include_spec_ac=include_spec_ac,
        include_diff_stat=include_diff_stat,
        locale=resolved_locale,
    )

    if template_text is None:
        render_mode: Literal["placeholder", "markdown", "builtin"] = "builtin"
        description = _render_builtin_template(
            locale=resolved_locale,
            summary_text=summary_text,
            spec_ids_str=spec_ids_str,
            changes_md=changes_md,
            decisions=decisions,
            auto_check=auto_check,
        )
    elif _PLACEHOLDER_RE.search(template_text):
        render_mode = "placeholder"
        tokens: dict[str, str] = {
            "from_branch": resolved_from,
            "to_branch": resolved_to,
            "title": title,
            "summary": summary_text,
            "spec_ids": spec_ids_str,
            "specs_table": _build_specs_table(specs, include_spec_ac=include_spec_ac),
            "changes": changes_md,
            "changes_by_type": changes_md,
            "acceptance_criteria": _build_ac_summary(specs),
            "decisions": "\n".join(f"- {d}" for d in decisions) if decisions else "_None_",
            "diff_stat": diff_stat.summary or "0 files changed",
            "version_range": version_range or "N/A",
        }
        replaced = _PLACEHOLDER_RE.sub(
            lambda m: tokens.get(m.group(1), m.group(0)),
            template_text,
        )
        description = _apply_auto_check(replaced.rstrip() + "\n", auto_check=auto_check)
    else:
        render_mode = "markdown"
        description = _render_smart_markdown_template(
            template_text,
            summary_text=summary_text,
            spec_ids_str=spec_ids_str,
            changes_md=changes_md,
            auto_check=auto_check,
        )

    return PrGenerationResult(
        from_branch=resolved_from,
        to_branch=resolved_to,
        template_source=template_source,
        render_mode=render_mode,
        title=title,
        description=description,
        version_range=version_range,
        specs=specs,
        decisions=decisions,
        commits=commits,
        diff_stat=diff_stat,
    )
