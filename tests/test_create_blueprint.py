from __future__ import annotations

from pathlib import Path

import pytest

from spechatch.cli import run_cli


def test_create_blueprint_builtin_template_and_force_guard(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    # Works even without spechatch.project.yml
    repo = tmp_path / "payments"
    repo.mkdir()

    rc = run_cli(["create", "blueprint", "--name", "Payment Engine"], cwd=repo)
    assert rc == 0
    assert "Created blueprint at payment-engine-blueprint.md" in capsys.readouterr().out

    out_file = repo / "payment-engine-blueprint.md"
    assert out_file.is_file()
    content = out_file.read_text(encoding="utf-8")
    assert "# Payment Engine — Architecture Blueprint" in content
    assert "`payments`" in content
    assert "payment-engine/" in content

    # Refuses overwrite without --force
    assert run_cli(["create", "blueprint", "--name", "Payment Engine"], cwd=repo) == 1
    assert "already exists" in capsys.readouterr().err

    # Overwrites cleanly with --force
    assert run_cli(["create", "blueprint", "--name", "Payment Engine", "--force"], cwd=repo) == 0


def test_create_blueprint_custom_template_override_and_nested_output(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    repo = tmp_path / "acme-repo"
    repo.mkdir()
    assert run_cli(["init", "--project", "acme"], cwd=repo) == 0
    capsys.readouterr()

    # 1. Project override at .spechatch/templates/blueprint.md is picked up automatically
    tpl_dir = repo / ".spechatch" / "templates"
    tpl_dir.mkdir(parents=True)
    (tpl_dir / "blueprint.md").write_text(
        "# Local Override: {{name}} ({{project}} / {{slug}}) on {{date}}\n",
        encoding="utf-8",
    )

    assert run_cli(["create", "blueprint", "--name", "Data Mesh"], cwd=repo) == 0
    capsys.readouterr()
    override_text = (repo / "data-mesh-blueprint.md").read_text(encoding="utf-8")
    assert override_text.startswith("# Local Override: Data Mesh (acme / data-mesh) on ")

    # 2. Explicit --template overrides local template and --output creates nested parent dirs
    custom_tpl = tmp_path / "custom.md"
    custom_tpl.write_text("# Custom {{name}} for {{project}}\nKeep {{unknown}}\n", encoding="utf-8")

    assert (
        run_cli(
            [
                "create",
                "blueprint",
                "--name",
                "Edge Gateway",
                "--template",
                str(custom_tpl),
                "--output",
                "docs/arch/edge.md",
            ],
            cwd=repo,
        )
        == 0
    )
    capsys.readouterr()
    nested = repo / "docs" / "arch" / "edge.md"
    assert nested.is_file()
    nested_text = nested.read_text(encoding="utf-8")
    assert "# Custom Edge Gateway for acme" in nested_text
    assert "Keep {{unknown}}" in nested_text

    # 3. Missing --template exits 1 with clear error
    assert (
        run_cli(
            ["create", "blueprint", "--name", "Bad", "--template", "missing.md"],
            cwd=repo,
        )
        == 1
    )
    assert "Blueprint template not found" in capsys.readouterr().err

    # 4. Empty --name exits 1 with clear error
    assert run_cli(["create", "blueprint", "--name", "   "], cwd=repo) == 1
    assert "must not be empty" in capsys.readouterr().err
