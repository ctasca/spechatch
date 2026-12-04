---
id: '000057'
kind: spec
title: Public Agent Skill Marketplace Discovery, Security-Scanned Install, and Updates (spechatch agents market)
status: done
version: 0.55.0
authors:
- ctasca
created: '2026-12-04 11:55'
updated: '2026-12-04 12:51'
files:
  - src/spechatch/config.py
  - src/spechatch/agents_market.py
  - src/spechatch/cli.py
  - src/spechatch/completion.py
  - src/spechatch/manpage.py
  - spechatch.project.yml
  - docs/project-config-reference.md
  - docs/ai-agents-and-mcp.md
  - docs/getting-started.md
  - docs/images/agents-market-search.png
  - docs/images/ci-summary.png
  - docs/cli-reference.md
  - README.md
tests:
  required: true
  files:
    - tests/test_agents_market.py
    - tests/test_readme_docs.py
---

# 000057 — Public Agent Skill Marketplace Discovery, Security-Scanned Install, and Updates (`spechatch agents market`)

## 1. Intent & Problem

Teams adopting AI coding agents increasingly rely on community and org-maintained Agent Skills (`SKILL.md` bundles) hosted in public GitHub repositories (such as `anthropics/skills` or `vercel-labs/agent-skills`) and open JSON marketplace indexes. Today, `spechatch` supports bundled Tier 1/2 packs and local Tier 3 packs under `.spechatch/packs/`, but users must manually download, inspect, and copy third-party skills into `.spechatch/packs/skills/` — with no provenance tracking, no update command, and no automatic defense against prompt-injection / hidden Unicode "Rules File Backdoor" attacks.

`spechatch agents market` (`list`, `search`, `install`, `update`) discovers and installs skills from public GitHub repositories and open JSON marketplace indexes directly into `.spechatch/packs/skills/<name>/`, **automatically running `spechatch`'s Layer 1 security checks before writing anything to disk**, recording `.spechatch-source.json` provenance metadata, and syncing into all configured IDEs (`antigravity`, `cursor`, `claude`, `codex`, `copilot`).

## 2. Scope & Non-Goals

### In Scope
- Config schema extension in `src/spechatch/config.py`:
  - Add `marketplaces: list[str] = Field(default_factory=list)` to `AgentsConfig` (entries may be GitHub repo slugs like `"owner/repo"`, `"owner/repo@ref"`, or HTTPS JSON marketplace index URLs).
  - Document `agents.marketplaces` in `docs/project-config-reference.md`.
- New module `src/spechatch/agents_market.py` (zero new dependencies; uses stdlib `urllib.request`, `tarfile`, `io`, `json`, `yaml`):
  - Models: `MarketSkillEntry`, `MarketInstallResult`, `MarketError`.
  - **Tarball-based GitHub discovery (`list_market_skills`):** Downloads `https://github.com/{owner}/{repo}/archive/{ref}.tar.gz` (trying `main`, then `master` when `ref` is omitted) to avoid GitHub's 60 req/hr unauthenticated REST API rate limit; rejects unsafe tar members (path traversal `..`, absolute paths, symlinks); discovers every `**/SKILL.md` and parses YAML frontmatter `name` & `description`.
  - **Open JSON marketplace index support:** Supports both `{"skills": [...]}` and Claude Code-compatible `{"plugins": [...]}` JSON index schemas.
  - **Search (`search_market_skills`):** Queries across `--source` overrides or `config.agents.marketplaces` with case-insensitive keyword matching against `name`, `description`, and `source`.
  - **Automatic pre-install security scan (`scan_skill_files`):** Reuses Layer 1 `secrets` and `ai-rules` detectors (hidden Unicode bidi/zero-width/tag characters, hardcoded secrets, `curl|sh` / `wget|bash` pipes) on all downloaded text files **before** installing; blocks installation on `critical` or `high` findings unless `force=True`.
  - **Install (`install_market_skill`):** Writes skill files to `<pack_dir>/skills/<name>/` (default `.spechatch/packs/skills/<name>/`), records `.spechatch-source.json` (`source`, `ref`, `rel_path`, `installed_at`), adds `<name>` to `agents.skills` in `spechatch.project.yml` when missing, and optionally runs `sync_agent_assets()` when `sync=True`.
  - **Update (`update_market_skills`):** Re-fetches installed skills containing `.spechatch-source.json` (all or a single named skill), re-runs the pre-install security scan, updates files in place, and optionally re-syncs IDE targets.
- CLI subcommands under `spechatch agents market` in `src/spechatch/cli.py` and `src/spechatch/manpage.py`:
  - `spechatch agents market list <source> [--ref REF] [--json]`
  - `spechatch agents market search <query> [--source SOURCE ...] [--json]`
  - `spechatch agents market install <source> [skill_name] [--ref REF] [--force] [--sync] [--json]`
  - `spechatch agents market update [skill_name] [--force] [--sync] [--json]`
- Documentation updates in `README.md`, `docs/project-config-reference.md`, `docs/ai-agents-and-mcp.md`, and regenerated `docs/cli-reference.md`.
- Offline unit tests in `tests/test_agents_market.py` using in-memory `.tar.gz` and JSON index fixtures.

### Out of Scope
- Scraping proprietary HTML/Cloudflare-gated third-party marketplace websites.
- Executing arbitrary install scripts shipped inside third-party skill packages.

## 3. Acceptance Criteria (EARS)

- [x] **AC-1:** **GIVEN** a GitHub repository tarball (or JSON marketplace index) containing one or more `SKILL.md` directories, **WHEN** `spechatch agents market list <source>` (or `--json`) runs, **THEN** it lists every discovered skill with its `name`, `description`, and relative path without hitting GitHub REST API rate limits.
- [x] **AC-2:** **GIVEN** a clean skill in a GitHub tarball, **WHEN** `spechatch agents market install <source> <skill_name> --sync` runs, **THEN** it extracts the skill into `.spechatch/packs/skills/<skill_name>/`, writes `.spechatch-source.json` provenance metadata, registers the skill in `spechatch.project.yml`, and syncs it into configured IDE targets.
- [x] **AC-3:** **GIVEN** a malicious skill containing hidden Unicode bidirectional override characters (`U+202E`) or a leaked secret, **WHEN** `spechatch agents market install <source> <skill_name>` runs without `--force`, **THEN** the pre-install security scan blocks installation (writing nothing to `.spechatch/packs/`) and exits `1`; passing `--force` overrides the block.
- [x] **AC-4:** **GIVEN** configured `agents.marketplaces` and an installed skill with `.spechatch-source.json`, **WHEN** `spechatch agents market search <query>` and `spechatch agents market update` run, **THEN** search returns matching skills across sources, update re-fetches and re-scans installed skills cleanly, and `make check` + `spechatch verify` pass with 0 issues.

## 4. Edge Cases, Empty States & Error Handling

- **Tarball path traversal / symlinks:** Any tar entry with `..`, leading `/`, or symlink/hardlink type is skipped/rejected to prevent zip-slip attacks.
- **Ambiguous multi-skill repo install:** If a repository contains multiple skills and `skill_name` is omitted, `install` fails cleanly listing the available skill names.
- **Network / HTTP errors:** Wrapped in `MarketError` with clear `stderr` messaging and exit code `1`.
- **Empty `agents.marketplaces` on `search` without `--source`:** Returns an actionable hint telling the user to pass `--source owner/repo` or configure `agents.marketplaces` in `spechatch.project.yml`.

## 5. Clarifications / Open Questions

None — all requirements are clear and self-contained.
