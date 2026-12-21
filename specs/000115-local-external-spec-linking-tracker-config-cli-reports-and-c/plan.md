# 000115 — Technical Plan

## 1. Architecture & Modules

- **`src/spechatch/links.py` (new module):**
  - Pydantic models: `LinkProvider`, `LinkKind`, `LinkRelation`, `ExternalLink` (strict `http://`/`https://` URL validation + credential/secret-in-URL detector `find_unsafe_link_issues()`).
  - Deterministic parser `parse_external_link(raw_url_or_ref, *, trackers, provider=None, kind=None, relation=None, title=None) -> ExternalLink` supporting all 13 built-in providers (`jira`, `github`, `gitlab`, `linear`, `azure-devops`, `shortcut`, `bitbucket`, `youtrack`, `confluence`, `notion`, `figma`, `sentry`, `pagerduty`) + `custom` fallback + configured `trackers:` shorthand expansion.
  - Idempotent frontmatter writers `add_links_to_specs(...)`, `remove_links_from_specs(...)`, and query helper `query_local_links(specs, *, spec_id=None, provider=None, kind=None, ref=None)`.
- **`src/spechatch/config.py`:**
  - Add `TrackerConfig(BaseModel)` (`base_url: str`, `ref_pattern: str | None = None`) with validator requiring `http://` or `https://` and `{ref}` placeholder plus valid regex when `ref_pattern` is set.
  - Add `trackers: dict[str, TrackerConfig] = Field(default_factory=dict)` to `ProjectConfig`.
- **`src/spechatch/specs.py`:**
  - Add `links: list[ExternalLink] = Field(default_factory=list)` to `SpecFrontmatter` and `SpecRecord`, populated in `discover_specs()` and accepted via optional `links` parameter in `scaffold_spec()`.
- **`src/spechatch/cli.py` & `src/spechatch/manpage.py`:**
  - Add `spechatch link` command group (`add`, `remove`, `list`) and repeatable `--link` on `spechatch new`.
  - Ensure `spechatch config set|get|show|unset trackers.<provider>.*` works seamlessly.
  - Register `link` in `LOCAL_COMMANDS` and add `link` `CommandDoc` to `src/spechatch/manpage.py`.
- **Surface Integrations:**
  - `src/spechatch/roadmap.py`: render clickable external link badges/refs in `specs/ROADMAP.md` when specs have `links:`.
  - `src/spechatch/roadmap_summarize.py`: include linked refs in sprint, release, and executive summaries.
  - `src/spechatch/understand.py`: include an `External Links` section in technical & non-technical briefs when `spec.links` is non-empty.
  - `src/spechatch/search.py`: index `link.ref`, `link.provider`, `link.title`, `link.url` into BM25 corpus.
  - `src/spechatch/changelog.py`: append clickable external link refs on shipped entries.
  - `src/spechatch/verify.py` & `src/spechatch/security_audit.py`: emit `unsafe_external_link` findings for invalid schemes or credentials/tokens in link URLs/query strings.
  - `src/spechatch/mcp_server.py`: include `links` in `spechatch_context(spec_id=...)` without changing tool count or schema size.
  - `src/spechatch/attest.py`: include `links: list[str]` (`provider:ref`) on `SpecAttestation`.
- **Core Skill (`src/spechatch/agents.py` & `.gitignore`):**
  - Add `spechatch-link-spec` to `SKILL_CATALOG` and core skill defaults across all 5 locales (`en-US`, `es-ES`, `it-IT`, `fr-FR`, `de-DE`).
  - Add `!.agents/skills/spechatch-link-spec/` to `.gitignore` and sync `.agents/skills/spechatch-link-spec/SKILL.md`.
- **Docs:** Regenerate `docs/cli-reference.md` (`spechatch man --markdown`) and document `trackers:` in `docs/project-config-reference.md`.

## 2. Data Contracts & Dependencies

- **Zero new dependencies:** Uses Python stdlib (`re`, `urllib.parse`) + existing `pydantic` and `pyyaml`.
- **Frontmatter (`links:`):**
  ```yaml
  links:
    - provider: jira
      kind: issue
      ref: PROJ-123
      url: https://acme.atlassian.net/browse/PROJ-123
      title: "Add OAuth login"
      relation: implements
  ```
- **Project Config (`trackers:`):**
  ```yaml
  trackers:
    jira:
      base_url: "https://acme.atlassian.net/browse/{ref}"
      ref_pattern: "^[A-Z][A-Z0-9]+-\\d+$"
  ```
- **MCP Surface:** Strictly preserved at `11` (`full`) / `5` (`core`) tools within `<= 18,500` / `<= 8,500` chars.

## 3. Test Strategy

- `tests/test_links_and_cli.py`: Unit & CLI tests for all 13 built-in provider URL parsers + `custom` fallback, `trackers:` config (`set|get|show|unset|validate`), shorthand expansion, multi-spec `spechatch link add`, idempotency, `spechatch link remove`, `spechatch link list --ref`, `spechatch new --link`, and unsafe URL / token-in-query rejection in `verify` & `security audit`.
- `tests/test_links_surfaces.py`: Integration tests verifying `ROADMAP.md`, `roadmap summarize`, `understand`, `search`, `changelog`, `attest`, and `spechatch_context(spec_id=...)` all surface `links:` accurately and preserve backward compatibility when `links:` is empty.
- Existing `tests/test_agent_catalog.py`, `tests/test_cli_help_and_man.py`, `tests/test_mcp_server.py`, and `tests/test_i18n.py` verify `spechatch-link-spec` across all 5 locales, `link` CLI/manpage registration, and MCP budgets.
