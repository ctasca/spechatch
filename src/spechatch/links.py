"""External spec linking: Pydantic models, 13-provider URL/shorthand parser, and frontmatter I/O.

100% offline-first with zero external API calls. Supports:
  - Issue & Code Trackers: jira, github (issues, PRs, Projects), gitlab, linear,
    azure-devops, shortcut, bitbucket, youtrack
  - Docs, Design & Ops: confluence, notion, figma, sentry, pagerduty
  - Extensible Fallback: custom (any valid http:// or https:// URL)
"""

from __future__ import annotations

import re
from pathlib import Path
from typing import TYPE_CHECKING, Any, Literal
from urllib.parse import parse_qsl, urlparse

import yaml
from pydantic import BaseModel, ConfigDict, field_validator

if TYPE_CHECKING:
    from spechatch.config import TrackerConfig
    from spechatch.specs import SpecRecord

LinkProvider = Literal[
    "jira",
    "github",
    "gitlab",
    "linear",
    "azure-devops",
    "shortcut",
    "bitbucket",
    "youtrack",
    "confluence",
    "notion",
    "figma",
    "sentry",
    "pagerduty",
    "custom",
]

LinkKind = Literal[
    "issue",
    "pr",
    "mr",
    "project",
    "doc",
    "design",
    "incident",
    "custom",
]

LinkRelation = Literal[
    "implements",
    "tracks",
    "fixes",
    "blocks",
    "references",
]

VALID_LINK_PROVIDERS: frozenset[str] = frozenset(
    {
        "jira",
        "github",
        "gitlab",
        "linear",
        "azure-devops",
        "shortcut",
        "bitbucket",
        "youtrack",
        "confluence",
        "notion",
        "figma",
        "sentry",
        "pagerduty",
        "custom",
    }
)

VALID_LINK_KINDS: frozenset[str] = frozenset(
    {"issue", "pr", "mr", "project", "doc", "design", "incident", "custom"}
)

VALID_LINK_RELATIONS: frozenset[str] = frozenset(
    {"implements", "tracks", "fixes", "blocks", "references"}
)

_SENSITIVE_QUERY_KEYS: frozenset[str] = frozenset(
    {
        "token",
        "access_token",
        "api_key",
        "apikey",
        "key",
        "secret",
        "password",
        "passwd",
        "auth",
        "authorization",
        "bearer",
        "jwt",
        "private_token",
        "session",
        "sid",
    }
)

_DEFAULT_TRACKER_PATTERNS: dict[str, str] = {
    "jira": r"^[A-Z][A-Z0-9_]+-\d+$",
    "linear": r"^[A-Z][A-Z0-9]+-\d+$",
    "youtrack": r"^[A-Z][A-Z0-9_]+-\d+$",
    "github": r"^#?\d+$",
    "gitlab": r"^[#!]\d+$",
    "azure-devops": r"^(?:AB#)?\d+$",
    "shortcut": r"^(?:sc-)?\d+$",
    "bitbucket": r"^#?\d+$",
}

_DEFAULT_PROVIDER_KIND: dict[str, LinkKind] = {
    "jira": "issue",
    "github": "issue",
    "gitlab": "issue",
    "linear": "issue",
    "azure-devops": "issue",
    "shortcut": "issue",
    "bitbucket": "issue",
    "youtrack": "issue",
    "confluence": "doc",
    "notion": "doc",
    "figma": "design",
    "sentry": "incident",
    "pagerduty": "incident",
    "custom": "custom",
}

_FRONTMATTER_BLOCK_RE = re.compile(r"\A---\s*\r?\n(.*?)\r?\n---\s*(?:\r?\n|\Z)", re.DOTALL)


class LinkError(Exception):
    """Raised when an external link URL or tracker shorthand cannot be parsed."""


class ExternalLink(BaseModel):
    """Validated external tracker/doc/PR link stored in spec frontmatter `links:`."""

    model_config = ConfigDict(extra="forbid")

    provider: LinkProvider = "custom"
    kind: LinkKind = "custom"
    ref: str
    url: str
    title: str | None = None
    relation: LinkRelation = "tracks"

    @field_validator("ref", "url", mode="before")
    @classmethod
    def _strip_required(cls, v: Any) -> str:
        if v is None or isinstance(v, (dict, list, bool)):
            raise ValueError("must be a non-empty string")
        cleaned = str(v).strip()
        if not cleaned:
            raise ValueError("must be a non-empty string")
        return cleaned

    @field_validator("title", mode="before")
    @classmethod
    def _strip_optional(cls, v: Any) -> str | None:
        if v is None:
            return None
        if isinstance(v, (dict, list, bool)):
            raise ValueError("must be a string")
        cleaned = str(v).strip()
        return cleaned or None

    @field_validator("url")
    @classmethod
    def _validate_http_url(cls, v: str) -> str:
        parsed = urlparse(v)
        if parsed.scheme.lower() not in {"http", "https"} or not parsed.netloc:
            raise ValueError(
                f"Invalid link URL '{v}': only http:// and https:// URLs with a host are allowed."
            )
        return v

    def to_frontmatter_dict(self) -> dict[str, Any]:
        """Serialize cleanly for YAML frontmatter (omitting None title)."""
        data: dict[str, Any] = {
            "provider": self.provider,
            "kind": self.kind,
            "ref": self.ref,
            "url": self.url,
        }
        if self.title:
            data["title"] = self.title
        data["relation"] = self.relation
        return data

    def markdown_link(self) -> str:
        """Return a clickable Markdown link `[ref](url)`."""
        return f"[{self.ref}]({self.url})"


def normalize_link_url(url: str) -> str:
    """Normalize a link URL for idempotent deduplication."""
    cleaned = url.strip()
    if cleaned.endswith("/") and len(cleaned) > len("https://a/"):
        cleaned = cleaned.rstrip("/")
    return cleaned


def find_unsafe_link_issues(url: str) -> list[str]:
    """Return security/safety issues for a link URL (invalid scheme, credentials, query tokens)."""
    issues: list[str] = []
    parsed = urlparse(url.strip())
    scheme = parsed.scheme.lower()
    if scheme not in {"http", "https"} or not parsed.netloc:
        issues.append(f"Unsafe or invalid URL scheme in link '{url}' (only http/https allowed).")
        return issues

    if parsed.username or parsed.password:
        issues.append(
            f"Embedded credentials detected in link URL '{parsed.scheme}://{parsed.hostname}...'."
        )

    if parsed.query:
        for key, val in parse_qsl(parsed.query, keep_blank_values=True):
            low = key.strip().lower()
            if low in _SENSITIVE_QUERY_KEYS and val.strip():
                issues.append(
                    f"Sensitive query parameter '{key}' detected in link URL "
                    f"'{parsed.scheme}://{parsed.netloc}{parsed.path}'."
                )
    return issues


def _infer_provider_and_ref_from_url(
    url: str,
    trackers: dict[str, TrackerConfig] | None = None,
) -> tuple[LinkProvider, LinkKind, str]:
    parsed = urlparse(url)
    host = (parsed.hostname or "").lower()
    path = parsed.path or ""

    # 1. Check configured self-hosted tracker base_url prefixes first
    if trackers:
        for t_name, t_cfg in trackers.items():
            if "{ref}" not in t_cfg.base_url:
                continue
            prefix, suffix = t_cfg.base_url.split("{ref}", 1)
            if url.startswith(prefix) and (not suffix or url.endswith(suffix)):
                extracted = url[len(prefix) : len(url) - len(suffix) if suffix else len(url)]
                extracted = extracted.split("?", 1)[0].split("#", 1)[0].strip("/")
                if extracted:
                    prov: LinkProvider = (
                        t_name if t_name in VALID_LINK_PROVIDERS else "custom"  # type: ignore[assignment]
                    )
                    kind: LinkKind = _DEFAULT_PROVIDER_KIND.get(prov, "custom")
                    return prov, kind, extracted

    # 2. GitHub (issues, PRs, Projects v2 & classic)
    if host in {"github.com", "www.github.com"}:
        m_issue = re.match(r"^/[^/]+/[^/]+/issues/(\d+)", path)
        if m_issue:
            return "github", "issue", f"#{m_issue.group(1)}"
        m_pr = re.match(r"^/[^/]+/[^/]+/pull/(\d+)", path)
        if m_pr:
            return "github", "pr", f"#{m_pr.group(1)}"
        m_proj = re.match(r"^/(?:orgs/[^/]+|users/[^/]+|[^/]+/[^/]+)/projects/(\d+)", path)
        if m_proj:
            return "github", "project", f"project#{m_proj.group(1)}"
        slug = path.strip("/").split("/")[-1] or host
        return "github", "custom", slug

    # 3. GitLab (issues & merge requests)
    if (
        host in {"gitlab.com", "www.gitlab.com"}
        or "/-/issues/" in path
        or "/-/merge_requests/" in path
    ):
        m_gl_issue = re.search(r"/-/issues/(\d+)", path)
        if m_gl_issue:
            return "gitlab", "issue", f"#{m_gl_issue.group(1)}"
        m_gl_mr = re.search(r"/-/merge_requests/(\d+)", path)
        if m_gl_mr:
            return "gitlab", "mr", f"!{m_gl_mr.group(1)}"

    # 4. Atlassian Jira & Confluence
    if host.endswith(".atlassian.net"):
        if path.startswith("/wiki"):
            m_conf = re.search(r"/pages/(\d+)", path)
            ref = (
                f"page-{m_conf.group(1)}" if m_conf else (path.strip("/").split("/")[-1] or "wiki")
            )
            return "confluence", "doc", ref
        m_jira = re.search(r"/browse/([A-Za-z][A-Za-z0-9_]+-\d+)", path)
        if m_jira:
            return "jira", "issue", m_jira.group(1).upper()
        m_jira_q = re.search(
            r"(?:selectedIssue|issueKey)=([A-Za-z][A-Za-z0-9_]+-\d+)", parsed.query
        )
        if m_jira_q:
            return "jira", "issue", m_jira_q.group(1).upper()

    # Self-hosted Jira (/browse/KEY-123)
    m_self_jira = re.search(r"/browse/([A-Z][A-Z0-9_]+-\d+)$", path)
    if m_self_jira:
        return "jira", "issue", m_self_jira.group(1)

    # 5. Linear
    if host in {"linear.app", "www.linear.app"}:
        m_lin = re.search(r"/issue/([A-Za-z][A-Za-z0-9]+-\d+)", path)
        if m_lin:
            return "linear", "issue", m_lin.group(1).upper()

    # 6. Azure DevOps (work items & PRs)
    if host in {"dev.azure.com"} or host.endswith(".visualstudio.com"):
        m_az_wi = re.search(r"/_workitems/edit/(\d+)", path)
        if m_az_wi:
            return "azure-devops", "issue", f"AB#{m_az_wi.group(1)}"
        m_az_pr = re.search(r"/pullrequest/(\d+)", path)
        if m_az_pr:
            return "azure-devops", "pr", f"PR#{m_az_pr.group(1)}"

    # 7. Shortcut
    if host in {"app.shortcut.com", "shortcut.com"}:
        m_sc = re.search(r"/story/(\d+)", path)
        if m_sc:
            return "shortcut", "issue", f"sc-{m_sc.group(1)}"

    # 8. Bitbucket (issues & PRs)
    if host in {"bitbucket.org", "www.bitbucket.org"}:
        m_bb_issue = re.search(r"/issues/(\d+)", path)
        if m_bb_issue:
            return "bitbucket", "issue", f"#{m_bb_issue.group(1)}"
        m_bb_pr = re.search(r"/pull-requests/(\d+)", path)
        if m_bb_pr:
            return "bitbucket", "pr", f"#{m_bb_pr.group(1)}"

    # 9. YouTrack
    if host.endswith(".youtrack.cloud") or "/issue/" in path:
        m_yt = re.search(r"/issue/([A-Za-z][A-Za-z0-9_]+-\d+)", path)
        if m_yt and (host.endswith(".youtrack.cloud") or "youtrack" in host):
            return "youtrack", "issue", m_yt.group(1).upper()

    # 10. Notion
    if host in {"notion.so", "www.notion.so"} or host.endswith(".notion.site"):
        tail = path.strip("/").split("/")[-1] or "notion"
        return "notion", "doc", tail[:40]

    # 11. Figma
    if host in {"figma.com", "www.figma.com"}:
        parts = [p for p in path.strip("/").split("/") if p]
        ref = parts[1] if len(parts) >= 2 else (parts[0] if parts else "figma")
        return "figma", "design", ref[:40]

    # 12. Sentry
    if host == "sentry.io" or host.endswith(".sentry.io"):
        m_sentry = re.search(r"/issues/(\d+)", path)
        ref = f"SENTRY-{m_sentry.group(1)}" if m_sentry else "sentry"
        return "sentry", "incident", ref

    # 13. PagerDuty
    if host.endswith(".pagerduty.com") or host == "pagerduty.com":
        m_pd = re.search(r"/incidents/([A-Za-z0-9]+)", path)
        ref = m_pd.group(1) if m_pd else "pagerduty"
        return "pagerduty", "incident", ref

    # 14. Custom fallback
    tail = path.strip("/").split("/")[-1] if path.strip("/") else host
    return "custom", "custom", (tail or host)[:60]


def parse_external_link(
    raw_url_or_ref: str,
    *,
    trackers: dict[str, TrackerConfig] | None = None,
    provider: str | None = None,
    kind: str | None = None,
    relation: str | None = None,
    title: str | None = None,
) -> ExternalLink:
    """Parse a full URL or configured tracker shorthand into a validated `ExternalLink`."""
    cleaned = raw_url_or_ref.strip()
    if not cleaned:
        raise LinkError("Link URL or tracker ref must be non-empty.")

    if provider is not None and provider not in VALID_LINK_PROVIDERS:
        raise LinkError(
            f"Unsupported provider '{provider}'. Valid: {', '.join(sorted(VALID_LINK_PROVIDERS))}."
        )
    if kind is not None and kind not in VALID_LINK_KINDS:
        raise LinkError(f"Unsupported kind '{kind}'. Valid: {', '.join(sorted(VALID_LINK_KINDS))}.")
    resolved_relation: LinkRelation = "tracks"
    if relation is not None:
        if relation not in VALID_LINK_RELATIONS:
            raise LinkError(
                f"Unsupported relation '{relation}'. "
                f"Valid: {', '.join(sorted(VALID_LINK_RELATIONS))}."
            )
        resolved_relation = relation  # type: ignore[assignment]

    parsed_raw = urlparse(cleaned)
    has_scheme = (
        bool(parsed_raw.scheme)
        and "://" in cleaned
        or cleaned.lower().startswith(("javascript:", "data:", "file:", "ftp:"))
    )
    if has_scheme:
        issues = find_unsafe_link_issues(cleaned)
        if issues:
            raise LinkError(issues[0])
        inferred_prov, inferred_kind, inferred_ref = _infer_provider_and_ref_from_url(
            cleaned, trackers=trackers
        )
        return ExternalLink(
            provider=provider or inferred_prov,  # type: ignore[arg-type]
            kind=kind or inferred_kind,  # type: ignore[arg-type]
            ref=inferred_ref,
            url=cleaned,
            title=title,
            relation=resolved_relation,
        )

    # Shorthand expansion via configured `trackers:`
    tracker_map = trackers or {}
    if not tracker_map:
        raise LinkError(
            f"Cannot expand shorthand '{cleaned}': no trackers configured in spechatch.project.yml. "
            "Configure one with `spechatch config set trackers.jira.base_url "
            '"https://your-org.atlassian.net/browse/{ref}"` or pass a full https:// URL.'
        )

    candidates: list[tuple[str, TrackerConfig]] = []
    if provider is not None:
        if provider not in tracker_map:
            raise LinkError(
                f"Tracker '{provider}' is not configured in spechatch.project.yml. "
                f"Configure `trackers.{provider}.base_url` or pass a full https:// URL."
            )
        candidates = [(provider, tracker_map[provider])]
    else:
        for t_name, t_cfg in tracker_map.items():
            pattern = t_cfg.ref_pattern or _DEFAULT_TRACKER_PATTERNS.get(t_name)
            if pattern is None or re.match(pattern, cleaned):
                candidates.append((t_name, t_cfg))
        if not candidates and len(tracker_map) == 1:
            only_name, only_cfg = next(iter(tracker_map.items()))
            candidates = [(only_name, only_cfg)]

    if not candidates:
        raise LinkError(
            f"Shorthand '{cleaned}' did not match any configured tracker pattern "
            f"({', '.join(sorted(tracker_map))}). Pass --provider <name> or a full https:// URL."
        )
    if len(candidates) > 1:
        names = ", ".join(sorted(name for name, _ in candidates))
        raise LinkError(
            f"Shorthand '{cleaned}' matches multiple configured trackers ({names}). "
            "Pass --provider <name> to disambiguate."
        )

    matched_name, matched_cfg = candidates[0]
    ref_for_url = (
        cleaned.lstrip("#!") if matched_name in {"github", "gitlab", "bitbucket"} else cleaned
    )
    expanded_url = matched_cfg.base_url.replace("{ref}", ref_for_url)
    issues = find_unsafe_link_issues(expanded_url)
    if issues:
        raise LinkError(issues[0])

    resolved_prov: LinkProvider = (
        provider  # type: ignore[assignment]
        if provider is not None
        else (matched_name if matched_name in VALID_LINK_PROVIDERS else "custom")  # type: ignore[assignment]
    )
    resolved_kind: LinkKind = (
        kind  # type: ignore[assignment]
        if kind is not None
        else _DEFAULT_PROVIDER_KIND.get(resolved_prov, "custom")
    )
    return ExternalLink(
        provider=resolved_prov,
        kind=resolved_kind,
        ref=cleaned,
        url=expanded_url,
        title=title,
        relation=resolved_relation,
    )


def _read_spec_frontmatter_and_body(primary_file: Path) -> tuple[dict[str, Any], str]:
    text = primary_file.read_text(encoding="utf-8")
    m = _FRONTMATTER_BLOCK_RE.match(text)
    if not m:
        raise LinkError(f"Spec file has no YAML frontmatter: {primary_file}")
    loaded = yaml.safe_load(m.group(1))
    if not isinstance(loaded, dict):
        raise LinkError(f"Spec frontmatter is not a YAML mapping: {primary_file}")
    body = text[m.end() :]
    return loaded, body


def _write_spec_frontmatter_and_body(primary_file: Path, fm: dict[str, Any], body: str) -> None:
    rendered_fm = yaml.safe_dump(fm, sort_keys=False, allow_unicode=True).rstrip("\n")
    content = f"---\n{rendered_fm}\n---\n{body}"
    primary_file.write_text(content, encoding="utf-8")


def add_link_to_spec_file(
    primary_file: Path,
    link: ExternalLink,
) -> tuple[bool, ExternalLink]:
    """Idempotently add or update `link` in `primary_file`'s YAML frontmatter `links:`.

    Returns `(changed, resulting_link)`.
    """
    fm, body = _read_spec_frontmatter_and_body(primary_file)
    raw_links = fm.get("links") or []
    if not isinstance(raw_links, list):
        raise LinkError(f"Invalid 'links:' frontmatter in {primary_file}: expected a list.")

    norm_target = normalize_link_url(link.url)
    existing_links: list[ExternalLink] = [ExternalLink.model_validate(item) for item in raw_links]
    updated = False
    for idx, existing in enumerate(existing_links):
        if normalize_link_url(existing.url) == norm_target:
            new_title = link.title if link.title is not None else existing.title
            new_rel = link.relation if link.relation != "tracks" else existing.relation
            merged = existing.model_copy(update={"title": new_title, "relation": new_rel})
            if merged != existing:
                existing_links[idx] = merged
                updated = True
                fm["links"] = [item.to_frontmatter_dict() for item in existing_links]
                _write_spec_frontmatter_and_body(primary_file, fm, body)
            return updated, merged

    existing_links.append(link)
    fm["links"] = [item.to_frontmatter_dict() for item in existing_links]
    _write_spec_frontmatter_and_body(primary_file, fm, body)
    return True, link


def remove_link_from_spec_file(
    primary_file: Path,
    ref_or_url: str,
) -> list[ExternalLink]:
    """Remove any links matching `ref_or_url` (by ref or normalized URL) from `primary_file`."""
    fm, body = _read_spec_frontmatter_and_body(primary_file)
    raw_links = fm.get("links") or []
    if not isinstance(raw_links, list) or not raw_links:
        return []

    target_raw = ref_or_url.strip()
    target_norm_url = normalize_link_url(target_raw)
    target_lower = target_raw.lower()

    kept: list[ExternalLink] = []
    removed: list[ExternalLink] = []
    for item in raw_links:
        link = ExternalLink.model_validate(item)
        if link.ref.lower() == target_lower or normalize_link_url(link.url) == target_norm_url:
            removed.append(link)
        else:
            kept.append(link)

    if removed:
        if kept:
            fm["links"] = [item.to_frontmatter_dict() for item in kept]
        else:
            fm.pop("links", None)
        _write_spec_frontmatter_and_body(primary_file, fm, body)
    return removed


def query_local_links(
    specs: list[SpecRecord],
    *,
    spec_id: str | None = None,
    provider: str | None = None,
    kind: str | None = None,
    ref: str | None = None,
) -> list[tuple[SpecRecord, ExternalLink]]:
    """Query links across discovered local specs with optional filtering / reverse lookup."""
    results: list[tuple[SpecRecord, ExternalLink]] = []
    ref_lower = ref.strip().lower() if ref else None
    for spec in specs:
        if spec_id is not None and spec.id != spec_id:
            continue
        for link in spec.links:
            if provider is not None and link.provider != provider:
                continue
            if kind is not None and link.kind != kind:
                continue
            if ref_lower is not None and (
                link.ref.lower() != ref_lower and ref_lower not in link.url.lower()
            ):
                continue
            results.append((spec, link))
    return results
