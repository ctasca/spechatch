"""Layer 1 SDD & AI-Agent Security Audit engine (`spechatch security audit`)."""

from __future__ import annotations

import json
import os
import re
import subprocess
import tomllib
from pathlib import Path
from typing import Any, Literal

from pydantic import BaseModel, Field

from spechatch.config import ProjectConfig
from spechatch.links import find_unsafe_link_issues
from spechatch.specs import discover_specs

Severity = Literal["critical", "high", "medium", "low"]
Category = Literal["secrets", "ai-rules", "workspace", "ci", "scanner"]

ALL_CATEGORIES: tuple[Category, ...] = ("secrets", "ai-rules", "workspace", "ci")
SEVERITY_RANK: dict[Severity, int] = {
    "low": 1,
    "medium": 2,
    "high": 3,
    "critical": 4,
}

_IGNORE_MARKER = "spechatch-security-ignore"

_SKIP_DIRS = {
    ".git",
    ".venv",
    "venv",
    "__pycache__",
    ".mypy_cache",
    ".pytest_cache",
    ".ruff_cache",
    "node_modules",
    "dist",
    "build",
    ".spechatch",
}

_SKIP_FILENAMES = {
    "uv.lock",
    "package-lock.json",
    "yarn.lock",
    "pnpm-lock.yaml",
    "poetry.lock",
    "Cargo.lock",
}

_BINARY_EXTENSIONS = {
    ".png",
    ".jpg",
    ".jpeg",
    ".gif",
    ".webp",
    ".ico",
    ".pdf",
    ".zip",
    ".tar",
    ".gz",
    ".whl",
    ".pyc",
    ".so",
    ".dylib",
    ".dll",
    ".exe",
    ".db",
    ".sqlite",
    ".sqlite3",
    ".woff",
    ".woff2",
    ".ttf",
    ".eot",
}

_PLACEHOLDER_SECRETS = {
    "pass",
    "password",
    "passwd",
    "secret",
    "changeme",
    "replace-me",
    "replace_me",
    "example",
    "dummy",
    "test",
    "placeholder",
    "your-password",
    "your_password",
    "xxx",
    "xxxx",
    "****",
}

_SECRET_PATTERNS: tuple[tuple[str, Severity, re.Pattern[str], str, str], ...] = (
    (
        "spechatch_api_key",
        "critical",
        re.compile(r"\bshk_[A-Za-z0-9_-]{20,}\b"),
        "Hardcoded spechatch API key (`shk_...`) detected.",
        "Revoke the key in the Incubator and store it via `spechatch secret set` or an environment variable.",
    ),
    (
        "private_key_block",
        "critical",
        re.compile(r"-----BEGIN (?:RSA |EC |DSA |OPENSSH |PGP )?PRIVATE KEY-----"),
        "Private key block detected in repository file.",
        "Remove the private key from the repository, rotate the keypair, and store it in a secrets manager.",
    ),
    (
        "aws_access_key",
        "critical",
        re.compile(r"\bAKIA[0-9A-Z]{16}\b"),
        "AWS Access Key ID (`AKIA...`) detected.",
        "Rotate the IAM credential immediately and load it from environment variables or AWS IAM roles.",
    ),
    (
        "github_token",
        "critical",
        re.compile(r"\b(?:ghp_[A-Za-z0-9]{36}|github_pat_[A-Za-z0-9_]{22,})\b"),
        "GitHub personal access token detected.",
        "Revoke the token in GitHub Settings and use GitHub Actions OIDC or repository secrets.",
    ),
    (
        "llm_api_key",
        "critical",
        re.compile(r"\b(?:sk-ant-[A-Za-z0-9_-]{20,}|sk-[A-Za-z0-9]{32,})\b"),
        "LLM provider API key (`sk-...`) detected.",
        "Revoke the API key and inject it via environment variables or a local `.env` (gitignored).",
    ),
    (
        "webhook_url_leak",
        "high",
        re.compile(
            r"https://(?:hooks\.slack\.com/services/T[A-Z0-9]{8,}/B[A-Z0-9]{8,}/[A-Za-z0-9]{20,}"
            r"|discord(?:app)?\.com/api/webhooks/[0-9]{15,}/[A-Za-z0-9_-]{30,}"
            r"|[A-Za-z0-9.-]+\.webhook\.office\.com/webhookb2/[A-Za-z0-9@/_-]{20,})"
        ),
        "Live incoming webhook URL (Slack/Discord/Teams) detected.",
        "Rotate the webhook URL and reference it via environment variables instead of committing it.",
    ),
)

_DB_URL_RE = re.compile(
    r"\b(?:postgres(?:ql)?|mysql(?:\+pymysql)?|mariadb|mongodb(?:\+srv)?|redis)://"
    r"(?P<user>[^:\s/@\"'`<>]+):(?P<pw>[^@\s/\"'`<>]+)@(?P<host>[^:\s/\"'`<>]+)",
    re.IGNORECASE,
)

_CREDENTIALED_HTTP_URL_RE = re.compile(
    r"\b(?P<scheme>https?)://(?P<user>[^:\s/@\"'`<>]+):(?P<pw>[^@\s/\"'`<>]+)@(?P<host>[^:\s/\"'`<>]+)",
    re.IGNORECASE,
)

_PIPE_TO_SHELL_RE = re.compile(
    r"\b(?:curl|wget)\b[^\n|]*\|\s*(?:sudo\s+)?(?:ba|z|da)?sh\b",
    re.IGNORECASE,
)

_UNPINNED_ACTION_RE = re.compile(r"^\s*-?\s*uses:\s*([^\s#]+@(?:main|master|HEAD))\b")
_WRITE_ALL_PERM_RE = re.compile(r"^\s*permissions:\s*write-all\b")

_PLAINTEXT_CONFIG_SECRET_RE = re.compile(
    r"^\s*(?:api_key|token|secret|password)\s*:\s*(?!['\"]?\$\{[A-Za-z0-9_]+\}['\"]?\s*$)"
    r"['\"]?([^\s'\"#]{6,})['\"]?",
    re.IGNORECASE,
)
_CONFIG_HTTP_URL_RE = re.compile(
    r"^\s*(?:url|incubator_url|base_url|SPECHATCH_URL)\s*[:=]\s*['\"]?(http://[^\s'\"#]+)",
    re.IGNORECASE,
)

_SENSITIVE_TRACKED_NAMES = {".env", ".env.local", ".env.production"}
_SENSITIVE_TRACKED_EXTS = {".pem", ".key", ".p12", ".pfx"}
_SAFE_ENV_TEMPLATE_NAMES = {".env.example", ".env.sample", ".env.template"}


def _is_sensitive_tracked_path(tracked: str) -> bool:
    """Return True when a Git-tracked path is a sensitive secret or credential file."""
    p = Path(tracked)
    name_low = p.name.lower()
    if p.name in _SENSITIVE_TRACKED_NAMES or p.suffix.lower() in _SENSITIVE_TRACKED_EXTS:
        return True
    if tracked.startswith(".spechatch/"):
        if name_low in _SAFE_ENV_TEMPLATE_NAMES:
            return False
        return name_low == ".env" or name_low.startswith(".env.") or name_low.endswith(".env")
    return False


class SecurityAuditError(Exception):
    """Raised when security audit arguments or workspace state are invalid."""


class SecurityFinding(BaseModel):
    """Single deterministic finding returned by `spechatch security audit`."""

    code: str
    category: Category
    severity: Severity
    message: str
    file: str
    line: int | None = None
    remediation: str
    redacted_preview: str | None = None


def mask_secret_value(raw: str) -> str:
    """Return a safe masked preview (`prefix****suffix`, or `****` for values shorter than 10 chars)."""
    cleaned = raw.strip()
    if len(cleaned) < 10:
        return "****"
    return f"{cleaned[:4]}****{cleaned[-4:]}"


def _mask_uri_password(match: re.Match[str]) -> str:
    full = match.group(0)
    pw_start = match.start("pw") - match.start(0)
    pw_end = match.end("pw") - match.start(0)
    return f"{full[:pw_start]}{mask_secret_value(match.group('pw'))}{full[pw_end:]}"


def redact_secrets_in_text(text: str) -> str:
    """Mask any known secret tokens or credentialed URI passwords occurring in `text`."""
    if not text:
        return text
    redacted = text
    for _code, _severity, pattern, _message, _remediation in _SECRET_PATTERNS:
        redacted = pattern.sub(lambda m: mask_secret_value(m.group(0)), redacted)
    redacted = _DB_URL_RE.sub(_mask_uri_password, redacted)
    redacted = _CREDENTIALED_HTTP_URL_RE.sub(_mask_uri_password, redacted)
    return redacted


class SecurityAuditReport(BaseModel):
    """Structured result returned by `run_security_audit()`."""

    project: str
    passed: bool
    fail_on: Severity
    categories: list[Category] = Field(default_factory=list)
    scanned_files: int = 0
    summary_by_severity: dict[str, int] = Field(default_factory=dict)
    findings: list[SecurityFinding] = Field(default_factory=list)


def _is_hidden_unicode(ch: str) -> bool:
    cp = ord(ch)
    # Bidirectional override / isolate controls
    if 0x202A <= cp <= 0x202E or 0x2066 <= cp <= 0x2069:
        return True
    # Zero-width format characters (ZWSP, ZWNJ, ZWJ, LRM, RLM)
    if 0x200B <= cp <= 0x200F:
        return True
    # Unicode Tag block (used in invisible prompt-injection payloads)
    return 0xE0000 <= cp <= 0xE007F


def _is_localhost(host: str) -> bool:
    h = host.lower().strip("[]")
    return h in {"localhost", "127.0.0.1", "::1", "0.0.0.0"} or h.endswith(".local")


def _iter_repo_text_files(cwd: Path, *, include_tests: bool = False) -> list[Path]:
    result: list[Path] = []
    for root, dirs, filenames in os.walk(cwd):
        root_path = Path(root)
        rel_root = root_path.relative_to(cwd)
        dirs[:] = sorted(
            d
            for d in dirs
            if d not in _SKIP_DIRS
            and (include_tests or not (rel_root == Path(".") and d == "tests"))
        )
        for fname in sorted(filenames):
            if fname in _SKIP_FILENAMES:
                continue
            fpath = root_path / fname
            if fpath.suffix.lower() in _BINARY_EXTENSIONS:
                continue
            try:
                if fpath.stat().st_size > 1_048_576:  # Skip files > 1 MB
                    continue
            except OSError:
                continue
            result.append(fpath)
    return result


def _read_text_safe(path: Path) -> str | None:
    try:
        raw = path.read_bytes()
    except OSError:
        return None
    if b"\x00" in raw[:4096]:
        return None
    try:
        return raw.decode("utf-8")
    except UnicodeDecodeError:
        return None


def _scan_secrets(cwd: Path, files: list[Path]) -> list[SecurityFinding]:
    findings: list[SecurityFinding] = []
    for fpath in files:
        rel = fpath.relative_to(cwd).as_posix()
        text = _read_text_safe(fpath)
        if text is None:
            continue
        for lineno, line in enumerate(text.splitlines(), start=1):
            if _IGNORE_MARKER in line:
                continue
            for code, severity, pattern, message, remediation in _SECRET_PATTERNS:
                for secret_match in pattern.finditer(line):
                    findings.append(
                        SecurityFinding(
                            code=code,
                            category="secrets",
                            severity=severity,
                            message=message,
                            file=rel,
                            line=lineno,
                            remediation=remediation,
                            redacted_preview=mask_secret_value(secret_match.group(0)),
                        )
                    )
            for db_match in _DB_URL_RE.finditer(line):
                pw = db_match.group("pw").strip()
                host = db_match.group("host").strip()
                if (
                    _is_localhost(host)
                    or pw.lower() in _PLACEHOLDER_SECRETS
                    or pw.startswith("${")
                    or pw.startswith("<")
                    or host.startswith("${")
                    or host.startswith("<")
                ):
                    continue
                findings.append(
                    SecurityFinding(
                        code="database_url_credentials",
                        category="secrets",
                        severity="high",
                        message=f"Database URL with embedded credentials for remote host '{host}'.",
                        file=rel,
                        line=lineno,
                        remediation="Move the database URL into a gitignored `.env` or secret store.",
                        redacted_preview=_mask_uri_password(db_match),
                    )
                )
    return findings


def _collect_ai_rule_files(cwd: Path, config: ProjectConfig) -> list[Path]:
    candidates: list[Path] = []
    scan_dirs = [
        cwd / ".agents",
        cwd / ".cursor",
        cwd / ".claude",
        cwd / config.paths.specs_dir,
    ]
    for d in scan_dirs:
        if d.is_dir():
            for fpath in sorted(d.rglob("*")):
                if fpath.is_file() and fpath.suffix.lower() not in _BINARY_EXTENSIONS:
                    candidates.append(fpath)
    single_files = [
        cwd / "CLAUDE.md",
        cwd / "AGENTS.md",
        cwd / ".github" / "copilot-instructions.md",
    ]
    for fpath in single_files:
        if fpath.is_file():
            candidates.append(fpath)
    # Deduplicate preserving order
    seen: set[Path] = set()
    unique: list[Path] = []
    for p in candidates:
        if p not in seen:
            seen.add(p)
            unique.append(p)
    return unique


def _scan_ai_rules(cwd: Path, config: ProjectConfig) -> tuple[list[SecurityFinding], int]:
    findings: list[SecurityFinding] = []
    files = _collect_ai_rule_files(cwd, config)
    specs_dir_prefix = config.paths.specs_dir.rstrip("/") + "/"
    for fpath in files:
        rel = fpath.relative_to(cwd).as_posix()
        text = _read_text_safe(fpath)
        if text is None:
            continue
        is_spec_file = rel.startswith(specs_dir_prefix)
        for lineno, line in enumerate(text.splitlines(), start=1):
            if _IGNORE_MARKER in line:
                continue
            bad_chars = sorted({f"U+{ord(ch):04X}" for ch in line if _is_hidden_unicode(ch)})
            if bad_chars:
                findings.append(
                    SecurityFinding(
                        code="hidden_unicode_chars",
                        category="ai-rules",
                        severity="critical",
                        message=(
                            f"Hidden/bidirectional Unicode control character(s) detected "
                            f"({', '.join(bad_chars)}) — potential AI rules backdoor."
                        ),
                        file=rel,
                        line=lineno,
                        remediation="Remove invisible Unicode control characters and inspect the surrounding prompt instructions.",
                    )
                )
            if not is_spec_file and _PIPE_TO_SHELL_RE.search(line):
                findings.append(
                    SecurityFinding(
                        code="unsafe_pipe_to_shell",
                        category="ai-rules",
                        severity="medium",
                        message="Agent rule/skill contains a `curl|sh` or `wget|bash` shell pipe pattern.",
                        file=rel,
                        line=lineno,
                        remediation="Pin an immutable release artifact with checksum verification instead of piping remote scripts directly to a shell.",
                    )
                )
    return findings, len(files)


def _git_tracked_files(cwd: Path) -> list[str]:
    if not (cwd / ".git").exists():
        return []
    try:
        proc = subprocess.run(
            ["git", "ls-files"],
            cwd=cwd,
            capture_output=True,
            text=True,
            timeout=5,
            check=False,
        )
    except (OSError, subprocess.SubprocessError):
        return []
    if proc.returncode != 0:
        return []
    return [line.strip() for line in proc.stdout.splitlines() if line.strip()]


def _gitignore_covers_env(cwd: Path) -> bool:
    gitignore = cwd / ".gitignore"
    if not gitignore.is_file():
        return False
    text = _read_text_safe(gitignore) or ""
    for raw in text.splitlines():
        entry = raw.strip()
        if not entry or entry.startswith("#"):
            continue
        if entry in {".env", "/.env", ".env*", "*.env"}:
            return True
    return False


def _scan_workspace(
    cwd: Path,
    config: ProjectConfig,
    *,
    global_env: Path | None = None,
) -> tuple[list[SecurityFinding], int]:
    findings: list[SecurityFinding] = []
    scanned = 0

    # 1. Unignored .env file
    local_env = cwd / ".env"
    if local_env.is_file():
        scanned += 1
        if not _gitignore_covers_env(cwd):
            findings.append(
                SecurityFinding(
                    code="env_not_gitignored",
                    category="workspace",
                    severity="high",
                    message="`.env` exists in workspace root but is not ignored by `.gitignore`.",
                    file=".env",
                    remediation="Add `.env` to `.gitignore` so local secrets cannot be accidentally committed.",
                )
            )
        if os.name != "nt":
            try:
                mode = local_env.stat().st_mode & 0o777
                if mode & 0o077:
                    findings.append(
                        SecurityFinding(
                            code="permissive_env_permissions",
                            category="workspace",
                            severity="medium",
                            message=f"`.env` has permissive file permissions ({oct(mode)}); expected `0o600`.",
                            file=".env",
                            remediation="Restrict permissions with `chmod 600 .env`.",
                        )
                    )
            except OSError:
                pass
        env_text = _read_text_safe(local_env) or ""
        for lineno, line in enumerate(env_text.splitlines(), start=1):
            if _IGNORE_MARKER in line or line.lstrip().startswith("#"):
                continue
            m = _CONFIG_HTTP_URL_RE.match(line)
            if m:
                url = m.group(1)
                host = url.split("://", 1)[1].split("/", 1)[0].split(":", 1)[0]
                if not _is_localhost(host):
                    safe_url = redact_secrets_in_text(url)
                    findings.append(
                        SecurityFinding(
                            code="insecure_incubator_url",
                            category="workspace",
                            severity="high",
                            message=f"Non-TLS remote Incubator URL (`{safe_url}`) configured in `.env`.",
                            file=".env",
                            line=lineno,
                            remediation="Use `https://` for all non-localhost Incubator endpoints.",
                        )
                    )

    # 2. Global ~/.spechatch/.env permissions (only if explicitly provided)
    if global_env is not None and global_env.is_file() and os.name != "nt":
        scanned += 1
        try:
            mode = global_env.stat().st_mode & 0o777
            if mode & 0o077:
                findings.append(
                    SecurityFinding(
                        code="permissive_env_permissions",
                        category="workspace",
                        severity="medium",
                        message=f"Global env file has permissive permissions ({oct(mode)}); expected `0o600`.",
                        file=str(global_env),
                        remediation=f"Restrict permissions with `chmod 600 {global_env}`.",
                    )
                )
        except OSError:
            pass

    # 3. Git-tracked sensitive files
    for tracked in _git_tracked_files(cwd):
        if _is_sensitive_tracked_path(tracked):
            findings.append(
                SecurityFinding(
                    code="sensitive_file_tracked",
                    category="workspace",
                    severity="critical",
                    message=f"Sensitive file `{tracked}` is tracked in Git.",
                    file=tracked,
                    remediation=f"Untrack `{tracked}` (`git rm --cached {tracked}`), add it to `.gitignore`, and rotate any exposed secrets.",
                )
            )

    # 4. spechatch.project.yml plaintext secrets or non-TLS remote URL
    cfg_path = cwd / "spechatch.project.yml"
    if cfg_path.is_file():
        scanned += 1
        cfg_text = _read_text_safe(cfg_path) or ""
        for lineno, line in enumerate(cfg_text.splitlines(), start=1):
            if _IGNORE_MARKER in line or line.lstrip().startswith("#"):
                continue
            m_secret = _PLAINTEXT_CONFIG_SECRET_RE.match(line)
            if m_secret:
                findings.append(
                    SecurityFinding(
                        code="plaintext_config_secret",
                        category="workspace",
                        severity="high",
                        message="Plaintext secret/token/password value found in `spechatch.project.yml`.",
                        file="spechatch.project.yml",
                        line=lineno,
                        remediation="Store secrets via `spechatch secret set` or `${ENV_VAR}` interpolation instead of literal values.",
                        redacted_preview=mask_secret_value(m_secret.group(1)),
                    )
                )
            m = _CONFIG_HTTP_URL_RE.match(line)
            if m:
                url = m.group(1)
                host = url.split("://", 1)[1].split("/", 1)[0].split(":", 1)[0]
                if not _is_localhost(host):
                    safe_url = redact_secrets_in_text(url)
                    findings.append(
                        SecurityFinding(
                            code="insecure_incubator_url",
                            category="workspace",
                            severity="high",
                            message=f"Non-TLS remote Incubator URL (`{safe_url}`) in `spechatch.project.yml`.",
                            file="spechatch.project.yml",
                            line=lineno,
                            remediation="Use `https://` for all non-localhost Incubator endpoints.",
                        )
                    )

    sb_findings, sb_scanned = _scan_sandbox_configs(cwd)
    findings.extend(sb_findings)
    scanned += sb_scanned

    return findings, scanned


_CORE_SANDBOX_DENY_READ: tuple[str, ...] = (
    ".env",
    ".spechatch/.env",
    "~/.config/spechatch/.env",
    "~/.ssh",
    "~/.aws",
)
_JUNIE_WILDCARD_PATTERNS: frozenset[str] = frozenset({"*", ".*", "^.*$", ".+", "^.+$"})


def _scan_sandbox_configs(cwd: Path) -> tuple[list[SecurityFinding], int]:
    """Audit committed IDE sandbox and ignore files for unsafe or overly permissive settings."""
    findings: list[SecurityFinding] = []
    scanned = 0

    # 1. Claude Code (.claude/settings.json)
    claude_path = cwd / ".claude" / "settings.json"
    if claude_path.is_file():
        scanned += 1
        raw = _read_text_safe(claude_path)
        if raw is not None and raw.strip():
            try:
                data: Any = json.loads(raw)
            except json.JSONDecodeError as exc:
                findings.append(
                    SecurityFinding(
                        code="sandbox_malformed_config",
                        category="workspace",
                        severity="low",
                        message=f"Malformed JSON in `.claude/settings.json`: {exc.msg}.",
                        file=".claude/settings.json",
                        remediation="Fix the JSON syntax or regenerate with `spechatch sandbox compile --target claude-code`.",
                    )
                )
            else:
                if isinstance(data, dict) and isinstance(data.get("sandbox"), dict):
                    sb = data["sandbox"]
                    if sb.get("enabled") is False:
                        findings.append(
                            SecurityFinding(
                                code="sandbox_disabled_claude",
                                category="workspace",
                                severity="high",
                                message="Claude Code sandbox is explicitly disabled (`sandbox.enabled: false`) in `.claude/settings.json`.",
                                file=".claude/settings.json",
                                remediation="Enable sandboxing (`sandbox.enabled: true`) or run `spechatch sandbox compile --target claude-code`.",
                            )
                        )
                    if sb.get("failIfUnavailable") is False:
                        findings.append(
                            SecurityFinding(
                                code="sandbox_fail_open_claude",
                                category="workspace",
                                severity="medium",
                                message="Claude Code sandbox is configured to fail open (`sandbox.failIfUnavailable: false`) in `.claude/settings.json`.",
                                file=".claude/settings.json",
                                remediation="Set `sandbox.failIfUnavailable: true` so commands refuse to run unsandboxed when OS primitives are unavailable.",
                            )
                        )
                    fs_obj = sb.get("filesystem")
                    deny_read = (
                        [str(p).strip() for p in fs_obj.get("denyRead", [])]
                        if isinstance(fs_obj, dict) and isinstance(fs_obj.get("denyRead"), list)
                        else []
                    )
                    missing_denies = [p for p in _CORE_SANDBOX_DENY_READ if p not in deny_read]
                    if missing_denies:
                        findings.append(
                            SecurityFinding(
                                code="sandbox_missing_secret_deny_claude",
                                category="workspace",
                                severity="medium",
                                message=(
                                    "Claude Code `sandbox.filesystem.denyRead` is missing core secret protections: "
                                    + ", ".join(missing_denies)
                                    + "."
                                ),
                                file=".claude/settings.json",
                                remediation="Add the missing paths to `sandbox.deny_read` and run `spechatch sandbox compile --target claude-code`.",
                            )
                        )

    # 2. Cursor (.cursor/sandbox.json)
    cursor_path = cwd / ".cursor" / "sandbox.json"
    if cursor_path.is_file():
        scanned += 1
        raw = _read_text_safe(cursor_path)
        if raw is not None and raw.strip():
            try:
                data = json.loads(raw)
            except json.JSONDecodeError as exc:
                findings.append(
                    SecurityFinding(
                        code="sandbox_malformed_config",
                        category="workspace",
                        severity="low",
                        message=f"Malformed JSON in `.cursor/sandbox.json`: {exc.msg}.",
                        file=".cursor/sandbox.json",
                        remediation="Fix the JSON syntax or regenerate with `spechatch sandbox compile --target cursor`.",
                    )
                )
            else:
                if isinstance(data, dict):
                    if str(data.get("type", "")).strip() == "insecure_none":
                        findings.append(
                            SecurityFinding(
                                code="sandbox_disabled_cursor",
                                category="workspace",
                                severity="high",
                                message='Cursor sandbox is disabled (`type: "insecure_none"`) in `.cursor/sandbox.json`.',
                                file=".cursor/sandbox.json",
                                remediation="Set `type` to `workspace_readwrite` or regenerate with `spechatch sandbox compile --target cursor`.",
                            )
                        )
                    if str(data.get("readBoundary", "")).strip() != "workspace":
                        findings.append(
                            SecurityFinding(
                                code="sandbox_wide_read_boundary_cursor",
                                category="workspace",
                                severity="medium",
                                message="Cursor `.cursor/sandbox.json` does not restrict `readBoundary` to `workspace`.",
                                file=".cursor/sandbox.json",
                                remediation='Set `readBoundary` to `"workspace"` in `.cursor/sandbox.json`.',
                            )
                        )

    # 3. OpenAI Codex CLI (.codex/config.toml)
    codex_path = cwd / ".codex" / "config.toml"
    if codex_path.is_file():
        scanned += 1
        raw = _read_text_safe(codex_path)
        if raw is not None and raw.strip():
            try:
                toml_data: dict[str, Any] = tomllib.loads(raw)
            except tomllib.TOMLDecodeError as exc:
                findings.append(
                    SecurityFinding(
                        code="sandbox_malformed_config",
                        category="workspace",
                        severity="low",
                        message=f"Malformed TOML in `.codex/config.toml`: {exc}.",
                        file=".codex/config.toml",
                        remediation="Fix the TOML syntax or regenerate with `spechatch sandbox compile --target codex`.",
                    )
                )
            else:
                if str(toml_data.get("sandbox_mode", "")).strip() == "danger-full-access":
                    findings.append(
                        SecurityFinding(
                            code="sandbox_disabled_codex",
                            category="workspace",
                            severity="critical",
                            message='OpenAI Codex CLI sandbox is disabled (`sandbox_mode = "danger-full-access"`) in `.codex/config.toml`.',
                            file=".codex/config.toml",
                            remediation='Set `sandbox_mode = "workspace-write"` or regenerate with `spechatch sandbox compile --target codex`.',
                        )
                    )
                ws_write = toml_data.get("sandbox_workspace_write")
                if isinstance(ws_write, dict) and ws_write.get("network_access") is True:
                    findings.append(
                        SecurityFinding(
                            code="sandbox_open_network_codex",
                            category="workspace",
                            severity="medium",
                            message="OpenAI Codex CLI allows unrestricted outbound network (`network_access = true`) in `.codex/config.toml`.",
                            file=".codex/config.toml",
                            remediation="Set `network_access = false` under `[sandbox_workspace_write]` unless outbound network is explicitly required.",
                        )
                    )

    # 4. JetBrains / IntelliJ (.aiignore)
    aiignore_path = cwd / ".aiignore"
    if aiignore_path.is_file():
        scanned += 1
        raw = _read_text_safe(aiignore_path) or ""
        entries = [
            line.strip()
            for line in raw.splitlines()
            if line.strip() and not line.lstrip().startswith("#")
        ]
        covers_env = any(e in (".env", ".env*", ".env.*", "/.env") for e in entries)
        if not covers_env:
            findings.append(
                SecurityFinding(
                    code="sandbox_aiignore_missing_env",
                    category="workspace",
                    severity="medium",
                    message="JetBrains `.aiignore` does not exclude `.env` secret files.",
                    file=".aiignore",
                    remediation="Add `.env` and `.env.*` to `.aiignore` or run `spechatch sandbox compile --target jetbrains`.",
                )
            )

    # 5. JetBrains Junie repo-local allowlist (.junie/allowlist.json)
    junie_path = cwd / ".junie" / "allowlist.json"
    if junie_path.is_file():
        scanned += 1
        raw = _read_text_safe(junie_path)
        if raw is not None and raw.strip():
            try:
                data = json.loads(raw)
            except json.JSONDecodeError as exc:
                findings.append(
                    SecurityFinding(
                        code="sandbox_malformed_config",
                        category="workspace",
                        severity="low",
                        message=f"Malformed JSON in `.junie/allowlist.json`: {exc.msg}.",
                        file=".junie/allowlist.json",
                        remediation="Fix the JSON syntax in `.junie/allowlist.json`.",
                    )
                )
            else:
                if isinstance(data, dict):
                    if str(data.get("defaultBehavior", "")).strip().lower() == "allow":
                        findings.append(
                            SecurityFinding(
                                code="sandbox_junie_default_allow",
                                category="workspace",
                                severity="high",
                                message='JetBrains Junie `.junie/allowlist.json` sets `defaultBehavior: "allow"`, bypassing action prompts.',
                                file=".junie/allowlist.json",
                                remediation='Set `defaultBehavior` to `"ask"` in `.junie/allowlist.json`.',
                            )
                        )
                    rules_obj = data.get("rules")
                    if isinstance(rules_obj, dict):
                        sec_obj = rules_obj.get("readSecretFile")
                        sec_rules = sec_obj.get("rules", []) if isinstance(sec_obj, dict) else []
                        if isinstance(sec_rules, list) and any(
                            isinstance(r, dict)
                            and str(r.get("action", "")).strip().lower() == "allow"
                            for r in sec_rules
                        ):
                            findings.append(
                                SecurityFinding(
                                    code="sandbox_junie_secret_read_allowed",
                                    category="workspace",
                                    severity="high",
                                    message="JetBrains Junie `.junie/allowlist.json` auto-allows reading secret files (`readSecretFile`).",
                                    file=".junie/allowlist.json",
                                    remediation="Remove `allow` entries under `rules.readSecretFile.rules`.",
                                )
                            )
                        exec_obj = rules_obj.get("executables")
                        exec_rules = exec_obj.get("rules", []) if isinstance(exec_obj, dict) else []
                        if isinstance(exec_rules, list) and any(
                            isinstance(r, dict)
                            and str(r.get("action", "")).strip().lower() == "allow"
                            and str(r.get("pattern", "")).strip() in _JUNIE_WILDCARD_PATTERNS
                            for r in exec_rules
                        ):
                            findings.append(
                                SecurityFinding(
                                    code="sandbox_junie_wildcard_executable",
                                    category="workspace",
                                    severity="high",
                                    message="JetBrains Junie `.junie/allowlist.json` contains a wildcard `executables` allow rule.",
                                    file=".junie/allowlist.json",
                                    remediation="Replace wildcard executable patterns with explicit command patterns (e.g. `^\\Qmake test\\E$`).",
                                )
                            )

    return findings, scanned


def _scan_ci_workflows(cwd: Path) -> tuple[list[SecurityFinding], int]:
    findings: list[SecurityFinding] = []
    wf_dir = cwd / ".github" / "workflows"
    if not wf_dir.is_dir():
        return findings, 0
    wf_files = sorted(
        p for p in wf_dir.iterdir() if p.is_file() and p.suffix.lower() in {".yml", ".yaml"}
    )
    for wf in wf_files:
        rel = wf.relative_to(cwd).as_posix()
        text = _read_text_safe(wf)
        if text is None:
            continue
        for lineno, line in enumerate(text.splitlines(), start=1):
            if _IGNORE_MARKER in line:
                continue
            m_action = _UNPINNED_ACTION_RE.match(line)
            if m_action:
                findings.append(
                    SecurityFinding(
                        code="unpinned_github_action",
                        category="ci",
                        severity="medium",
                        message=f"GitHub Action `{m_action.group(1)}` is pinned to a mutable branch ref.",
                        file=rel,
                        line=lineno,
                        remediation="Pin the action to a release tag (e.g. `@v4`) or a full 40-character commit SHA.",
                    )
                )
            if _WRITE_ALL_PERM_RE.match(line):
                findings.append(
                    SecurityFinding(
                        code="overly_broad_ci_permissions",
                        category="ci",
                        severity="high",
                        message="Workflow grants overly broad `permissions: write-all`.",
                        file=rel,
                        line=lineno,
                        remediation="Follow least privilege by declaring only the specific permissions required (e.g. `contents: read`).",
                    )
                )
    return findings, len(wf_files)


def run_security_audit(
    config: ProjectConfig,
    cwd: Path,
    *,
    categories: list[Category] | None = None,
    fail_on: Severity = "high",
    global_env: Path | None = None,
) -> SecurityAuditReport:
    """Run deterministic Layer 1 SDD & AI-Agent security checks across the workspace."""
    active_categories: list[Category] = list(categories) if categories else list(ALL_CATEGORIES)
    findings: list[SecurityFinding] = []
    scanned_files = 0

    if "secrets" in active_categories:
        repo_files = _iter_repo_text_files(cwd)
        scanned_files += len(repo_files)
        findings.extend(_scan_secrets(cwd, repo_files))

    if "ai-rules" in active_categories:
        ai_findings, ai_count = _scan_ai_rules(cwd, config)
        if "secrets" not in active_categories:
            scanned_files += ai_count
        findings.extend(ai_findings)

    if "workspace" in active_categories:
        ws_findings, ws_count = _scan_workspace(cwd, config, global_env=global_env)
        if "secrets" not in active_categories:
            scanned_files += ws_count
        findings.extend(ws_findings)
        specs_for_links, _ = discover_specs(config, cwd)
        for spec in specs_for_links:
            for lnk in spec.links:
                for issue_msg in find_unsafe_link_issues(lnk.url):
                    try:
                        rel_spec = spec.primary_file.resolve().relative_to(cwd.resolve()).as_posix()
                    except ValueError:
                        rel_spec = str(spec.primary_file)
                    findings.append(
                        SecurityFinding(
                            code="unsafe_external_link",
                            category="workspace",
                            severity="high",
                            file=rel_spec,
                            line=1,
                            message=issue_msg,
                            remediation=(
                                "Use clean http:// or https:// tracker URLs without embedded "
                                "credentials or secret query tokens."
                            ),
                        )
                    )

    if "ci" in active_categories:
        ci_findings, ci_count = _scan_ci_workflows(cwd)
        if "secrets" not in active_categories:
            scanned_files += ci_count
        findings.extend(ci_findings)

    summary: dict[str, int] = {"critical": 0, "high": 0, "medium": 0, "low": 0}
    for f in findings:
        summary[f.severity] = summary.get(f.severity, 0) + 1

    threshold = SEVERITY_RANK[fail_on]
    passed = not any(SEVERITY_RANK[f.severity] >= threshold for f in findings)

    return SecurityAuditReport(
        project=config.project,
        passed=passed,
        fail_on=fail_on,
        categories=active_categories,
        scanned_files=scanned_files,
        summary_by_severity=summary,
        findings=findings,
    )
