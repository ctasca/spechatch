from __future__ import annotations

from pathlib import Path

import pytest

from spechatch.cli import run_cli


def test_incubator_init_creates_dockerfile_and_dockerignore(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    assert run_cli(["incubator", "init"], cwd=tmp_path) == 0
    out = capsys.readouterr().out
    assert "Created Dockerfile" in out
    assert "Created .dockerignore" in out
    assert "docker build -t spechatch-incubator ." in out

    df = tmp_path / "Dockerfile"
    di = tmp_path / ".dockerignore"
    assert df.is_file()
    assert di.is_file()
    assert b"\r\n" not in df.read_bytes()
    assert b"\r\n" not in di.read_bytes()

    df_text = df.read_text(encoding="utf-8")
    assert "FROM python:3.11-slim@sha256:" in df_text
    assert "uv==0.10.4" in df_text
    assert "pip install --no-cache-dir --require-hashes" in df_text
    assert "--hash=sha256:" in df_text
    assert "ghcr.io" not in df_text
    assert "spechatch[incubator,mysql]==" in df_text
    assert "USER spechatch" in df_text
    assert "HEALTHCHECK" in df_text
    assert "/api/spechatch/v1/health" in df_text
    assert 'CMD ["spechatch", "serve", "--host", "0.0.0.0", "--port", "8787"]' in df_text


def test_incubator_init_refuses_overwrite_without_filename_or_force(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    existing = tmp_path / "Dockerfile"
    existing.write_text("FROM alpine:latest\n", encoding="utf-8")

    assert run_cli(["incubator", "init"], cwd=tmp_path) == 1
    err = capsys.readouterr().err
    assert "already exists" in err
    assert "--filename Dockerfile.spechatch" in err
    assert "--path" in err
    assert "--force" in err
    # Original Dockerfile untouched
    assert existing.read_text(encoding="utf-8") == "FROM alpine:latest\n"


def test_incubator_init_custom_filename_preserves_existing_dockerignore(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    (tmp_path / "Dockerfile").write_text("FROM node:22\n", encoding="utf-8")
    (tmp_path / ".dockerignore").write_text("node_modules\n", encoding="utf-8")

    assert run_cli(["incubator", "init", "--filename", "Dockerfile.spechatch"], cwd=tmp_path) == 0
    out = capsys.readouterr().out
    assert "Created Dockerfile.spechatch" in out
    assert "Preserved existing .dockerignore" in out
    assert "docker build -f Dockerfile.spechatch -t spechatch-incubator ." in out

    assert (tmp_path / "Dockerfile").read_text(encoding="utf-8") == "FROM node:22\n"
    assert (tmp_path / ".dockerignore").read_text(encoding="utf-8") == "node_modules\n"
    assert (tmp_path / "Dockerfile.spechatch").is_file()


def test_incubator_init_path_version_force_and_invalid_filename(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    assert (
        run_cli(
            ["incubator", "init", "--path", "deploy/inc", "--version", "latest"],
            cwd=tmp_path,
        )
        == 0
    )
    capsys.readouterr()
    df = tmp_path / "deploy" / "inc" / "Dockerfile"
    assert '"spechatch[incubator,mysql]"' in df.read_text(encoding="utf-8")

    # Overwrite with --force and pinned version
    assert (
        run_cli(
            [
                "incubator",
                "init",
                "--path",
                "deploy/inc",
                "--version",
                "0.42.0",
                "--force",
            ],
            cwd=tmp_path,
        )
        == 0
    )
    capsys.readouterr()
    assert '"spechatch[incubator,mysql]==0.42.0"' in df.read_text(encoding="utf-8")

    # Reject path separators in --filename
    assert run_cli(["incubator", "init", "--filename", "sub/Dockerfile"], cwd=tmp_path) == 1
    assert "plain filename" in capsys.readouterr().err
