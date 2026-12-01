#!/usr/bin/env python3
"""CLI utility to bump application SemVer version across all project manifests."""

from __future__ import annotations

import argparse
import re
import subprocess
import sys
from pathlib import Path

SEMVER_REGEX = re.compile(r"^(\d+)\.(\d+)\.(\d+)(?:-[\w.-]+)?$")


def get_repo_root() -> Path:
    return Path(__file__).resolve().parent.parent


def read_current_version(pyproject_path: Path) -> str:
    content = pyproject_path.read_text(encoding="utf-8")
    match = re.search(r'(?m)^version\s*=\s*"([^"]+)"', content)
    if not match:
        raise ValueError(f"Could not find version string in {pyproject_path}")
    return match.group(1)


def compute_next_version(current: str, target_or_part: str) -> str:
    target = target_or_part.strip().lower()
    match = SEMVER_REGEX.match(current)
    if not match:
        raise ValueError(f"Current version '{current}' is not valid SemVer (x.y.z).")

    major, minor, patch = int(match.group(1)), int(match.group(2)), int(match.group(3))

    if target in ("patch", "p"):
        return f"{major}.{minor}.{patch + 1}"
    if target in ("minor", "min", "m"):
        return f"{major}.{minor + 1}.0"
    if target in ("major", "maj"):
        return f"{major + 1}.0.0"

    if SEMVER_REGEX.match(target_or_part.strip()):
        return target_or_part.strip()

    raise ValueError(
        f"Invalid bump target: '{target_or_part}'. Must be 'patch', 'minor', 'major', or an explicit SemVer string (e.g. 0.2.0)."
    )


def update_pyproject_toml(path: Path, new_version: str) -> None:
    content = path.read_text(encoding="utf-8")
    updated = re.sub(
        r'(?m)^version\s*=\s*"[^"]+"',
        f'version = "{new_version}"',
        content,
        count=1,
    )
    path.write_text(updated, encoding="utf-8")


def update_package_json(path: Path, new_version: str) -> bool:
    if not path.is_file():
        return False
    content = path.read_text(encoding="utf-8")
    updated = re.sub(
        r'"version":\s*"[^"]+"',
        f'"version": "{new_version}"',
        content,
        count=1,
    )
    path.write_text(updated, encoding="utf-8")
    return True


def update_version_ts(path: Path, new_version: str) -> bool:
    if not path.is_file():
        return False
    content = path.read_text(encoding="utf-8")
    updated = re.sub(
        r"export const APP_VERSION = '[^']+'",
        f"export const APP_VERSION = '{new_version}'",
        content,
        count=1,
    )
    path.write_text(updated, encoding="utf-8")
    return True


def update_readme(path: Path, new_version: str) -> bool:
    if not path.is_file():
        return False
    content = path.read_text(encoding="utf-8")
    updated = re.sub(
        r"https://img\.shields\.io/badge/version-[^)]+-6366f1",
        f"https://img.shields.io/badge/version-{new_version}-6366f1",
        content,
        count=1,
    )
    path.write_text(updated, encoding="utf-8")
    return True


def sync_uv_lock(repo_root: Path) -> None:
    print("==> Running 'uv sync' to update uv.lock...")
    res = subprocess.run(["uv", "sync"], cwd=repo_root, check=False)
    if res.returncode != 0:
        print(f"Warning: 'uv sync' exited with status {res.returncode}", file=sys.stderr)


def bump_all_manifests(target: str = "patch", sync: bool = True) -> tuple[str, str, list[str]]:
    root = get_repo_root()
    pyproject_path = root / "pyproject.toml"
    package_json_path = root / "web" / "package.json"
    version_ts_path = root / "web" / "src" / "version.ts"
    readme_path = root / "README.md"

    current = read_current_version(pyproject_path)
    new_version = compute_next_version(current, target)

    updated_files: list[str] = ["pyproject.toml"]
    update_pyproject_toml(pyproject_path, new_version)
    if update_package_json(package_json_path, new_version):
        updated_files.append("web/package.json")
    if update_version_ts(version_ts_path, new_version):
        updated_files.append("web/src/version.ts")
    if update_readme(readme_path, new_version):
        updated_files.append("README.md")

    if sync:
        sync_uv_lock(root)
        updated_files.append("uv.lock")

    return current, new_version, updated_files


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Bump SemVer version across pyproject.toml, uv.lock, README.md, and optional web manifests."
    )
    parser.add_argument(
        "target",
        nargs="?",
        default="patch",
        help="Bump type ('patch', 'minor', 'major') or explicit version (e.g. '0.2.0'). Default is 'patch'.",
    )
    parser.add_argument(
        "--no-sync",
        action="store_true",
        help="Skip running 'uv sync'.",
    )
    args = parser.parse_args()

    current, new_version, updated_files = bump_all_manifests(
        target=args.target, sync=not args.no_sync
    )
    print(f"Successfully bumped version: {current} -> {new_version}")
    print("Updated files:")
    for file_path in updated_files:
        print(f"  - {file_path}")


if __name__ == "__main__":
    main()
