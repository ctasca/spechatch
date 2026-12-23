"""000131 (AC-3): Hypothesis property-based fuzz tests for core SpecHatch parsers."""

from __future__ import annotations

import re

import yaml
from hypothesis import given, settings
from hypothesis import strategies as st

from spechatch.links import (
    LinkError,
    find_unsafe_link_issues,
    normalize_link_url,
    parse_external_link,
)
from spechatch.search import _parse_markdown_sections, tokenize
from spechatch.specs import parse_frontmatter, slugify
from spechatch.versioning import VersionError, compute_next_semver

_SLUG_RE = re.compile(r"^[a-z0-9]+(?:-[a-z0-9]+)*$")
_SEMVER_OUT_RE = re.compile(r"^\d+\.\d+\.\d+$")


@settings(max_examples=50, deadline=None)
@given(title=st.text(max_size=200))
def test_fuzz_slugify_always_produces_valid_kebab_slug(title: str) -> None:
    slug = slugify(title)
    assert isinstance(slug, str)
    assert 1 <= len(slug) <= 60
    assert _SLUG_RE.match(slug), f"Unexpected slug {slug!r} for title {title!r}"


@settings(max_examples=50, deadline=None)
@given(raw=st.text(max_size=500))
def test_fuzz_parse_frontmatter_never_crashes_unexpectedly(raw: str) -> None:
    try:
        data, body = parse_frontmatter(raw)
    except yaml.YAMLError:
        return
    assert data is None or isinstance(data, dict)
    assert isinstance(body, str)


@settings(max_examples=50, deadline=None)
@given(
    spec_id=st.from_regex(r"[A-Z]{0,3}[0-9]{1,6}", fullmatch=True),
    title=st.text(
        alphabet=st.characters(blacklist_categories=("Cs", "Cc")),
        min_size=1,
        max_size=80,
    ),
    body=st.text(
        alphabet=st.characters(blacklist_categories=("Cs",)),
        max_size=300,
    ),
)
def test_fuzz_parse_frontmatter_roundtrips_valid_yaml(spec_id: str, title: str, body: str) -> None:
    fm_yaml = yaml.safe_dump({"id": spec_id, "title": title, "status": "draft"}, sort_keys=False)
    doc = f"---\n{fm_yaml}---\n{body}"
    data, parsed_body = parse_frontmatter(doc)
    assert isinstance(data, dict)
    assert data["id"] == spec_id
    assert data["title"] == title
    assert isinstance(parsed_body, str)


@settings(max_examples=50, deadline=None)
@given(raw=st.text(max_size=300))
def test_fuzz_link_validators_and_parser_never_crash(raw: str) -> None:
    normalized = normalize_link_url(raw)
    assert isinstance(normalized, str)

    issues = find_unsafe_link_issues(raw)
    assert isinstance(issues, list)
    assert all(isinstance(item, str) for item in issues)

    try:
        link = parse_external_link(raw)
    except LinkError:
        return
    assert link.url
    assert link.ref


@settings(max_examples=50, deadline=None)
@given(
    raw_text=st.text(max_size=500),
    drop_stopwords=st.booleans(),
)
def test_fuzz_search_tokenize_and_section_parser(raw_text: str, drop_stopwords: bool) -> None:
    tokens = tokenize(raw_text, drop_stopwords=drop_stopwords)
    assert isinstance(tokens, list)
    assert all(isinstance(t, str) and t for t in tokens)

    sections = _parse_markdown_sections(raw_text, "specs/000131/specification.md")
    assert len(sections) >= 1
    assert all(sec.line >= 1 for sec in sections)


@settings(max_examples=50, deadline=None)
@given(
    major=st.integers(min_value=0, max_value=999),
    minor=st.integers(min_value=0, max_value=999),
    patch=st.integers(min_value=0, max_value=999),
    target=st.sampled_from(["patch", "minor", "major"]),
)
def test_fuzz_compute_next_semver_strictly_increases(
    major: int, minor: int, patch: int, target: str
) -> None:
    current = f"{major}.{minor}.{patch}"
    nxt = compute_next_semver(current, target)
    assert _SEMVER_OUT_RE.match(nxt)
    nxt_tuple = tuple(int(part) for part in nxt.split("."))
    assert nxt_tuple > (major, minor, patch)


@settings(max_examples=50, deadline=None)
@given(current=st.text(max_size=40), target=st.text(max_size=40))
def test_fuzz_compute_next_semver_rejects_invalid_inputs_cleanly(current: str, target: str) -> None:
    try:
        result = compute_next_semver(current, target)
    except VersionError:
        return
    assert isinstance(result, str) and bool(result)
