# 000057 — Architectural Plan

## 1. Architecture & Modules

- **`src/spechatch/config.py`**: Extend `AgentsConfig` with `marketplaces: list[str] = Field(default_factory=list)`.
- **`src/spechatch/agents_market.py`**: Core marketplace discovery, security-scanned extraction, provenance tracking, and update module:
  - `_parse_source(source, ref_override)` normalizes `"owner/repo"`, `"owner/repo@ref"`, `"https://github.com/owner/repo"`, or JSON index URLs.
  - `_fetch_github_tarball(owner, repo, ref)` downloads `https://github.com/{owner}/{repo}/archive/{ref}.tar.gz` via `urllib.request.urlopen` (trying `main` then `master` if `ref` is omitted).
  - `_extract_skills_from_tarball(raw_bytes)` safely reads safe regular files in memory, locating `**/SKILL.md` and grouping sibling files under each skill directory.
  - `scan_skill_files(files_map)` runs hidden Unicode, `curl|sh` pipe, and secret-pattern checks (reusing helpers from `spechatch.security_audit`) before writing to disk.
  - `list_market_skills()`, `search_market_skills()`, `install_market_skill()`, and `update_market_skills()`.
- **`src/spechatch/cli.py` & `manpage.py`**: Wire nested `market` subparser (`list`, `search`, `install`, `update`) under `spechatch agents` and update `COMMAND_DOCS["agents"]`.

## 2. Data Contracts & Dependencies

- Zero new external dependencies; uses Python stdlib (`urllib.request`, `tarfile`, `io`, `json`) + existing PyYAML, Pydantic v2, `spechatch.security_audit`, and `spechatch.agents`.
- Provenance file `.spechatch-source.json` schema: `{"source": str, "ref": str, "rel_path": str, "installed_at": str}`.

## 3. Test Strategy

- `tests/test_agents_market.py`: 100% offline tests monkeypatching `urllib.request.urlopen` with in-memory `.tar.gz` archives and JSON marketplace index payloads covering `list`, `search`, `install --sync`, pre-install security blocking (hidden Unicode `U+202E` + secret leak) + `--force`, zip-slip path traversal rejection, and `update`.
- `tests/test_readme_docs.py`: Confirms `agents.marketplaces` is documented in `docs/project-config-reference.md` and `docs/cli-reference.md` stays in sync.
