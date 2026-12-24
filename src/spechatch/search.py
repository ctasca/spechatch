"""Deterministic, zero-dependency local search over specs and architectural decisions."""

from __future__ import annotations

import math
import re
from collections import Counter
from dataclasses import dataclass
from pathlib import Path

from pydantic import BaseModel, Field

from spechatch.config import ProjectConfig
from spechatch.decisions import DecisionEntry, collect_decisions
from spechatch.lessons import LessonEntry, collect_lessons
from spechatch.specs import SpecRecord, discover_specs

DEFAULT_SEARCH_LIMIT = 10
MAX_SEARCH_LIMIT = 50
MAX_SNIPPET_CHARS = 220

_HEADING_RE = re.compile(r"^(#{1,6})\s+(.+?)\s*$")
_FRONTMATTER_BOUNDARY_RE = re.compile(r"^---\s*$")
_TOKEN_RE = re.compile(r"[a-z0-9]+(?:[-_][a-z0-9]+)*", re.IGNORECASE)
_WHITESPACE_RE = re.compile(r"\s+")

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
        "for",
        "from",
        "in",
        "is",
        "it",
        "of",
        "on",
        "or",
        "the",
        "this",
        "to",
        "with",
    }
)

_KIND_PRIORITY: dict[str, int] = {
    "decision": 0,
    "epic": 1,
    "spec": 2,
    "bugfix": 3,
    "hotfix": 4,
    "code-review": 5,
    "brainstorm": 6,
    "nice-to-have": 7,
}


class SearchError(Exception):
    """Raised on invalid search query or filter parameters."""


class SearchHit(BaseModel):
    """Single ranked search match for a spec or architectural decision."""

    id: str
    kind: str
    title: str
    status: str
    score: float
    path: str
    epic_id: str | None = None
    section: str | None = None
    line: int | None = None
    snippet: str


class SearchFilters(BaseModel):
    """Normalized filter state echoed in search responses."""

    kinds: list[str] = Field(default_factory=list)
    statuses: list[str] = Field(default_factory=list)
    epic: str | None = None
    section: str | None = None
    limit: int = DEFAULT_SEARCH_LIMIT


class SearchResponse(BaseModel):
    """Structured local search payload returned by CLI `--json` and MCP."""

    query: str
    total_matches: int
    returned: int
    filters: SearchFilters
    results: list[SearchHit]


@dataclass(frozen=True)
class _IndexedSection:
    path: str
    heading: str | None
    line: int
    text: str


@dataclass(frozen=True)
class _IndexedDocument:
    id: str
    kind: str
    title: str
    status: str
    default_path: str
    epic_id: str | None
    sections: tuple[_IndexedSection, ...]


def tokenize(text: str, *, drop_stopwords: bool = True) -> list[str]:
    """Tokenize text preserving compound IDs (e.g. DEC-0001) and splitting sub-tokens."""
    raw_matches = _TOKEN_RE.findall(text.lower())
    tokens: list[str] = []
    for match in raw_matches:
        tokens.append(match)
        if "-" in match or "_" in match:
            for part in re.split(r"[-_]+", match):
                if part and part != match:
                    tokens.append(part)
    if not drop_stopwords:
        return tokens
    filtered = [tok for tok in tokens if tok not in _STOPWORDS]
    return filtered or tokens


def _normalize_rel_path(path: Path, cwd: Path) -> str:
    try:
        return path.resolve().relative_to(cwd.resolve()).as_posix()
    except ValueError:
        return path.as_posix()


def _parse_markdown_sections(raw_text: str, rel_path: str) -> list[_IndexedSection]:
    """Split a Markdown file into heading-delimited sections with 1-based line numbers."""
    lines = raw_text.splitlines()
    start_idx = 0

    # Skip YAML frontmatter while keeping exact 1-based line numbers.
    if lines and _FRONTMATTER_BOUNDARY_RE.match(lines[0]):
        for idx in range(1, len(lines)):
            if _FRONTMATTER_BOUNDARY_RE.match(lines[idx]):
                start_idx = idx + 1
                break

    sections: list[_IndexedSection] = []
    current_heading: str | None = None
    current_line = start_idx + 1 if start_idx < len(lines) else 1
    buf: list[str] = []

    def _flush() -> None:
        text = "\n".join(buf).strip()
        if text or current_heading:
            sections.append(
                _IndexedSection(
                    path=rel_path,
                    heading=current_heading,
                    line=current_line,
                    text=text,
                )
            )

    for idx in range(start_idx, len(lines)):
        line_str = lines[idx]
        heading_match = _HEADING_RE.match(line_str)
        if heading_match:
            _flush()
            current_heading = heading_match.group(2).strip()
            current_line = idx + 1
            buf = []
        else:
            buf.append(line_str)

    _flush()
    if not sections:
        sections.append(_IndexedSection(path=rel_path, heading=None, line=1, text=""))
    return sections


def _collect_spec_markdown_files(spec: SpecRecord) -> list[Path]:
    """Return ordered markdown files belonging to a spec (primary file first)."""
    if spec.path.is_dir():
        md_files = sorted(p for p in spec.path.glob("*.md") if p.is_file())
        ordered: list[Path] = []
        primary_resolved = spec.primary_file.resolve()
        if spec.primary_file.is_file():
            ordered.append(spec.primary_file)
        for candidate in md_files:
            if candidate.resolve() != primary_resolved:
                ordered.append(candidate)
        return ordered
    return [spec.primary_file] if spec.primary_file.is_file() else []


def _build_spec_document(spec: SpecRecord, cwd: Path) -> _IndexedDocument:
    default_path = _normalize_rel_path(spec.primary_file, cwd)
    sections: list[_IndexedSection] = []
    for md_file in _collect_spec_markdown_files(spec):
        rel = _normalize_rel_path(md_file, cwd)
        try:
            raw = md_file.read_text(encoding="utf-8")
        except OSError:
            continue
        sections.extend(_parse_markdown_sections(raw, rel))

    meta_parts: list[str] = []
    if spec.closed_reason:
        meta_parts.append("Closed reason: " + spec.closed_reason)
    if spec.files:
        meta_parts.append("Files: " + ", ".join(spec.files))
    if spec.contracts:
        meta_parts.append("Contracts: " + ", ".join(spec.contracts))
    if spec.depends_on:
        meta_parts.append("Depends on: " + ", ".join(spec.depends_on))
    if spec.links:
        link_tokens = [
            " ".join(
                part for part in (lnk.provider, lnk.kind, lnk.ref, lnk.title or "", lnk.url) if part
            )
            for lnk in spec.links
        ]
        meta_parts.append("External links: " + "; ".join(link_tokens))
    if meta_parts:
        sections.append(
            _IndexedSection(
                path=default_path,
                heading="Metadata",
                line=1,
                text="\n".join(meta_parts),
            )
        )

    return _IndexedDocument(
        id=spec.id,
        kind=spec.kind,
        title=spec.title,
        status=spec.status,
        default_path=default_path,
        epic_id=spec.epic_id,
        sections=tuple(sections),
    )


def _build_lesson_document(entry: LessonEntry, cwd: Path) -> _IndexedDocument:
    rel_path = entry.file_path.replace("\\", "/")
    sections: list[_IndexedSection] = [
        _IndexedSection(path=rel_path, heading="Title", line=1, text=entry.title),
    ]
    if entry.scope:
        sections.append(
            _IndexedSection(path=rel_path, heading="Scope", line=1, text=", ".join(entry.scope))
        )
    if entry.tags:
        sections.append(
            _IndexedSection(path=rel_path, heading="Tags", line=1, text=", ".join(entry.tags))
        )
    if entry.error_signature:
        sections.append(
            _IndexedSection(
                path=rel_path, heading="Error Signature", line=1, text=entry.error_signature
            )
        )
    lesson_path = cwd / rel_path
    if lesson_path.is_file():
        try:
            raw = lesson_path.read_text(encoding="utf-8")
        except OSError:
            raw = ""
        if raw:
            sections.extend(_parse_markdown_sections(raw, rel_path))
    elif entry.body.strip():
        sections.append(
            _IndexedSection(path=rel_path, heading="Body", line=1, text=entry.body.strip())
        )
    return _IndexedDocument(
        id=entry.id,
        kind="lesson",
        title=entry.title,
        status=entry.status,
        default_path=rel_path,
        epic_id=None,
        sections=tuple(sections),
    )


def _build_decision_document(
    entry: DecisionEntry,
    spec_by_id: dict[str, SpecRecord],
    cwd: Path,
) -> _IndexedDocument:
    if entry.file_path:
        rel_path = entry.file_path.replace("\\", "/")
    elif entry.spec_id and entry.spec_id in spec_by_id:
        rel_path = _normalize_rel_path(spec_by_id[entry.spec_id].primary_file, cwd)
    else:
        rel_path = "specs/decisions"

    sections: list[_IndexedSection] = [
        _IndexedSection(path=rel_path, heading="Choice", line=1, text=entry.choice),
        _IndexedSection(path=rel_path, heading="Rationale", line=1, text=entry.reason),
    ]
    if entry.rejected:
        sections.append(
            _IndexedSection(
                path=rel_path,
                heading="Rejected Alternatives",
                line=1,
                text="; ".join(entry.rejected),
            )
        )
    if entry.scope:
        sections.append(
            _IndexedSection(
                path=rel_path,
                heading="Scope",
                line=1,
                text=", ".join(entry.scope),
            )
        )

    # Parse standalone markdown body with accurate line numbers when file exists on disk.
    standalone_path = cwd / rel_path
    if entry.source == "standalone" and standalone_path.is_file():
        try:
            raw = standalone_path.read_text(encoding="utf-8")
        except OSError:
            raw = ""
        if raw:
            sections.extend(_parse_markdown_sections(raw, rel_path))
    elif entry.body.strip():
        sections.append(
            _IndexedSection(path=rel_path, heading="Notes", line=1, text=entry.body.strip())
        )

    return _IndexedDocument(
        id=entry.id,
        kind="decision",
        title=entry.choice,
        status=entry.status,
        default_path=rel_path,
        epic_id=None,
        sections=tuple(sections),
    )


def _normalize_multi_filter(values: list[str] | str | None) -> list[str]:
    if values is None:
        return []
    raw_items = [values] if isinstance(values, str) else list(values)
    out: list[str] = []
    for raw in raw_items:
        for piece in raw.split(","):
            cleaned = piece.strip().lower()
            if cleaned and cleaned not in out:
                out.append(cleaned)
    return out


def _make_snippet(text: str, query_tokens: list[str], *, max_chars: int = MAX_SNIPPET_CHARS) -> str:
    """Build a compact, whitespace-collapsed snippet centered near the first matched term."""
    collapsed = _WHITESPACE_RE.sub(" ", text).strip()
    if not collapsed:
        return ""
    if len(collapsed) <= max_chars:
        return collapsed

    lowered = collapsed.lower()
    best_pos = -1
    for tok in query_tokens:
        idx = lowered.find(tok)
        if idx != -1 and (best_pos == -1 or idx < best_pos):
            best_pos = idx

    if best_pos == -1:
        return collapsed[: max_chars - 3].rstrip() + "..."

    half = max_chars // 2
    start = max(0, best_pos - half // 2)
    end = min(len(collapsed), start + max_chars)
    if end - start < max_chars:
        start = max(0, end - max_chars)

    prefix = "..." if start > 0 else ""
    suffix = "..." if end < len(collapsed) else ""
    budget = max_chars - len(prefix) - len(suffix)
    slice_text = collapsed[start : start + budget].strip()
    return f"{prefix}{slice_text}{suffix}"


def _bm25_score(
    term_freqs: Counter[str],
    doc_len: int,
    avg_doc_len: float,
    query_tokens: list[str],
    idf: dict[str, float],
    *,
    k1: float = 1.5,
    b: float = 0.75,
) -> float:
    if doc_len <= 0 or avg_doc_len <= 0:
        return 0.0
    score = 0.0
    for term in query_tokens:
        tf = term_freqs.get(term, 0)
        if tf <= 0:
            continue
        denom = tf + k1 * (1.0 - b + b * (doc_len / avg_doc_len))
        score += idf.get(term, 0.0) * ((tf * (k1 + 1.0)) / denom)
    return score


def search_repository(
    config: ProjectConfig,
    cwd: Path,
    query: str,
    *,
    kinds: list[str] | str | None = None,
    statuses: list[str] | str | None = None,
    epic: str | None = None,
    section: str | None = None,
    limit: int = DEFAULT_SEARCH_LIMIT,
) -> SearchResponse:
    """Deterministically search local specs and DEC-* architectural decisions."""
    cleaned_query = query.strip()
    if not cleaned_query:
        raise SearchError("Query must not be empty.")
    if limit < 1 or limit > MAX_SEARCH_LIMIT:
        raise SearchError(f"Limit must be between 1 and {MAX_SEARCH_LIMIT}.")

    valid_kinds = set(config.paths.kinds.keys()) | {"decision", "lesson"}
    norm_kinds = _normalize_multi_filter(kinds)
    for k in norm_kinds:
        if k not in valid_kinds:
            allowed = ", ".join(sorted(valid_kinds))
            raise SearchError(f"Unknown kind '{k}'. Expected one of: {allowed}.")

    norm_statuses = _normalize_multi_filter(statuses)
    norm_epic = epic.strip().lower() if epic and epic.strip() else None
    norm_section = section.strip().lower() if section and section.strip() else None

    filters = SearchFilters(
        kinds=norm_kinds,
        statuses=norm_statuses,
        epic=epic.strip() if epic and epic.strip() else None,
        section=section.strip() if section and section.strip() else None,
        limit=limit,
    )

    specs, _ = discover_specs(config, cwd)
    spec_by_id = {spec.id: spec for spec in specs}
    epic_spec_ids: set[str] = set()
    if norm_epic is not None:
        for spec in specs:
            if spec.epic_id and spec.epic_id.lower() == norm_epic or spec.id.lower() == norm_epic:
                epic_spec_ids.add(spec.id)

    decisions = collect_decisions(specs, status="all", config=config, cwd=cwd)

    documents: list[_IndexedDocument] = []
    if not norm_kinds or any(k != "decision" for k in norm_kinds):
        for spec in specs:
            if norm_kinds and spec.kind.lower() not in norm_kinds:
                continue
            if norm_statuses and spec.status.lower() not in norm_statuses:
                continue
            if norm_epic is not None:
                matches_epic = (
                    spec.epic_id is not None and spec.epic_id.lower() == norm_epic
                ) or spec.id.lower() == norm_epic
                if not matches_epic:
                    continue
            documents.append(_build_spec_document(spec, cwd))

    if not norm_kinds or "decision" in norm_kinds:
        for entry in decisions:
            if norm_statuses and entry.status.lower() not in norm_statuses:
                continue
            if norm_epic is not None:
                linked = set(entry.specs)
                if entry.spec_id:
                    linked.add(entry.spec_id)
                if not (linked & epic_spec_ids):
                    continue
            documents.append(_build_decision_document(entry, spec_by_id, cwd))

    if not norm_kinds or "lesson" in norm_kinds:
        lessons, _lesson_errors = collect_lessons(config, cwd, status="all")
        for lesson in lessons:
            if norm_statuses and lesson.status.lower() not in norm_statuses:
                continue
            if norm_epic is not None:
                if not lesson.source_spec or lesson.source_spec not in epic_spec_ids:
                    continue
            documents.append(_build_lesson_document(lesson, cwd))

    query_tokens = tokenize(cleaned_query)
    if not query_tokens:
        raise SearchError("Query must contain at least one searchable term.")
    unique_query_tokens = list(dict.fromkeys(query_tokens))
    query_lower = cleaned_query.lower()

    # Pre-filter sections when --section is specified, and collect corpus term statistics.
    doc_section_lists: list[list[_IndexedSection]] = []
    doc_body_counters: list[Counter[str]] = []
    doc_body_lengths: list[int] = []
    doc_title_counters: list[Counter[str]] = []
    doc_heading_counters: list[Counter[str]] = []
    doc_freq: Counter[str] = Counter()

    for doc in documents:
        if norm_section is not None:
            active_sections = [
                sec
                for sec in doc.sections
                if sec.heading is not None and norm_section in sec.heading.lower()
            ]
        else:
            active_sections = list(doc.sections)
        doc_section_lists.append(active_sections)

        title_tokens = tokenize(doc.title)
        heading_tokens: list[str] = []
        body_tokens: list[str] = []
        for sec in active_sections:
            if sec.heading:
                heading_tokens.extend(tokenize(sec.heading))
            body_tokens.extend(tokenize(sec.text))

        t_counter = Counter(title_tokens)
        h_counter = Counter(heading_tokens)
        b_counter = Counter(body_tokens)
        doc_title_counters.append(t_counter)
        doc_heading_counters.append(h_counter)
        doc_body_counters.append(b_counter)
        doc_body_lengths.append(len(body_tokens))

        present_terms = set(t_counter) | set(h_counter) | set(b_counter) | set(tokenize(doc.id))
        for term in present_terms:
            doc_freq[term] += 1

    corpus_size = len(documents)
    avg_body_len = (sum(doc_body_lengths) / corpus_size if corpus_size > 0 else 1.0) or 1.0
    avg_title_len = (
        sum(sum(c.values()) for c in doc_title_counters) / corpus_size if corpus_size > 0 else 1.0
    ) or 1.0
    avg_heading_len = (
        sum(sum(c.values()) for c in doc_heading_counters) / corpus_size if corpus_size > 0 else 1.0
    ) or 1.0

    idf: dict[str, float] = {
        term: math.log(
            1.0 + (corpus_size - doc_freq.get(term, 0) + 0.5) / (doc_freq.get(term, 0) + 0.5)
        )
        for term in unique_query_tokens
    }

    hits: list[SearchHit] = []
    is_multi_term = len(unique_query_tokens) > 1

    for idx, doc in enumerate(documents):
        active_sections = doc_section_lists[idx]
        if norm_section is not None and not active_sections:
            continue

        score = 0.0
        id_lower = doc.id.lower()
        title_lower = doc.title.lower()

        if norm_section is None:
            if id_lower == query_lower:
                score += 25.0
            elif any(tok in id_lower for tok in unique_query_tokens):
                score += 6.0

            if query_lower in title_lower:
                score += 12.0 if is_multi_term else 6.0

            title_counter = doc_title_counters[idx]
            score += 3.0 * _bm25_score(
                title_counter,
                sum(title_counter.values()),
                avg_title_len,
                unique_query_tokens,
                idf,
            )

        heading_counter = doc_heading_counters[idx]
        score += 2.0 * _bm25_score(
            heading_counter,
            sum(heading_counter.values()),
            avg_heading_len,
            unique_query_tokens,
            idf,
        )

        body_counter = doc_body_counters[idx]
        score += _bm25_score(
            body_counter,
            doc_body_lengths[idx],
            avg_body_len,
            unique_query_tokens,
            idf,
        )

        # Pick best-matching section for snippet and phrase bonus.
        best_section: _IndexedSection | None = None
        best_sec_score = -1.0
        has_body_phrase = False

        for sec in active_sections:
            sec_text_lower = sec.text.lower()
            sec_heading_lower = (sec.heading or "").lower()
            sec_tokens = Counter(tokenize(sec.text))
            sec_heading_tokens = Counter(tokenize(sec.heading or ""))
            sec_score = sum(
                idf.get(tok, 0.0) * sec_tokens.get(tok, 0) for tok in unique_query_tokens
            )
            sec_score += 2.0 * sum(
                idf.get(tok, 0.0) * sec_heading_tokens.get(tok, 0) for tok in unique_query_tokens
            )
            if query_lower in sec_text_lower or query_lower in sec_heading_lower:
                sec_score += 5.0
                has_body_phrase = True
            if sec_score > best_sec_score:
                best_sec_score = sec_score
                best_section = sec

        if is_multi_term and has_body_phrase:
            score += 5.0

        if score <= 0.0:
            continue

        if best_section is not None and best_section.text:
            snippet = _make_snippet(best_section.text, unique_query_tokens)
            hit_path = best_section.path
            hit_section = best_section.heading
            hit_line = best_section.line
        else:
            snippet = _make_snippet(doc.title, unique_query_tokens)
            hit_path = doc.default_path
            hit_section = best_section.heading if best_section is not None else None
            hit_line = best_section.line if best_section is not None else 1

        hits.append(
            SearchHit(
                id=doc.id,
                kind=doc.kind,
                title=doc.title,
                status=doc.status,
                score=round(score, 4),
                path=hit_path,
                epic_id=doc.epic_id,
                section=hit_section,
                line=hit_line,
                snippet=snippet,
            )
        )

    hits.sort(key=lambda h: (-h.score, _KIND_PRIORITY.get(h.kind, 99), h.id))
    returned_hits = hits[:limit]

    return SearchResponse(
        query=cleaned_query,
        total_matches=len(hits),
        returned=len(returned_hits),
        filters=filters,
        results=returned_hits,
    )


def format_search_text(response: SearchResponse) -> str:
    """Render a compact, human-readable search summary for terminal output."""
    if not response.results:
        return f"No matching specs or decisions found for '{response.query}'."

    lines: list[str] = [
        f"Search results for '{response.query}' "
        f"(showing {response.returned} of {response.total_matches}):",
        "",
    ]
    for idx, hit in enumerate(response.results, start=1):
        loc = f"{hit.path}:{hit.line}" if hit.line else hit.path
        section_part = f" [{hit.section}]" if hit.section else ""
        epic_part = f" epic={hit.epic_id}" if hit.epic_id else ""
        lines.append(
            f"{idx}. [{hit.id}] ({hit.kind}, {hit.status}{epic_part}) "
            f"{hit.title}  (score={hit.score:.2f})"
        )
        lines.append(f"   {loc}{section_part}")
        if hit.snippet:
            lines.append(f"   {hit.snippet}")
    return "\n".join(lines)
