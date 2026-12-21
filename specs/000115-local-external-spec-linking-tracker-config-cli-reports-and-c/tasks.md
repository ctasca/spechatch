# 000115 — Atomic Tasks

- [x] **T1 — ExternalLink model & 13-provider parser:** Create `src/spechatch/links.py` with `ExternalLink`, URL/shorthand parsing for all 13 providers (including GitHub Projects) + `custom`, unsafe URL/secret detection, and idempotent frontmatter add/remove/query helpers.
- [x] **T2 — Tracker config & SpecFrontmatter integration:** Add `TrackerConfig` + `trackers:` to `src/spechatch/config.py`, wire `links:` on `SpecFrontmatter`/`SpecRecord` in `src/spechatch/specs.py`.
- [x] **T3 — CLI (`spechatch link`, `spechatch new --link`) & manpage:** Wire `spechatch link add|remove|list`, `--link` on `spechatch new`, `LOCAL_COMMANDS`, and `src/spechatch/manpage.py`.
- [x] **T4 — Surface integrations:** Integrate `links:` into `roadmap.py`, `roadmap_summary.py`, `understand.py`, `search.py`, `changelog.py`, `verify.py`, `security_audit.py`, `attest.py`, and `mcp_server.py` (`spechatch_context`).
- [x] **T5 — Core skill `spechatch-link-spec` (5 locales) & docs:** Register `spechatch-link-spec` in `src/spechatch/agents.py`, update `.gitignore` (`!.agents/skills/spechatch-link-spec/`), sync the skill, and update `docs/cli-reference.md` + `docs/project-config-reference.md`.
- [x] **T6 — Tests & verification:** Add `tests/test_links_and_cli.py` and `tests/test_links_surfaces.py`, run `spechatch_test_run(remote=True)`, `spechatch verify`, and user-confirmed `make check`.
