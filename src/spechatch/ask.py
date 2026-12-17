"""Deterministic documentation Q&A engine for `spechatch ask`."""

from __future__ import annotations

import json
import math
import re
import time
import urllib.error
import urllib.request
from collections import Counter
from collections.abc import Callable
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, Field

DEFAULT_SITE_URL = "https://spechatch.dev"
DEFAULT_LOCALE = "en-US"
DEFAULT_CACHE_TTL_SECONDS = 6 * 60 * 60  # 6 hours

SITE_LOCALE_PREFIXES: dict[str, str] = {
    "en": "",
    "it": "it",
    "es": "es",
    "fr": "fr",
}

_STOPWORDS: frozenset[str] = frozenset(
    {
        "a",
        "an",
        "and",
        "are",
        "as",
        "at",
        "be",
        "by",
        "can",
        "come",
        "como",
        "comment",
        "con",
        "da",
        "de",
        "del",
        "della",
        "des",
        "di",
        "do",
        "does",
        "du",
        "el",
        "en",
        "es",
        "est",
        "et",
        "for",
        "from",
        "how",
        "i",
        "il",
        "in",
        "is",
        "it",
        "la",
        "le",
        "les",
        "lo",
        "me",
        "my",
        "of",
        "on",
        "or",
        "para",
        "per",
        "por",
        "pour",
        "que",
        "se",
        "si",
        "su",
        "the",
        "this",
        "to",
        "un",
        "una",
        "une",
        "use",
        "what",
        "when",
        "where",
        "which",
        "with",
        "you",
    }
)

_LOW_SIGNAL_TERMS: frozenset[str] = frozenset(
    {
        "available",
        "comando",
        "comandi",
        "comandos",
        "command",
        "commande",
        "commandes",
        "commands",
        "disponibili",
        "disponible",
        "disponibles",
        "flag",
        "flags",
        "option",
        "options",
        "opzione",
        "opzioni",
        "opcion",
        "opciones",
        "spechatch",
    }
)

_TOKEN_RE = re.compile(r"--?[a-z0-9][a-z0-9_-]*|[a-z0-9][a-z0-9_.-]*")


class GuideSection(BaseModel):
    """Single searchable section inside a published guide."""

    heading: str
    level: int = 2
    anchor: str = ""
    url: str
    content: str


class GuideEntry(BaseModel):
    """Single published documentation guide."""

    slug: str
    title: str
    url: str
    summary: str = ""
    sections: list[GuideSection] = Field(default_factory=list)


class GuidesIndexPayload(BaseModel):
    """Schema v1 payload served at https://spechatch.dev[/<lang>]/guides/index.json."""

    schema_version: int = 1
    locale: str = "en"
    site: str = DEFAULT_SITE_URL
    generated_at: str = ""
    locales: dict[str, str] = Field(default_factory=dict)
    guide_count: int = 0
    section_count: int = 0
    guides: list[GuideEntry] = Field(default_factory=list)


class AskMatch(BaseModel):
    """Ranked documentation match returned by `spechatch ask`."""

    rank: int
    score: float
    guide_slug: str
    guide_title: str
    heading: str
    url: str
    excerpt: str


class AskResult(BaseModel):
    """Structured output contract for `spechatch ask`."""

    query: str
    requested_locale: str
    resolved_locale: str
    locale_fallback: bool
    source: Literal["remote", "cache", "offline-manpage"]
    index_url: str
    results: list[AskMatch] = Field(default_factory=list)


def default_cache_dir() -> Path:
    """Return the user-local cache directory for guides index payloads."""
    return Path.home() / ".cache" / "spechatch"


def resolve_site_locale(
    requested_locale: str | None,
    *,
    site_url: str = DEFAULT_SITE_URL,
) -> tuple[str, str, bool, str]:
    """Resolve a BCP 47 or short locale to `(requested, resolved_lang, fallback, index_url)`."""
    req = (requested_locale or DEFAULT_LOCALE).strip() or DEFAULT_LOCALE
    primary = req.lower().replace("_", "-").split("-", maxsplit=1)[0]
    base = site_url.rstrip("/")

    if primary in SITE_LOCALE_PREFIXES:
        prefix = SITE_LOCALE_PREFIXES[primary]
        url = f"{base}/{prefix}/guides/index.json" if prefix else f"{base}/guides/index.json"
        return req, primary, False, url

    return req, "en", True, f"{base}/guides/index.json"


def _read_cached_index(
    cache_path: Path,
) -> tuple[GuidesIndexPayload, str | None, float] | None:
    """Read a cached index file plus metadata if valid."""
    if not cache_path.is_file():
        return None
    try:
        raw = json.loads(cache_path.read_text(encoding="utf-8"))
        if not isinstance(raw, dict):
            return None
        payload_data = raw.get("payload")
        fetched_at = float(raw.get("fetched_at", 0.0))
        etag = raw.get("etag")
        payload = GuidesIndexPayload.model_validate(payload_data)
        return payload, (str(etag) if etag else None), fetched_at
    except Exception:
        return None


def _write_cached_index(
    cache_path: Path,
    payload: GuidesIndexPayload,
    *,
    etag: str | None,
    fetched_at: float,
) -> None:
    """Persist fetched guides index payload and cache metadata."""
    try:
        cache_path.parent.mkdir(parents=True, exist_ok=True)
        envelope = {
            "fetched_at": fetched_at,
            "etag": etag,
            "payload": payload.model_dump(mode="json"),
        }
        cache_path.write_text(json.dumps(envelope), encoding="utf-8")
    except OSError:
        # Cache writes are best-effort (e.g. read-only home dirs in CI/containers)
        return


def _default_http_get(
    url: str,
    *,
    headers: dict[str, str],
    timeout: float,
) -> tuple[int, dict[str, str], bytes]:
    """Perform a standard library HTTP GET returning `(status, lowercased_headers, body)`."""
    req = urllib.request.Request(url, headers=headers, method="GET")
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:  # noqa: S310
            status = int(getattr(resp, "status", 200))
            resp_headers = {k.lower(): v for k, v in resp.headers.items()}
            return status, resp_headers, resp.read()
    except urllib.error.HTTPError as exc:
        resp_headers = {k.lower(): v for k, v in exc.headers.items()} if exc.headers else {}
        return int(exc.code), resp_headers, b""


def _slugify_heading(text: str) -> str:
    clean = re.sub(r"`([^`]+)`", r"\1", text)
    clean = re.sub(r"\[([^\]]+)\]\([^)]+\)", r"\1", clean)
    clean = clean.lower().strip()
    clean = re.sub(r"[^a-z0-9\s-]", "", clean)
    clean = re.sub(r"\s+", "-", clean)
    clean = re.sub(r"-+", "-", clean).strip("-")
    return clean or "section"


def build_offline_manpage_index(
    markdown: str,
    *,
    site_url: str = DEFAULT_SITE_URL,
) -> GuidesIndexPayload:
    """Parse built-in `spechatch man --markdown` into a searchable `GuidesIndexPayload`."""
    base = site_url.rstrip("/")
    guide_url = f"{base}/guides/cli-reference/"
    sections: list[GuideSection] = []
    seen_slugs: dict[str, int] = {}

    current_heading = "Complete CLI Reference"
    current_level = 1
    current_anchor = ""
    buf: list[str] = []
    in_fence = False

    def _flush() -> None:
        raw_text = "\n".join(buf).strip()
        if not raw_text:
            return
        lines = [line.strip() for line in raw_text.splitlines() if line.strip()]
        content = "\n".join(lines)
        if not content:
            return
        url = f"{guide_url}{current_anchor}" if current_anchor else guide_url
        sections.append(
            GuideSection(
                heading=current_heading,
                level=current_level,
                anchor=current_anchor,
                url=url,
                content=content,
            )
        )

    for line in markdown.splitlines():
        if line.lstrip().startswith("```"):
            in_fence = not in_fence
            continue
        if not in_fence:
            match = re.match(r"^(#{2,3})\s+(.+?)\s*$", line)
            if match:
                _flush()
                current_level = len(match.group(1))
                current_heading = re.sub(r"`([^`]+)`", r"\1", match.group(2)).strip()
                base_slug = _slugify_heading(current_heading)
                count = seen_slugs.get(base_slug, 0)
                seen_slugs[base_slug] = count + 1
                slug = base_slug if count == 0 else f"{base_slug}-{count}"
                current_anchor = f"#{slug}"
                buf = []
                continue
        buf.append(line)

    _flush()

    guide = GuideEntry(
        slug="cli-reference",
        title="Complete CLI Reference (Offline)",
        url=guide_url,
        summary="Built-in offline CLI reference generated from spechatch man.",
        sections=sections,
    )
    return GuidesIndexPayload(
        schema_version=1,
        locale="en",
        site=base,
        generated_at="",
        guide_count=1,
        section_count=len(sections),
        guides=[guide],
    )


def _load_builtin_manpage_markdown() -> str:
    """Lazy-load live CLI reference Markdown without circular import at module load."""
    from spechatch.cli import build_parser
    from spechatch.manpage import render_markdown_reference

    return render_markdown_reference(build_parser())


def load_guides_index(
    *,
    resolved_locale: str,
    index_url: str,
    site_url: str = DEFAULT_SITE_URL,
    cache_dir: Path | None = None,
    cache_ttl_seconds: int = DEFAULT_CACHE_TTL_SECONDS,
    offline: bool = False,
    no_cache: bool = False,
    timeout: float = 15.0,
    http_get: Callable[..., tuple[int, dict[str, str], bytes]] | None = None,
    offline_markdown_loader: Callable[[], str] | None = None,
    now_fn: Callable[[], float] | None = None,
) -> tuple[GuidesIndexPayload, Literal["remote", "cache", "offline-manpage"]]:
    """Load the guides index from cache, remote `spechatch.dev`, or offline manpage fallback."""
    now = (now_fn or time.time)()
    target_cache_dir = cache_dir or default_cache_dir()
    cache_path = target_cache_dir / f"guides-index-{resolved_locale}.json"
    cached = _read_cached_index(cache_path)

    if offline:
        if cached is not None and not no_cache:
            return cached[0], "cache"
        md = (offline_markdown_loader or _load_builtin_manpage_markdown)()
        return build_offline_manpage_index(md, site_url=site_url), "offline-manpage"

    if cached is not None and not no_cache:
        cached_payload, _cached_etag, fetched_at = cached
        if (now - fetched_at) < cache_ttl_seconds:
            return cached_payload, "cache"

    headers = {
        "Accept": "application/json",
        "User-Agent": "spechatch-cli/ask",
    }
    if cached is not None and cached[1] and not no_cache:
        headers["If-None-Match"] = cached[1]

    fetcher = http_get or _default_http_get
    try:
        status, resp_headers, body = fetcher(index_url, headers=headers, timeout=timeout)
        if status == 304 and cached is not None:
            _write_cached_index(cache_path, cached[0], etag=cached[1], fetched_at=now)
            return cached[0], "cache"
        if status == 200 and body:
            payload = GuidesIndexPayload.model_validate_json(body)
            _write_cached_index(
                cache_path,
                payload,
                etag=resp_headers.get("etag"),
                fetched_at=now,
            )
            return payload, "remote"
    except Exception:
        pass

    # Network failed or returned non-200: degrade gracefully to stale cache or built-in manpage
    if cached is not None:
        return cached[0], "cache"

    md = (offline_markdown_loader or _load_builtin_manpage_markdown)()
    return build_offline_manpage_index(md, site_url=site_url), "offline-manpage"


def _tokenize(text: str) -> list[str]:
    """Extract normalized lowercase tokens preserving CLI flags and dotted keys."""
    tokens = _TOKEN_RE.findall(text.lower())
    expanded: list[str] = []
    for tok in tokens:
        expanded.append(tok)
        # Also index bare flag word (`--dry-run` -> `dry`, `run`) and dotted segments
        if tok.startswith("-"):
            stripped = tok.lstrip("-")
            if stripped:
                expanded.append(stripped)
        if "." in tok or "-" in tok:
            for part in re.split(r"[.-]+", tok):
                if len(part) >= 2:
                    expanded.append(part)
    return expanded


def _query_terms(query: str) -> list[str]:
    raw = _tokenize(query)
    filtered = [t for t in raw if t not in _STOPWORDS and len(t) >= 2]
    high_signal = [t for t in filtered if t not in _LOW_SIGNAL_TERMS]
    return high_signal or filtered or [t for t in raw if len(t) >= 1]


def _build_excerpt(content: str, terms: list[str], *, max_chars: int = 360) -> str:
    """Extract a clean, readable excerpt centered around the best matching lines."""
    lines = [
        line.strip() for line in content.splitlines() if line.strip() and line.strip() != "---"
    ]
    if not lines:
        return ""

    term_set = set(terms)
    best_idx = 0
    best_hits = -1
    for idx, line in enumerate(lines):
        low = line.lower()
        hits = sum(1 for t in term_set if t in low)
        if hits > best_hits:
            best_hits = hits
            best_idx = idx

    picked: list[str] = []
    total_len = 0
    for line in lines[best_idx:]:
        if picked and total_len + len(line) + 1 > max_chars:
            break
        picked.append(line)
        total_len += len(line) + 1
        if total_len >= max_chars:
            break

    excerpt = " ".join(picked)
    if len(excerpt) > max_chars:
        excerpt = excerpt[: max_chars - 1].rstrip() + "…"
    return excerpt


def search_guides_index(
    payload: GuidesIndexPayload,
    query: str,
    *,
    limit: int = 5,
) -> list[AskMatch]:
    """Deterministically rank guide sections using IDF-weighted BM25 + phrase boosts."""
    terms = _query_terms(query)
    if not terms:
        return []

    flat_docs: list[tuple[GuideEntry, GuideSection, Counter[str], Counter[str], Counter[str]]] = []
    doc_freq: Counter[str] = Counter()

    for guide in payload.guides:
        title_counts = Counter(_tokenize(guide.title))
        for section in guide.sections:
            heading_counts = Counter(_tokenize(section.heading))
            body_counts = Counter(_tokenize(section.content))
            combined_keys = set(title_counts) | set(heading_counts) | set(body_counts)
            for term in set(terms):
                if term in combined_keys:
                    doc_freq[term] += 1
            flat_docs.append((guide, section, title_counts, heading_counts, body_counts))

    total_docs = len(flat_docs)
    if total_docs == 0:
        return []

    avg_body_len = (sum(sum(body.values()) for _, _, _, _, body in flat_docs) / total_docs) or 1.0
    k1 = 1.5
    b = 0.75
    norm_query = " ".join(query.lower().split())

    scored: list[tuple[float, GuideEntry, GuideSection]] = []
    unique_terms = list(dict.fromkeys(terms))

    for guide, section, title_counts, heading_counts, body_counts in flat_docs:
        score = 0.0
        body_len = sum(body_counts.values()) or 1
        matched_terms = 0

        for term in unique_terms:
            df = doc_freq.get(term, 0)
            if df == 0:
                continue
            idf = math.log(1.0 + (total_docs - df + 0.5) / (df + 0.5))

            tf_body = body_counts.get(term, 0)
            tf_head = heading_counts.get(term, 0)
            tf_title = title_counts.get(term, 0)

            if tf_body or tf_head or tf_title:
                matched_terms += 1

            if tf_body > 0:
                denom = tf_body + k1 * (1.0 - b + b * (body_len / avg_body_len))
                score += idf * ((tf_body * (k1 + 1.0)) / denom)
            if tf_head > 0:
                score += idf * 3.0 * min(tf_head, 2)
            if tf_title > 0:
                score += idf * 1.8 * min(tf_title, 2)

        if score <= 0.0:
            continue

        # Coverage bonus when multiple distinct query terms match the same section
        if len(unique_terms) > 1 and matched_terms > 1:
            score *= 1.0 + 0.25 * (matched_terms / len(unique_terms))

        # Exact phrase & adjacent sub-phrase bonuses (e.g. "roadmap summarize" in heading)
        heading_low = section.heading.lower()
        content_low = section.content.lower()
        if len(norm_query) >= 4:
            if norm_query in heading_low:
                score += 6.0
            elif norm_query in content_low:
                score += 2.5

        if len(unique_terms) >= 2:
            for n in (3, 2):
                if len(unique_terms) < n:
                    continue
                for i in range(len(unique_terms) - n + 1):
                    phrase = " ".join(unique_terms[i : i + n])
                    if phrase in heading_low:
                        score += 5.0 * n
                    elif phrase in content_low:
                        score += 1.5 * n

        scored.append((score, guide, section))

    scored.sort(key=lambda item: (-item[0], item[1].slug, item[2].heading))
    top = scored[: max(1, min(limit, 20))]

    return [
        AskMatch(
            rank=idx,
            score=round(score, 3),
            guide_slug=guide.slug,
            guide_title=guide.title,
            heading=section.heading,
            url=section.url,
            excerpt=_build_excerpt(section.content, unique_terms),
        )
        for idx, (score, guide, section) in enumerate(top, start=1)
    ]


def ask_guides(
    query: str,
    *,
    locale: str | None = None,
    limit: int = 5,
    offline: bool = False,
    no_cache: bool = False,
    site_url: str = DEFAULT_SITE_URL,
    cache_dir: Path | None = None,
    timeout: float = 15.0,
    http_get: Callable[..., tuple[int, dict[str, str], bytes]] | None = None,
    offline_markdown_loader: Callable[[], str] | None = None,
    now_fn: Callable[[], float] | None = None,
) -> AskResult:
    """Execute a deterministic documentation Q&A query against `spechatch.dev/guides`."""
    cleaned_query = " ".join(query.split())
    if not cleaned_query:
        raise ValueError("Question cannot be empty.")

    clamped_limit = max(1, min(limit, 20))
    req_locale, resolved_locale, locale_fallback, index_url = resolve_site_locale(
        locale, site_url=site_url
    )

    payload, source = load_guides_index(
        resolved_locale=resolved_locale,
        index_url=index_url,
        site_url=site_url,
        cache_dir=cache_dir,
        offline=offline,
        no_cache=no_cache,
        timeout=timeout,
        http_get=http_get,
        offline_markdown_loader=offline_markdown_loader,
        now_fn=now_fn,
    )

    effective_locale = "en" if source == "offline-manpage" else resolved_locale
    effective_fallback = locale_fallback or (
        source == "offline-manpage" and resolved_locale != "en"
    )
    matches = search_guides_index(payload, cleaned_query, limit=clamped_limit)

    return AskResult(
        query=cleaned_query,
        requested_locale=req_locale,
        resolved_locale=effective_locale,
        locale_fallback=effective_fallback,
        source=source,
        index_url=index_url,
        results=matches,
    )


def format_ask_text(result: AskResult) -> str:
    """Format an `AskResult` as concise, human-readable terminal output."""
    lines: list[str] = [
        f'SpecHatch Guides — "{result.query}" '
        f"[locale: {result.resolved_locale}, source: {result.source}]"
    ]
    if result.locale_fallback:
        lines.append(
            f"Note: locale '{result.requested_locale}' is not published on spechatch.dev/guides; "
            f"showing '{result.resolved_locale}' results."
        )

    if not result.results:
        lines.append("")
        lines.append(
            "No matching guide sections found. Try broader keywords or run `spechatch man`."
        )
        return "\n".join(lines)

    for match in result.results:
        lines.append("")
        title_prefix = (
            f"{match.guide_title} › {match.heading}"
            if match.heading != match.guide_title
            else match.guide_title
        )
        lines.append(f"{match.rank}. {title_prefix}")
        lines.append(f"   {match.url}")
        if match.excerpt:
            lines.append(f"   {match.excerpt}")

    return "\n".join(lines)
