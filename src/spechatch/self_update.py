"""Safe PyPI self-update planner, install-method detector, and executor."""

from __future__ import annotations

import importlib.metadata
import json
import re
import subprocess
import sys
import urllib.error
import urllib.request
from collections.abc import Callable
from pathlib import Path
from typing import Any, Literal
from urllib.parse import urlsplit

from pydantic import BaseModel, Field

PYPI_JSON_URL = "https://pypi.org/pypi/spechatch/json"

InstallMethod = Literal["uv_tool", "pipx", "pip", "editable"]

_POST_UPGRADE_HINTS: tuple[str, ...] = (
    "Run 'spechatch agents sync' in your repository to refresh managed skills and rules.",
    "Restart any running 'spechatch mcp' server in your IDE so it loads the new version.",
)

_SEMVER_RE = re.compile(r"^v?(\d+)\.(\d+)\.(\d+)(?:[-.]?(.*))?$")


class SelfUpdateError(RuntimeError):
    """Raised when PyPI version lookup or self-update execution fails."""


class SelfUpdatePlan(BaseModel):
    """Structured plan & execution outcome for `spechatch setup self-update`."""

    current_version: str
    latest_version: str | None = None
    update_available: bool = False
    install_method: InstallMethod = "pip"
    upgrade_command: list[str] | None = None
    editable_checkout: bool = False
    executed: bool = False
    dry_run: bool = False
    post_upgrade_hints: list[str] = Field(default_factory=lambda: list(_POST_UPGRADE_HINTS))


def parse_semver_tuple(raw: str) -> tuple[int, int, int, int, str]:
    """Parse a SemVer string into a comparable tuple (final releases sort after prereleases)."""
    match = _SEMVER_RE.match(raw.strip())
    if not match:
        return (0, 0, 0, 0, raw.strip())
    major, minor, patch = int(match.group(1)), int(match.group(2)), int(match.group(3))
    pre = (match.group(4) or "").strip()
    is_final = 1 if not pre else 0
    return (major, minor, patch, is_final, pre)


def is_newer_version(current: str, latest: str) -> bool:
    """Return True when `latest` is strictly newer than `current`."""
    return parse_semver_tuple(latest) > parse_semver_tuple(current)


def _read_direct_url_metadata(package: str = "spechatch") -> dict[str, Any] | None:
    try:
        dist = importlib.metadata.distribution(package)
    except importlib.metadata.PackageNotFoundError:
        return None
    raw = dist.read_text("direct_url.json")
    if not raw:
        return None
    try:
        parsed = json.loads(raw)
    except json.JSONDecodeError:
        return None
    return parsed if isinstance(parsed, dict) else None


def detect_install_method(
    executable: Path | None = None,
    *,
    direct_url_data: dict[str, Any] | None = None,
    _use_metadata: bool = True,
) -> tuple[InstallMethod, list[str] | None]:
    """Detect how `spechatch` was installed and return `(method, upgrade_argv_or_none)`."""
    meta = direct_url_data
    if meta is None and _use_metadata:
        meta = _read_direct_url_metadata("spechatch")

    if isinstance(meta, dict):
        dir_info = meta.get("dir_info")
        if isinstance(dir_info, dict) and dir_info.get("editable") is True:
            return ("editable", None)

    exe = executable if executable is not None else Path(sys.executable)
    exe_norm = exe.as_posix().lower()

    if "/uv/tools/" in exe_norm or "\\uv\\tools\\" in str(exe).lower():
        return ("uv_tool", ["uv", "tool", "upgrade", "spechatch"])
    if "/pipx/venvs/" in exe_norm or "\\pipx\\venvs\\" in str(exe).lower():
        return ("pipx", ["pipx", "upgrade", "spechatch"])

    return ("pip", [str(exe), "-m", "pip", "install", "--upgrade", "spechatch"])


def fetch_latest_pypi_version(
    *,
    timeout: float = 10.0,
    pypi_url: str = PYPI_JSON_URL,
    current_version: str = "0.0.0",
) -> str:
    """Query PyPI JSON metadata for the latest published `spechatch` version."""
    parsed = urlsplit(pypi_url)
    if parsed.scheme not in ("https", "http"):
        raise SelfUpdateError(f"Unsupported PyPI URL scheme: {parsed.scheme!r}")

    req = urllib.request.Request(
        pypi_url,
        headers={
            "Accept": "application/json",
            "User-Agent": f"spechatch/{current_version}",
        },
        method="GET",
    )
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:  # noqa: S310
            raw = resp.read().decode("utf-8", errors="replace")
    except (urllib.error.URLError, TimeoutError, OSError) as exc:
        raise SelfUpdateError(f"Failed to check PyPI ({pypi_url}): {exc}") from exc

    try:
        data = json.loads(raw)
    except json.JSONDecodeError as exc:
        raise SelfUpdateError(f"Invalid JSON returned by PyPI: {exc}") from exc

    info = data.get("info") if isinstance(data, dict) else None
    version = info.get("version") if isinstance(info, dict) else None
    if not isinstance(version, str) or not version.strip():
        raise SelfUpdateError("PyPI response did not contain a valid info.version field.")
    return version.strip()


def build_self_update_plan(
    *,
    current_version: str,
    timeout: float = 10.0,
    dry_run: bool = False,
    pypi_url: str = PYPI_JSON_URL,
    executable: Path | None = None,
    direct_url_data: dict[str, Any] | None = None,
    version_fetcher: Callable[..., str] | None = None,
) -> SelfUpdatePlan:
    """Inspect current install & latest PyPI release and build a `SelfUpdatePlan`."""
    fetcher = version_fetcher if version_fetcher is not None else fetch_latest_pypi_version
    latest = fetcher(timeout=timeout, pypi_url=pypi_url, current_version=current_version)
    method, argv = detect_install_method(
        executable=executable,
        direct_url_data=direct_url_data,
        _use_metadata=(direct_url_data is None and executable is None),
    )
    update_available = is_newer_version(current_version, latest)
    return SelfUpdatePlan(
        current_version=current_version,
        latest_version=latest,
        update_available=update_available,
        install_method=method,
        upgrade_command=argv,
        editable_checkout=(method == "editable"),
        executed=False,
        dry_run=dry_run,
    )


def execute_self_update(
    plan: SelfUpdatePlan,
    *,
    runner: Callable[..., subprocess.CompletedProcess[Any]] | None = None,
) -> int:
    """Execute `plan.upgrade_command` safely with `shell=False`. Returns subprocess exit code."""
    if plan.editable_checkout or not plan.upgrade_command:
        raise SelfUpdateError(
            "Cannot self-update an editable development checkout. "
            "Run 'git pull && uv sync --all-extras' instead."
        )
    run_fn = runner if runner is not None else subprocess.run
    try:
        proc = run_fn(plan.upgrade_command, shell=False, check=False)
    except OSError as exc:
        raise SelfUpdateError(
            f"Failed to execute '{' '.join(plan.upgrade_command)}': {exc}"
        ) from exc
    return int(proc.returncode)


def render_self_update_plan_text(plan: SelfUpdatePlan) -> str:
    """Render human-readable summary of a `SelfUpdatePlan`."""
    lines: list[str] = [
        f"Installed version: {plan.current_version}",
        f"Latest on PyPI:    {plan.latest_version or 'unknown'}",
        f"Install method:    {plan.install_method}",
    ]
    if not plan.update_available:
        lines.append("Status:            spechatch is already up to date.")
        return "\n".join(lines) + "\n"

    if plan.editable_checkout:
        lines.append(
            "Status:            Editable development checkout detected — refusing to overwrite."
        )
        lines.append("Action:            Run 'git pull && uv sync --all-extras' to update locally.")
        return "\n".join(lines) + "\n"

    cmd_str = " ".join(plan.upgrade_command or [])
    if plan.dry_run:
        lines.append(f"Planned command:   {cmd_str} (dry-run — not executed)")
    elif plan.executed:
        lines.append(f"Executed command:  {cmd_str}")
    else:
        lines.append(f"Upgrade command:   {cmd_str}")

    lines.append("")
    lines.append("After upgrading:")
    for hint in plan.post_upgrade_hints:
        lines.append(f"  - {hint}")
    return "\n".join(lines) + "\n"
