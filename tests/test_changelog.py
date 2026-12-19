from __future__ import annotations

import json
from pathlib import Path

import pytest

from spechatch.changelog import parse_semver_key
from spechatch.cli import run_cli


def _seed_project(tmp_path: Path) -> None:
    assert run_cli(["init", "--project", "demo"], cwd=tmp_path) == 0

    # v0.9.0 feature (tests proper SemVer sorting vs 0.10.0)
    s1 = tmp_path / "specs" / "000001-initial-auth"
    s1.mkdir(parents=True)
    (s1 / "specification.md").write_text(
        "---\n"
        "id: '000001'\n"
        "kind: spec\n"
        "title: Initial Auth\n"
        "status: done\n"
        "version: 0.9.0\n"
        "created: '2026-11-01 10:00'\n"
        "updated: '2026-11-02 12:00'\n"
        "---\n# 000001\n",
        encoding="utf-8",
    )

    # v0.10.0 feature + bugfix
    s2 = tmp_path / "specs" / "000002-webhooks"
    s2.mkdir(parents=True)
    (s2 / "specification.md").write_text(
        "---\n"
        "id: '000002'\n"
        "kind: spec\n"
        "title: Actionable Webhooks\n"
        "status: done\n"
        "version: 0.10.0\n"
        "created: '2026-11-10 09:00'\n"
        "updated: '2026-11-12 14:30'\n"
        "---\n# 000002\n",
        encoding="utf-8",
    )

    bug_dir = tmp_path / "specs" / "bugfixes"
    bug_dir.mkdir(parents=True)
    (bug_dir / "BUG-0001-fix-timeout.md").write_text(
        "---\n"
        "id: BUG-0001\n"
        "kind: bugfix\n"
        "title: Fix Webhook Timeout\n"
        "status: done\n"
        "version: 0.10.0\n"
        "created: '2026-11-11 08:00'\n"
        "updated: '2026-11-13 16:00'\n"
        "---\n# BUG-0001\n",
        encoding="utf-8",
    )

    # Unreleased in_progress spec
    s3 = tmp_path / "specs" / "000003-upcoming"
    s3.mkdir(parents=True)
    (s3 / "specification.md").write_text(
        "---\n"
        "id: '000003'\n"
        "kind: spec\n"
        "title: Upcoming Feature\n"
        "status: in_progress\n"
        "version: 0.11.0\n"
        "created: '2026-11-15 10:00'\n"
        "---\n# 000003\n",
        encoding="utf-8",
    )

    # Deferred / closed spec (must never appear)
    bs_dir = tmp_path / "specs" / "brainstorms"
    bs_dir.mkdir(parents=True)
    (bs_dir / "BS-0001-deferred-idea.md").write_text(
        "---\n"
        "id: BS-0001\n"
        "kind: brainstorm\n"
        "title: Deferred Idea\n"
        "status: deferred\n"
        "---\n# BS-0001\n",
        encoding="utf-8",
    )


def test_semver_sorting_handles_double_digits_and_prereleases() -> None:
    versions = ["0.9.0", "0.10.0", "0.10.0-rc.1", "1.0.0", "0.2.1"]
    ordered = sorted(versions, key=parse_semver_key, reverse=True)
    assert ordered == ["1.0.0", "0.10.0", "0.10.0-rc.1", "0.9.0", "0.2.1"]


def test_changelog_markdown_semver_order_and_sections(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    _seed_project(tmp_path)
    capsys.readouterr()

    assert run_cli(["changelog"], cwd=tmp_path) == 0
    out = capsys.readouterr().out

    assert "# Changelog" in out
    assert "## [0.10.0] - 2026-11-13" in out
    assert "## [0.9.0] - 2026-11-02" in out
    assert out.index("## [0.10.0]") < out.index("## [0.9.0]")
    assert "### Features" in out
    assert "### Bug Fixes" in out
    assert (
        "**000002**: Actionable Webhooks ([000002](specs/000002-webhooks/specification.md))" in out
    )
    assert (
        "**BUG-0001**: Fix Webhook Timeout ([BUG-0001](specs/bugfixes/BUG-0001-fix-timeout.md))"
        in out
    )
    assert "Unreleased" not in out
    assert "Upcoming Feature" not in out
    assert "Deferred Idea" not in out


def test_changelog_version_filter_and_missing_version(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    _seed_project(tmp_path)
    capsys.readouterr()

    assert run_cli(["changelog", "--version", "v0.10.0"], cwd=tmp_path) == 0
    out = capsys.readouterr().out
    assert "# Changelog" not in out
    assert "## [0.10.0] - 2026-11-13" in out
    assert "0.9.0" not in out

    assert run_cli(["changelog", "--version", "9.9.9"], cwd=tmp_path) == 1
    err = capsys.readouterr().err
    assert "9.9.9" in err


def test_changelog_include_unreleased_output_and_json(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    _seed_project(tmp_path)
    capsys.readouterr()

    out_file = tmp_path / "CHANGELOG.md"
    assert run_cli(["changelog", "--include-unreleased", "-o", str(out_file)], cwd=tmp_path) == 0
    msg = capsys.readouterr().out
    assert "Wrote CHANGELOG.md (2 release(s))." in msg
    raw_bytes = out_file.read_bytes()
    assert b"\r\n" not in raw_bytes
    text = raw_bytes.decode("utf-8")
    assert "## [Unreleased]" in text
    assert "Upcoming Feature" in text
    assert text.index("## [Unreleased]") < text.index("## [0.10.0]")

    assert run_cli(["changelog", "--include-unreleased", "--json"], cwd=tmp_path) == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["project"] == "demo"
    assert [v["version"] for v in payload["versions"]] == ["0.10.0", "0.9.0"]
    assert [u["spec_id"] for u in payload["unreleased"]] == ["000003"]


def test_changelog_includes_parent_epic_badge_links_and_json_fields(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """000111 (AC-1..AC-4): Child specs display clickable parent epic links and fallback cleanly."""
    assert run_cli(["init", "--project", "epicdemo"], cwd=tmp_path) == 0
    assert run_cli(["new", "epic", "Sandbox Platform"], cwd=tmp_path) == 0
    assert run_cli(["new", "spec", "Schema Compiler", "--epic", "E-0001"], cwd=tmp_path) == 0
    assert run_cli(["new", "spec", "Orphan Child"], cwd=tmp_path) == 0
    assert run_cli(["new", "spec", "Standalone Feature"], cwd=tmp_path) == 0

    epic_file = next((tmp_path / "specs" / "epics").glob("E-0001-*/EPIC.md"))
    epic_file.write_text(
        """---
id: E-0001
kind: epic
title: Sandbox Platform
status: done
version: 0.2.0
created: 2026-12-16 10:00
updated: 2026-12-16 12:00
tests:
  required: true
---

# E-0001 — Sandbox Platform
""",
        encoding="utf-8",
    )

    child_file = next((tmp_path / "specs").glob("000001-*/specification.md"))
    child_file.write_text(
        """---
id: '000001'
kind: spec
title: Schema Compiler
status: done
epic_id: E-0001
version: 0.1.0
created: 2026-12-16 10:00
updated: 2026-12-16 11:00
tests:
  required: true
---

# 000001 — Schema Compiler
""",
        encoding="utf-8",
    )

    orphan_file = next((tmp_path / "specs").glob("000002-*/specification.md"))
    orphan_file.write_text(
        """---
id: '000002'
kind: spec
title: Orphan Child
status: done
epic_id: E-9999
version: 0.1.0
created: 2026-12-16 10:00
updated: 2026-12-16 11:05
tests:
  required: true
---

# 000002 — Orphan Child
""",
        encoding="utf-8",
    )

    standalone_file = next((tmp_path / "specs").glob("000003-*/specification.md"))
    standalone_file.write_text(
        """---
id: '000003'
kind: spec
title: Standalone Feature
status: done
version: 0.2.0
created: 2026-12-16 10:00
updated: 2026-12-16 12:00
tests:
  required: true
---

# 000003 — Standalone Feature
""",
        encoding="utf-8",
    )

    capsys.readouterr()
    assert run_cli(["changelog"], cwd=tmp_path) == 0
    md = capsys.readouterr().out

    # AC-1: Child spec renders clickable parent epic badge
    assert (
        "- **000001** ([E-0001](specs/epics/E-0001-sandbox-platform/EPIC.md)): "
        "Schema Compiler ([000001](specs/000001-schema-compiler/specification.md))"
    ) in md
    # AC-2: Missing epic falls back to plain (E-9999)
    assert (
        "- **000002** (E-9999): Orphan Child ([000002](specs/000002-orphan-child/specification.md))"
    ) in md
    # AC-3: Standalone spec and epic itself have no parent epic badge
    assert (
        "- **000003**: Standalone Feature "
        "([000003](specs/000003-standalone-feature/specification.md))"
    ) in md
    assert (
        "- **E-0001**: Sandbox Platform ([E-0001](specs/epics/E-0001-sandbox-platform/EPIC.md))"
    ) in md

    # AC-4: JSON payload exposes epic_id and epic_link
    assert run_cli(["changelog", "--json"], cwd=tmp_path) == 0
    data = json.loads(capsys.readouterr().out)
    entries_by_id = {e["spec_id"]: e for rel in data["versions"] for e in rel["entries"]}
    assert entries_by_id["000001"]["epic_id"] == "E-0001"
    assert entries_by_id["000001"]["epic_link"] == "specs/epics/E-0001-sandbox-platform/EPIC.md"
    assert entries_by_id["000002"]["epic_id"] == "E-9999"
    assert entries_by_id["000002"]["epic_link"] is None
    assert entries_by_id["000003"]["epic_id"] is None
    assert entries_by_id["000003"]["epic_link"] is None

    # Nested -o path computes relative epic_link cleanly
    nested_out = tmp_path / "docs" / "CHANGELOG.md"
    assert run_cli(["changelog", "-o", str(nested_out)], cwd=tmp_path) == 0
    nested_md = nested_out.read_text(encoding="utf-8")
    assert "([E-0001](../specs/epics/E-0001-sandbox-platform/EPIC.md))" in nested_md
