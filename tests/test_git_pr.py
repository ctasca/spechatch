"""Tests for offline-first `spechatch git pr` and bundled `spechatch-pull-request` skill (spec 000144)."""

from __future__ import annotations

import json
import re
import subprocess
from pathlib import Path

import pytest

from spechatch.agents import SKILL_CATALOG, render_skill
from spechatch.cli import run_cli
from spechatch.config import default_project_config, load_project_config, render_project_config_yaml
from spechatch.git_pr import GitPrError, generate_pr_content
from spechatch.i18n import SUPPORTED_LOCALES

_ANSI_ESCAPE_RE = re.compile(r"\x1b\[[0-9;]*m")


def _git(cwd: Path, *args: str) -> str:
    proc = subprocess.run(
        ["git", *args],
        cwd=str(cwd),
        capture_output=True,
        text=True,
        encoding="utf-8",
        check=True,
    )
    return proc.stdout.strip()


def _init_git_repo(tmp_path: Path, *, base_branch: str = "develop") -> Path:
    tmp_path.mkdir(parents=True, exist_ok=True)
    _git(tmp_path, "init", "-b", base_branch)
    _git(tmp_path, "config", "user.name", "Test User")
    _git(tmp_path, "config", "user.email", "test@example.com")
    _git(tmp_path, "config", "commit.gpgsign", "false")

    cfg = default_project_config("demo")
    cfg.git.default_base_branch = base_branch
    (tmp_path / "spechatch.project.yml").write_text(
        render_project_config_yaml(cfg),
        encoding="utf-8",
    )
    (tmp_path / "README.md").write_text("# Demo\n", encoding="utf-8")
    _git(tmp_path, "add", ".")
    _git(tmp_path, "commit", "-m", "chore: initial commit")
    return tmp_path


def _write_spec(
    repo: Path,
    spec_id: str,
    title: str,
    *,
    version: str = "0.2.0",
    ac_checked: bool = True,
) -> Path:
    spec_dir = repo / "specs" / f"{spec_id}-sample"
    spec_dir.mkdir(parents=True, exist_ok=True)
    mark = "x" if ac_checked else " "
    spec_file = spec_dir / "specification.md"
    spec_file.write_text(
        f"""---
id: '{spec_id}'
kind: spec
title: {title}
status: in_progress
version: {version}
---
# {spec_id} — {title}

## 3. Acceptance Criteria

- [{mark}] **AC-1:** **GIVEN** a repo, **WHEN** git pr runs, **THEN** output is generated.
- [ ] **AC-2:** **GIVEN** a flag, **WHEN** passed, **THEN** output filters cleanly.
""",
        encoding="utf-8",
    )
    return spec_file


def test_default_outputs_both_title_and_description_no_ansi(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """AC-1: Default `spechatch git pr` outputs both title & description with zero ANSI codes."""
    repo = _init_git_repo(tmp_path)
    _git(repo, "checkout", "-b", "feat/add-git-pr")
    _write_spec(repo, "000001", "Add Git PR Helper", version="0.2.0")
    (repo / "app.py").write_text("print('hello')\n", encoding="utf-8")
    _git(repo, "add", ".")
    _git(repo, "commit", "-m", "feat(git): add git pr command (spec 000001, v0.2.0)")

    rc = run_cli(["git", "pr"], cwd=repo)
    assert rc == 0
    captured = capsys.readouterr()
    assert captured.err == ""
    assert not _ANSI_ESCAPE_RE.search(captured.out)
    assert captured.out.startswith("# feat(git): Add Git PR Helper (000001, v0.2.0)\n\n")
    assert "## Summary" in captured.out
    assert "## Changes" in captured.out
    assert "000001" in captured.out
    assert "AC: 1/2" in captured.out


def test_title_and_description_flags_filter_stdout_cleanly(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """AC-2: --title outputs single-line title; --description outputs only Markdown description."""
    repo = _init_git_repo(tmp_path)
    _git(repo, "checkout", "-b", "feat/filter-flags")
    (repo / "mod.py").write_text("x = 1\n", encoding="utf-8")
    _git(repo, "add", ".")
    _git(repo, "commit", "-m", "feat(cli): support filtered PR output")

    rc_title = run_cli(["git", "pr", "--title"], cwd=repo)
    assert rc_title == 0
    out_title = capsys.readouterr()
    assert out_title.err == ""
    assert out_title.out == "feat(cli): support filtered PR output\n"
    assert len(out_title.out.splitlines()) == 1

    rc_desc = run_cli(["git", "pr", "--description"], cwd=repo)
    assert rc_desc == 0
    out_desc = capsys.readouterr()
    assert out_desc.err == ""
    assert out_desc.out.startswith("## Summary\n")
    assert not out_desc.out.startswith("# feat(cli):")


def test_branch_resolution_and_detached_head(tmp_path: Path) -> None:
    """AC-3: Resolves --from-branch / --to-branch via CLI -> config -> auto-detect / detached HEAD."""
    repo = _init_git_repo(tmp_path, base_branch="develop")
    _git(repo, "checkout", "-b", "feat/branch-defaults")
    (repo / "file.txt").write_text("change\n", encoding="utf-8")
    _git(repo, "add", ".")
    _git(repo, "commit", "-m", "fix: resolve branch defaults")

    cfg = load_project_config(repo / "spechatch.project.yml")
    res = generate_pr_content(repo, config=cfg)
    assert res.from_branch == "feat/branch-defaults"
    assert res.to_branch == "develop"

    # Detached HEAD falls back to short SHA
    sha = _git(repo, "rev-parse", "--short", "HEAD")
    _git(repo, "checkout", "--detach", "HEAD")
    res_detached = generate_pr_content(repo, config=cfg)
    assert res_detached.from_branch == sha
    assert res_detached.to_branch == "develop"


def test_gitflow_default_merge_and_base_branch_routing(tmp_path: Path) -> None:
    """Gitflow config routes feature branches -> develop and develop -> main with zero flags."""
    repo = _init_git_repo(tmp_path, base_branch="main")
    cfg = load_project_config(repo / "spechatch.project.yml")
    cfg.git.default_base_branch = "main"
    cfg.git.default_merge_branch = "develop"
    (repo / "spechatch.project.yml").write_text(render_project_config_yaml(cfg), encoding="utf-8")
    _git(repo, "add", ".")
    _git(repo, "commit", "-m", "chore: configure gitflow base and merge branches")

    _git(repo, "checkout", "-b", "develop")
    _write_spec(repo, "000040", "Gitflow Routing", version="0.4.0")
    _git(repo, "add", ".")
    _git(repo, "commit", "-m", "feat(git): ship on develop (spec 000040, v0.4.0)")

    # On develop with zero flags -> automatically targets main (release PR)
    res_release = generate_pr_content(repo, config=cfg)
    assert res_release.from_branch == "develop"
    assert res_release.to_branch == "main"
    assert "000040" in res_release.description

    # On feat/* with zero flags -> automatically targets develop
    _git(repo, "checkout", "-b", "feat/next-item")
    (repo / "next.py").write_text("y = 2\n", encoding="utf-8")
    _git(repo, "add", ".")
    _git(repo, "commit", "-m", "feat(git): next feature on branch")

    res_feat = generate_pr_content(repo, config=cfg)
    assert res_feat.from_branch == "feat/next-item"
    assert res_feat.to_branch == "develop"
    assert "next feature on branch" in res_feat.description


def test_github_markdown_template_smart_fill_and_auto_check(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """AC-4: Plain Markdown GitHub template preserves layout, fills fields, and honors --no-auto-check."""
    repo = _init_git_repo(tmp_path)
    gh_dir = repo / ".github"
    gh_dir.mkdir(parents=True, exist_ok=True)
    template_file = gh_dir / "PULL_REQUEST_TEMPLATE.md"
    template_file.write_text(
        """## Summary

<!-- Briefly describe what this PR changes and why. -->

- **Related Spec / Bugfix / Hotfix ID:** <!-- e.g. `000086` -->
- **Related Issue:** <!-- e.g. Fixes #123 -->

## Changes

- ...

## Verification & Quality Gate

- [ ] Targets **`develop`** (not `main`)
- [ ] `make check` passes with 0 issues
""",
        encoding="utf-8",
    )
    cfg = load_project_config(repo / "spechatch.project.yml")
    cfg.git.pr_template = ".github/PULL_REQUEST_TEMPLATE.md"
    (repo / "spechatch.project.yml").write_text(render_project_config_yaml(cfg), encoding="utf-8")
    _git(repo, "add", ".")
    _git(repo, "commit", "-m", "chore: add PR template")

    _git(repo, "checkout", "-b", "feat/smart-md")
    _write_spec(repo, "000010", "Smart PR Template Fill", version="0.3.0")
    _git(repo, "add", ".")
    _git(repo, "commit", "-m", "feat(git): fill GitHub PR template (spec 000010, v0.3.0)")

    # Default auto_check_checklist=True
    rc = run_cli(["git", "pr", "--description"], cwd=repo)
    assert rc == 0
    out_checked = capsys.readouterr().out
    assert "- **Related Spec / Bugfix / Hotfix ID:** `000010`" in out_checked
    assert "- **Related Issue:**" in out_checked
    assert "- [x] Targets **`develop`** (not `main`)" in out_checked
    assert "- [x] `make check` passes with 0 issues" in out_checked
    assert "- ..." not in out_checked

    # Override with --no-auto-check
    rc_no_check = run_cli(["git", "pr", "--description", "--no-auto-check"], cwd=repo)
    assert rc_no_check == 0
    out_unchecked = capsys.readouterr().out
    assert "- [ ] Targets **`develop`** (not `main`)" in out_unchecked
    assert "- [ ] `make check` passes with 0 issues" in out_unchecked


def test_placeholder_template_rendering_and_unknown_token_safety(tmp_path: Path) -> None:
    """AC-5: Custom {{placeholder}} template substitutes tokens safely without failing on unknown keys."""
    repo = _init_git_repo(tmp_path)
    tpl_dir = repo / ".spechatch" / "templates"
    tpl_dir.mkdir(parents=True, exist_ok=True)
    custom_tpl = tpl_dir / "custom-pr.md"
    custom_tpl.write_text(
        """Branch: {{from_branch}} -> {{to_branch}}
Version: {{version_range}}
Specs: {{spec_ids}}
Unknown: {{leave_me_alone}}

{{changes}}

- [ ] Ready to merge
""",
        encoding="utf-8",
    )
    _git(repo, "checkout", "-b", "feat/placeholders")
    _write_spec(repo, "000020", "Placeholder Engine", version="1.1.0")
    _git(repo, "add", ".")
    _git(repo, "commit", "-m", "feat: add placeholder engine (spec 000020, v1.1.0)")

    cfg = load_project_config(repo / "spechatch.project.yml")
    res = generate_pr_content(repo, config=cfg, template_path=".spechatch/templates/custom-pr.md")
    assert res.render_mode == "placeholder"
    assert "Branch: feat/placeholders -> develop" in res.description
    assert "Version: v1.1.0" in res.description
    assert "Specs: `000020`" in res.description
    assert "Unknown: {{leave_me_alone}}" in res.description
    assert "- [x] Ready to merge" in res.description


def test_release_range_json_and_output_file(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """AC-6: Multi-spec release range emits valid --json and writes UTF-8 via -o."""
    repo = _init_git_repo(tmp_path, base_branch="main")
    _git(repo, "checkout", "-b", "develop")
    _write_spec(repo, "000030", "First Feature", version="0.10.0")
    _git(repo, "add", ".")
    _git(repo, "commit", "-m", "feat: first feature (spec 000030, v0.10.0)")

    _write_spec(repo, "000031", "Second Feature", version="0.11.0")
    _git(repo, "add", ".")
    _git(repo, "commit", "-m", "feat: second feature (spec 000031, v0.11.0)")

    rc_json = run_cli(
        ["git", "pr", "--from-branch", "develop", "--to-branch", "main", "--json"],
        cwd=repo,
    )
    assert rc_json == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["from_branch"] == "develop"
    assert payload["to_branch"] == "main"
    assert payload["version_range"] == "v0.10.0 -> v0.11.0"
    assert payload["title"] == "chore(release): merge develop into main (v0.10.0 -> v0.11.0)"
    assert {s["id"] for s in payload["specs"]} == {"000030", "000031"}
    assert payload["diff_stat"]["files_changed"] == 2

    out_file = repo / "out" / "pr.md"
    rc_out = run_cli(
        [
            "git",
            "pr",
            "--description",
            "--from-branch",
            "develop",
            "--to-branch",
            "main",
            "-o",
            str(out_file),
        ],
        cwd=repo,
    )
    assert rc_out == 0
    assert capsys.readouterr().out == ""
    written = out_file.read_text(encoding="utf-8")
    assert "000030" in written and "000031" in written


@pytest.mark.parametrize("locale", SUPPORTED_LOCALES)
def test_builtin_fallback_template_supports_all_5_locales(tmp_path: Path, locale: str) -> None:
    """AC-7: Built-in fallback template localizes headings across all 5 bundled locales."""
    repo = _init_git_repo(tmp_path)
    _git(repo, "checkout", "-b", "feat/i18n")
    (repo / "x.py").write_text("x = 1\n", encoding="utf-8")
    _git(repo, "add", ".")
    _git(repo, "commit", "-m", "feat: localized fallback")

    cfg = load_project_config(repo / "spechatch.project.yml")
    cfg.locale = locale
    res = generate_pr_content(repo, config=cfg)
    assert res.render_mode == "builtin"
    assert res.template_source == "built-in"
    assert "## " in res.description
    assert "- [x] " in res.description


def test_error_handling_and_empty_commit_range(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """AC-8: Invalid refs/templates/non-git error on stderr; empty commit range exits cleanly."""
    # Non-git directory
    non_git = tmp_path / "not_a_repo"
    non_git.mkdir()
    rc_nongit = run_cli(["git", "pr"], cwd=non_git)
    assert rc_nongit == 1
    captured = capsys.readouterr()
    assert captured.out == ""
    assert "Not a Git repository" in captured.err

    repo = _init_git_repo(tmp_path / "repo")
    # Invalid branch
    rc_bad_ref = run_cli(["git", "pr", "--to-branch", "does-not-exist"], cwd=repo)
    assert rc_bad_ref == 1
    captured = capsys.readouterr()
    assert captured.out == ""
    assert "does not exist" in captured.err

    # Missing explicit template
    with pytest.raises(GitPrError, match="not found"):
        generate_pr_content(repo, template_path="missing-template.md")

    # Empty commit range (develop..develop)
    rc_empty = run_cli(
        ["git", "pr", "--from-branch", "develop", "--to-branch", "develop"], cwd=repo
    )
    assert rc_empty == 0
    out_empty = capsys.readouterr().out
    assert "No commits between" in out_empty


def test_bundled_pull_request_skill_renders_in_all_locales() -> None:
    """AC-9: `spechatch-pull-request` is in SKILL_CATALOG and renders cleanly in all 5 locales."""
    names = {entry.name for entry in SKILL_CATALOG}
    assert "spechatch-pull-request" in names

    cfg = default_project_config("demo")
    for locale in SUPPORTED_LOCALES:
        rendered = render_skill("spechatch-pull-request", cfg, locale=locale)
        assert "name: spechatch-pull-request" in rendered
        assert "spechatch git pr" in rendered
        assert "<!-- managed-by: spechatch -->" in rendered


def test_html_comment_line_helper_avoids_regex() -> None:
    """HF-0030 (AC-1): Standalone HTML comment detection uses linear string checks with zero regex."""
    from spechatch.git_pr import _is_html_comment_line

    assert _is_html_comment_line("<!-- Briefly describe what this PR changes -->")
    assert _is_html_comment_line("   <!-- comment -->   ")
    assert not _is_html_comment_line("<!-->")
    assert not _is_html_comment_line("text <!-- inline -->")
    assert not _is_html_comment_line("## Summary")
