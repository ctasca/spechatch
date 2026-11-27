from __future__ import annotations

from pathlib import Path

from spechatch.config import default_project_config
from spechatch.roadmap import diff_roadmap, sync_roadmap
from spechatch.specs import create_spec


def test_roadmap_sync_grouped_by_kind_without_epic_duplication(tmp_path: Path) -> None:
    cfg = default_project_config("demo")

    create_spec(cfg, tmp_path, kind="epic", title="Auth v2", version="0.2.0")
    s1 = create_spec(
        cfg, tmp_path, kind="spec", title="JWT Tokens", epic_id="E-0001", version="0.2.0"
    )
    create_spec(cfg, tmp_path, kind="spec", title="RBAC Guards", epic_id="E-0001", version="0.2.0")
    create_spec(cfg, tmp_path, kind="bugfix", title="Fix Token Refresh", version="0.2.1")

    # Mark s1 as done and check off 1 of 2 tasks
    s1.primary_file.write_text(
        s1.primary_file.read_text(encoding="utf-8").replace("status: draft", "status: done"),
        encoding="utf-8",
    )
    tasks_file = s1.path / "tasks.md"
    tasks_file.write_text(
        tasks_file.read_text(encoding="utf-8").replace("- [ ] **T1", "- [x] **T1", 1),
        encoding="utf-8",
    )

    # Before sync, diff reports drift
    has_drift, diff_text = diff_roadmap(cfg, tmp_path)
    assert has_drift is True
    assert "E-0001" in diff_text

    # Dry-run writes nothing
    roadmap_path, changed, _ = sync_roadmap(cfg, tmp_path, dry_run=True)
    assert changed is True
    assert not roadmap_path.exists()

    # Real sync writes deterministic roadmap grouped by kind
    roadmap_path, changed, _ = sync_roadmap(cfg, tmp_path)
    assert changed is True
    assert roadmap_path.is_file()
    content = roadmap_path.read_text(encoding="utf-8")

    assert "## Epics" in content
    assert "## Specs" in content
    assert "## Bugfixes" in content
    assert "## Hotfixes" not in content  # empty kinds omitted
    assert "| Kind |" not in content

    # Epic appears ONLY in ## Epics (not duplicated as a row in ## Specs)
    specs_section = content.split("## Specs")[1].split("## Bugfixes")[0]
    assert "\n| `E-0001` |" not in specs_section
    assert "\n| `BUG-0001` |" not in specs_section
    assert "\n| `000001` |" in specs_section
    assert "| 1/2 done |" in content
    assert "| 1/2 |" in content
    assert "`0.2.0`" in content
    assert "`0.2.1`" in content

    # Second sync is idempotent and diff is clean
    _, changed2, _ = sync_roadmap(cfg, tmp_path)
    assert changed2 is False
    has_drift2, _ = diff_roadmap(cfg, tmp_path)
    assert has_drift2 is False
