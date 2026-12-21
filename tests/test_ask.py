from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest

from spechatch.ask import (
    AskResult,
    GuideEntry,
    GuideSection,
    GuidesIndexPayload,
    ask_guides,
    format_ask_text,
    resolve_site_locale,
)
from spechatch.cli import run_cli


def _sample_en_payload() -> GuidesIndexPayload:
    return GuidesIndexPayload(
        schema_version=1,
        locale="en",
        site="https://spechatch.dev",
        generated_at="2026-12-17T10:00:00Z",
        locales={
            "en": "https://spechatch.dev/guides/index.json",
            "it": "https://spechatch.dev/it/guides/index.json",
            "es": "https://spechatch.dev/es/guides/index.json",
            "fr": "https://spechatch.dev/fr/guides/index.json",
        },
        guide_count=2,
        section_count=3,
        guides=[
            GuideEntry(
                slug="ai-agents-and-mcp",
                title="AI Agents & Native MCP",
                url="https://spechatch.dev/guides/ai-agents-and-mcp/",
                summary="Skills, rule packs, IDE sandboxes, and MCP server.",
                sections=[
                    GuideSection(
                        heading="6. Zero-Token OS Sandboxes & the MCP Bridge (E-0007)",
                        level=2,
                        anchor="#6-zero-token-os-sandboxes-the-mcp-bridge-e-0007",
                        url="https://spechatch.dev/guides/ai-agents-and-mcp/#6-zero-token-os-sandboxes-the-mcp-bridge-e-0007",
                        content=(
                            "Configure canonical sandbox policy via CLI:\n"
                            "spechatch config set sandbox.enabled true\n"
                            "spechatch sandbox compile --dry-run\n"
                            "spechatch sandbox compile"
                        ),
                    ),
                    GuideSection(
                        heading="4. Connect the Native MCP Server",
                        level=2,
                        anchor="#4-connect-the-native-mcp-server",
                        url="https://spechatch.dev/guides/ai-agents-and-mcp/#4-connect-the-native-mcp-server",
                        content="Install spechatch[mcp] and launch spechatch mcp --profile core.",
                    ),
                ],
            ),
            GuideEntry(
                slug="architectural-decisions",
                title="Architectural Decision Registry",
                url="https://spechatch.dev/guides/architectural-decisions/",
                summary="Git-first Architectural Decision Memory (DEC-0001).",
                sections=[
                    GuideSection(
                        heading="Recording Decisions",
                        level=2,
                        anchor="#recording-decisions",
                        url="https://spechatch.dev/guides/architectural-decisions/#recording-decisions",
                        content="Use spechatch decisions add -i to record DEC-0001 files.",
                    ),
                ],
            ),
        ],
    )


def _sample_it_payload() -> GuidesIndexPayload:
    return GuidesIndexPayload(
        schema_version=1,
        locale="it",
        site="https://spechatch.dev",
        generated_at="2026-12-17T10:00:00Z",
        guide_count=1,
        section_count=1,
        guides=[
            GuideEntry(
                slug="ai-agents-and-mcp",
                title="Agenti AI e MCP nativo",
                url="https://spechatch.dev/it/guides/ai-agents-and-mcp/",
                summary="Skill, rule pack, sandbox IDE e server MCP.",
                sections=[
                    GuideSection(
                        heading="6. Sandbox OS Zero-Token e Bridge MCP (E-0007)",
                        level=2,
                        anchor="#6-sandbox-os-zero-token-e-bridge-mcp-e-0007",
                        url="https://spechatch.dev/it/guides/ai-agents-and-mcp/#6-sandbox-os-zero-token-e-bridge-mcp-e-0007",
                        content=(
                            "Configura la policy di sandbox canonica via CLI:\n"
                            "spechatch config set sandbox.enabled true\n"
                            "spechatch sandbox compile"
                        ),
                    ),
                ],
            ),
        ],
    )


def test_resolve_site_locale_mapping_and_fallback() -> None:
    req, lang, fb, url = resolve_site_locale(None)
    assert (req, lang, fb) == ("en-US", "en", False)
    assert url == "https://spechatch.dev/guides/index.json"

    req_it, lang_it, fb_it, url_it = resolve_site_locale("it-IT")
    assert (req_it, lang_it, fb_it) == ("it-IT", "it", False)
    assert url_it == "https://spechatch.dev/it/guides/index.json"

    req_es, lang_es, fb_es, url_es = resolve_site_locale("es")
    assert (req_es, lang_es, fb_es) == ("es", "es", False)
    assert url_es == "https://spechatch.dev/es/guides/index.json"

    req_fr, lang_fr, fb_fr, url_fr = resolve_site_locale("fr_FR")
    assert (req_fr, lang_fr, fb_fr) == ("fr_FR", "fr", False)
    assert url_fr == "https://spechatch.dev/fr/guides/index.json"

    req_de, lang_de, fb_de, url_de = resolve_site_locale("de-DE")
    assert (req_de, lang_de, fb_de) == ("de-DE", "en", True)
    assert url_de == "https://spechatch.dev/guides/index.json"


def test_ask_guides_remote_ranking_and_locale_routing(tmp_path: Path) -> None:
    calls: list[str] = []
    en_bytes = _sample_en_payload().model_dump_json().encode("utf-8")
    it_bytes = _sample_it_payload().model_dump_json().encode("utf-8")

    def fake_http(
        url: str, *, headers: dict[str, str], timeout: float
    ) -> tuple[int, dict[str, str], bytes]:
        calls.append(url)
        if "/it/guides/index.json" in url:
            return 200, {"etag": '"it-v1"'}, it_bytes
        return 200, {"etag": '"en-v1"'}, en_bytes

    res_en = ask_guides(
        "how do I configure sandbox",
        cache_dir=tmp_path,
        http_get=fake_http,
    )
    assert res_en.requested_locale == "en-US"
    assert res_en.resolved_locale == "en"
    assert res_en.locale_fallback is False
    assert res_en.source == "remote"
    assert res_en.results
    assert res_en.results[0].rank == 1
    assert "sandbox" in res_en.results[0].heading.lower()
    assert res_en.results[0].url.startswith("https://spechatch.dev/guides/ai-agents-and-mcp/#")

    # Generic question wrapper words ("command", "options", "available") must not outrank target terms
    res_q = ask_guides(
        "what does the spechatch sandbox command do and what are the available options?",
        cache_dir=tmp_path,
        http_get=fake_http,
    )
    assert res_q.results
    assert "sandbox" in res_q.results[0].heading.lower()

    res_it = ask_guides(
        "come configurare sandbox",
        locale="it-IT",
        cache_dir=tmp_path,
        http_get=fake_http,
    )
    assert res_it.requested_locale == "it-IT"
    assert res_it.resolved_locale == "it"
    assert res_it.locale_fallback is False
    assert res_it.source == "remote"
    assert res_it.results
    assert res_it.results[0].url.startswith("https://spechatch.dev/it/guides/ai-agents-and-mcp/#")
    assert calls == [
        "https://spechatch.dev/guides/index.json",
        "https://spechatch.dev/it/guides/index.json",
    ]


def test_ask_guides_cache_hit_etag_304_no_cache_and_corrupted_cache(tmp_path: Path) -> None:
    en_bytes = _sample_en_payload().model_dump_json().encode("utf-8")
    seen_headers: list[dict[str, str]] = []
    clock = [1000.0]

    def fake_http(
        url: str, *, headers: dict[str, str], timeout: float
    ) -> tuple[int, dict[str, str], bytes]:
        seen_headers.append(dict(headers))
        if headers.get("If-None-Match") == '"en-v1"':
            return 304, {"etag": '"en-v1"'}, b""
        return 200, {"etag": '"en-v1"'}, en_bytes

    # 1. Initial fetch -> remote
    first = ask_guides("sandbox", cache_dir=tmp_path, http_get=fake_http, now_fn=lambda: clock[0])
    assert first.source == "remote"
    assert len(seen_headers) == 1

    # 2. Within TTL -> served from cache with 0 network calls
    clock[0] += 60.0
    second = ask_guides("sandbox", cache_dir=tmp_path, http_get=fake_http, now_fn=lambda: clock[0])
    assert second.source == "cache"
    assert len(seen_headers) == 1

    # 3. Past TTL -> sends If-None-Match and handles 304 Not Modified
    clock[0] += 7 * 3600.0
    third = ask_guides("sandbox", cache_dir=tmp_path, http_get=fake_http, now_fn=lambda: clock[0])
    assert third.source == "cache"
    assert len(seen_headers) == 2
    assert seen_headers[1].get("If-None-Match") == '"en-v1"'

    # 4. --no-cache -> bypasses cache and fetches fresh
    fourth = ask_guides(
        "sandbox",
        no_cache=True,
        cache_dir=tmp_path,
        http_get=fake_http,
        now_fn=lambda: clock[0],
    )
    assert fourth.source == "remote"
    assert len(seen_headers) == 3
    assert "If-None-Match" not in seen_headers[2]

    # 5. Corrupted cache file -> recovers cleanly by refetching
    cache_file = tmp_path / "guides-index-en.json"
    cache_file.write_text("{corrupt json", encoding="utf-8")
    fifth = ask_guides("sandbox", cache_dir=tmp_path, http_get=fake_http, now_fn=lambda: clock[0])
    assert fifth.source == "remote"
    assert fifth.results


def test_ask_guides_offline_and_network_error_fallback_to_manpage(tmp_path: Path) -> None:
    def failing_http(
        url: str, *, headers: dict[str, str], timeout: float
    ) -> tuple[int, dict[str, str], bytes]:
        raise OSError("network unreachable")

    offline_res = ask_guides(
        "sandbox compile",
        offline=True,
        cache_dir=tmp_path,
        http_get=failing_http,
    )
    assert offline_res.source == "offline-manpage"
    assert offline_res.results
    assert any("sandbox" in m.heading.lower() for m in offline_res.results)

    net_err_res = ask_guides(
        "sandbox compile",
        locale="it-IT",
        cache_dir=tmp_path,
        http_get=failing_http,
    )
    assert net_err_res.source == "offline-manpage"
    assert net_err_res.resolved_locale == "en"
    assert net_err_res.locale_fallback is True
    assert net_err_res.results


def test_ask_cli_json_text_fallback_and_validation(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    en_bytes = _sample_en_payload().model_dump_json().encode("utf-8")
    it_bytes = _sample_it_payload().model_dump_json().encode("utf-8")

    def fake_http(
        url: str, *, headers: dict[str, str], timeout: float
    ) -> tuple[int, dict[str, str], bytes]:
        if "/it/guides/index.json" in url:
            return 200, {}, it_bytes
        return 200, {}, en_bytes

    import spechatch.ask as ask_mod

    monkeypatch.setattr(ask_mod, "default_cache_dir", lambda: tmp_path / "cache")
    monkeypatch.setattr(ask_mod, "_default_http_get", fake_http)

    empty_env = tmp_path / "empty.env"

    # --json mode with --locale it-IT
    code = run_cli(
        ["ask", "come", "configurare", "sandbox", "--locale", "it-IT", "--json"],
        cwd=tmp_path,
        global_env=empty_env,
    )
    assert code == 0
    data: dict[str, Any] = json.loads(capsys.readouterr().out)
    parsed = AskResult.model_validate(data)
    assert parsed.requested_locale == "it-IT"
    assert parsed.resolved_locale == "it"
    assert parsed.locale_fallback is False
    assert parsed.results[0].url.startswith("https://spechatch.dev/it/guides/")

    # Text mode with unsupported site locale de-DE -> shows fallback note
    code_de = run_cli(
        ["ask", "sandbox", "--locale", "de-DE"],
        cwd=tmp_path,
        global_env=empty_env,
    )
    assert code_de == 0
    out_de = capsys.readouterr().out
    assert "de-DE" in out_de
    assert "https://spechatch.dev/guides/ai-agents-and-mcp/" in out_de

    # Zero matches -> clean empty state (exit 0)
    code_empty = run_cli(
        ["ask", "zzzznonexistentterm999"],
        cwd=tmp_path,
        global_env=empty_env,
    )
    assert code_empty == 0
    assert "No matching guide sections found" in capsys.readouterr().out

    # Invalid --limit -> exit 1
    code_bad_limit = run_cli(
        ["ask", "sandbox", "--limit", "0"],
        cwd=tmp_path,
        global_env=empty_env,
    )
    assert code_bad_limit == 1
    assert "--limit" in capsys.readouterr().err

    # Blank query -> exit 1
    code_blank = run_cli(
        ["ask", "   "],
        cwd=tmp_path,
        global_env=empty_env,
    )
    assert code_blank == 1
    assert "non-empty question" in capsys.readouterr().err

    # format_ask_text directly on empty result
    empty_text = format_ask_text(
        AskResult(
            query="nothing",
            requested_locale="en-US",
            resolved_locale="en",
            locale_fallback=False,
            source="cache",
            index_url="https://spechatch.dev/guides/index.json",
            results=[],
        )
    )
    assert "No matching guide sections found" in empty_text


def _sections_from_markdown(slug: str, title: str, md_path: Path) -> GuideEntry:
    """Parse H2/H3 sections from a real docs/*.md guide into a GuideEntry for offline ask tests."""
    import re

    text = md_path.read_text(encoding="utf-8")
    sections: list[GuideSection] = []
    cur_heading = title
    cur_level = 2
    cur_lines: list[str] = []

    def _flush() -> None:
        body = "\n".join(cur_lines).strip()
        if not body:
            return
        anchor = "#" + re.sub(r"[^a-z0-9]+", "-", cur_heading.lower()).strip("-")
        sections.append(
            GuideSection(
                heading=cur_heading,
                level=cur_level,
                anchor=anchor,
                url=f"https://spechatch.dev/guides/{slug}/{anchor}",
                content=body,
            )
        )

    for line in text.splitlines():
        m = re.match(r"^(#{2,3})\s+(.+)$", line)
        if m:
            _flush()
            cur_level = len(m.group(1))
            cur_heading = m.group(2).strip()
            cur_lines = []
        else:
            cur_lines.append(line)
    _flush()
    return GuideEntry(
        slug=slug,
        title=title,
        url=f"https://spechatch.dev/guides/{slug}/",
        summary=title,
        sections=sections,
    )


def test_ask_ranks_external_spec_linking_and_tdle_guides_first(tmp_path: Path) -> None:
    """000118 (AC-4): spechatch ask ranks the dedicated linking & TDLE guides #1."""
    repo_root = Path(__file__).resolve().parents[1]
    base = _sample_en_payload()
    linking_entry = _sections_from_markdown(
        "external-spec-linking",
        "External Spec Linking",
        repo_root / "docs/external-spec-linking.md",
    )
    tdle_entry = _sections_from_markdown(
        "truth-driven-lifecycle-engineering",
        "Truth-Driven Lifecycle Engineering (TDLE)",
        repo_root / "docs/truth-driven-lifecycle-engineering.md",
    )
    guides = [*base.guides, linking_entry, tdle_entry]
    payload = GuidesIndexPayload(
        schema_version=1,
        locale="en",
        site="https://spechatch.dev",
        generated_at="2026-12-21T14:00:00Z",
        locales=base.locales,
        guide_count=len(guides),
        section_count=sum(len(g.sections) for g in guides),
        guides=guides,
    )

    payload_bytes = payload.model_dump_json().encode("utf-8")

    def _http_get(
        _url: str, *, headers: dict[str, str], timeout: float
    ) -> tuple[int, dict[str, str], bytes]:
        return 200, {"etag": '"v1"'}, payload_bytes

    for query in (
        "how do I link a spec to GitHub Projects or Jira?",
        "spec.linked webhook placeholders",
    ):
        res = ask_guides(query, cache_dir=tmp_path, http_get=_http_get)
        assert res.results, f"Expected matches for {query!r}"
        assert res.results[0].guide_slug == "external-spec-linking", (
            f"Expected external-spec-linking #1 for {query!r}, got {res.results[0].guide_slug}"
        )

    for query in (
        "Truth-Driven Lifecycle Engineering",
        "spechatch attest --verify bundle_sha256",
        "verify.lint_tests allow-fake-green",
    ):
        res = ask_guides(query, cache_dir=tmp_path, http_get=_http_get)
        assert res.results, f"Expected matches for {query!r}"
        assert res.results[0].guide_slug == "truth-driven-lifecycle-engineering", (
            f"Expected truth-driven-lifecycle-engineering #1 for {query!r}, "
            f"got {res.results[0].guide_slug}"
        )
