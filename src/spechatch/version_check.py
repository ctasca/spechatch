"""Install-method-aware version update checks with 24h local cache and Incubator skew detection."""

from __future__ import annotations

import importlib.metadata
import json
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Literal

from pydantic import BaseModel

PYPI_PACKAGE_JSON_URL = "https://pypi.org/pypi/spechatch/json"
DEFAULT_CACHE_TTL_SECONDS = 86_400
_STABLE_SEMVER_RE = re.compile(r"^v?(\d+)\.(\d+)\.(\d+)$")

InstallMethod = Literal["editable", "uv-tool", "pipx", "pip"]


def installed_version(package_name: str = "spechatch") -> str:
    """Return the installed package version via importlib.metadata."""
    try:
        return importlib.metadata.version(package_name)
    except importlib.metadata.PackageNotFoundError:
        return "0.0.0"


class InstallInfo(BaseModel):
    """Detected installation method and safe upgrade command for `spechatch`."""

    method: InstallMethod
    editable: bool = False
    source_path: str | None = None
    upgrade_command: str


class VersionCheckResult(BaseModel):
    """Result of checking installed `spechatch` against PyPI and/or an Incubator server."""

    current: str
    latest: str | None = None
    update_available: bool = False
    install_method: InstallMethod = "pip"
    editable: bool = False
    upgrade_hint: str | None = None
    from_cache: bool = False
    incubator_version: str | None = None
    incubator_skew: bool = False
    incubator_hint: str | None = None


def parse_stable_semver(version_str: str) -> tuple[int, int, int] | None:
    """Parse a strict stable `X.Y.Z` SemVer string, returning `None` for prereleases/invalid."""
    match = _STABLE_SEMVER_RE.match(version_str.strip())
    if not match:
        return None
    return (int(match.group(1)), int(match.group(2)), int(match.group(3)))


def _file_url_to_path(url: str) -> str | None:
    if not url.startswith("file://"):
        return None
    parsed = urllib.parse.urlparse(url)
    path = urllib.parse.unquote(parsed.path)
    if parsed.netloc and parsed.netloc != "localhost":
        return f"//{parsed.netloc}{path}"
    return path or None


def detect_install_info(
    package_name: str = "spechatch",
    *,
    sys_prefix: str | None = None,
) -> InstallInfo:
    """Detect whether `spechatch` is installed editable, via `uv tool`, `pipx`, or `pip`."""
    try:
        dist = importlib.metadata.distribution(package_name)
        direct_raw = dist.read_text("direct_url.json")
    except (importlib.metadata.PackageNotFoundError, OSError):
        direct_raw = None

    if direct_raw:
        try:
            direct_data = json.loads(direct_raw)
        except json.JSONDecodeError:
            direct_data = None
        if isinstance(direct_data, dict):
            dir_info = direct_data.get("dir_info")
            if isinstance(dir_info, dict) and dir_info.get("editable") is True:
                src_path = _file_url_to_path(str(direct_data.get("url") or ""))
                cmd = f"git -C {src_path} pull" if src_path else "git pull"
                return InstallInfo(
                    method="editable",
                    editable=True,
                    source_path=src_path,
                    upgrade_command=cmd,
                )

    prefix_norm = (sys_prefix if sys_prefix is not None else sys.prefix).replace("\\", "/").lower()
    if "/uv/tools/" in prefix_norm:
        return InstallInfo(
            method="uv-tool",
            editable=False,
            upgrade_command="uv tool upgrade spechatch",
        )
    if "/pipx/venvs/" in prefix_norm:
        return InstallInfo(
            method="pipx",
            editable=False,
            upgrade_command="pipx upgrade spechatch",
        )
    return InstallInfo(
        method="pip",
        editable=False,
        upgrade_command="pip install -U spechatch",
    )


def default_update_cache_path() -> Path:
    """Return the default per-user 24h PyPI version cache path."""
    return Path.home() / ".cache" / "spechatch" / "version-check.json"


def _read_cached_latest(
    cache_path: Path,
    *,
    now: float,
    ttl_seconds: float,
) -> str | None:
    try:
        if not cache_path.is_file():
            return None
        raw = json.loads(cache_path.read_text(encoding="utf-8"))
        if not isinstance(raw, dict):
            return None
        checked_at = raw.get("checked_at")
        latest = raw.get("latest")
        if not isinstance(checked_at, (int, float)) or not isinstance(latest, str):
            return None
        if (now - float(checked_at)) > ttl_seconds:
            return None
        if parse_stable_semver(latest) is None:
            return None
        return latest
    except (OSError, json.JSONDecodeError, ValueError):
        return None


def _write_cached_latest(cache_path: Path, latest: str, *, now: float) -> None:
    try:
        cache_path.parent.mkdir(parents=True, exist_ok=True)
        payload = json.dumps({"latest": latest, "checked_at": now}, indent=2) + "\n"
        cache_path.write_text(payload, encoding="utf-8")
    except OSError:
        return


def fetch_latest_pypi_version(
    *,
    url: str = PYPI_PACKAGE_JSON_URL,
    timeout: float = 2.0,
) -> str | None:
    """Fetch the latest stable `spechatch` version from PyPI, failing silently on any error."""
    req = urllib.request.Request(
        url,
        headers={
            "Accept": "application/json",
            "User-Agent": f"spechatch/{installed_version()}",
        },
        method="GET",
    )
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:  # noqa: S310
            data = json.loads(resp.read().decode("utf-8"))
    except (urllib.error.URLError, TimeoutError, OSError, json.JSONDecodeError, ValueError):
        return None

    if not isinstance(data, dict):
        return None
    info = data.get("info")
    if not isinstance(info, dict):
        return None
    latest = info.get("version")
    if not isinstance(latest, str) or parse_stable_semver(latest) is None:
        return None
    return latest.strip()


def check_for_update(
    *,
    current_version: str | None = None,
    cache_path: Path | None = None,
    ttl_seconds: float = DEFAULT_CACHE_TTL_SECONDS,
    allow_network: bool = True,
    timeout: float = 2.0,
    no_update_check: bool = False,
    incubator_version: str | None = None,
    install_info: InstallInfo | None = None,
    now: float | None = None,
) -> VersionCheckResult:
    """Check whether a newer stable release or CLI/Incubator version skew exists."""
    resolved_current = current_version if current_version is not None else installed_version()
    info = install_info if install_info is not None else detect_install_info()
    ts = time.time() if now is None else now
    resolved_cache = cache_path if cache_path is not None else default_update_cache_path()

    latest: str | None = None
    from_cache = False
    if not no_update_check:
        cached = _read_cached_latest(resolved_cache, now=ts, ttl_seconds=ttl_seconds)
        if cached is not None:
            latest = cached
            from_cache = True
        elif allow_network:
            fetched = fetch_latest_pypi_version(timeout=timeout)
            if fetched is not None:
                latest = fetched
                _write_cached_latest(resolved_cache, fetched, now=ts)

    cur_tuple = parse_stable_semver(resolved_current)
    lat_tuple = parse_stable_semver(latest) if latest is not None else None
    update_available = cur_tuple is not None and lat_tuple is not None and lat_tuple > cur_tuple

    upgrade_hint: str | None = None
    if update_available:
        if info.editable:
            loc_label = info.source_path or "local checkout"
            upgrade_hint = f"Editable local install ({loc_label}); pull latest changes ({info.upgrade_command})."
        else:
            upgrade_hint = f"Run '{info.upgrade_command}' to upgrade."

    inc_clean = incubator_version.strip().lstrip("v") if incubator_version else None
    if inc_clean in ("", "?"):
        inc_clean = None
    incubator_skew = bool(inc_clean and inc_clean != resolved_current.strip().lstrip("v"))
    incubator_hint: str | None = None
    if incubator_skew and inc_clean is not None:
        if info.editable:
            incubator_hint = (
                f"CLI v{resolved_current} differs from Incubator v{inc_clean}; "
                "restart 'spechatch serve' to reload local editable code."
            )
        else:
            incubator_hint = (
                f"CLI v{resolved_current} differs from Incubator v{inc_clean}; "
                "upgrade the older side so client and server stay aligned."
            )

    return VersionCheckResult(
        current=resolved_current,
        latest=latest,
        update_available=update_available,
        install_method=info.method,
        editable=info.editable,
        upgrade_hint=upgrade_hint,
        from_cache=from_cache,
        incubator_version=inc_clean,
        incubator_skew=incubator_skew,
        incubator_hint=incubator_hint,
    )


def format_cli_update_nudge(result: VersionCheckResult) -> str | None:
    """Return a concise stderr nudge for interactive non-editable CLI installs, or `None`."""
    if not result.update_available or result.editable or not result.latest:
        return None
    hint_part = f" ({result.upgrade_hint})" if result.upgrade_hint else ""
    return f"Update available: spechatch {result.current} -> {result.latest}{hint_part}"
