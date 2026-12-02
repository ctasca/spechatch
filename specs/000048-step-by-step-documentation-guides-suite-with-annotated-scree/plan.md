# 000048 — Plan

1. **Sanitize & copy curated screenshots (`docs/images/`)**:
   - Copy 9 clean PNGs (`human-checkpoint.png`, `roadmap-preview.png`, `spec-example.png`, `agents-catalog.png`, `mcp-server-tools.png`, `agent-sdd-workflow.png`, `incubator-db-tables.png`, `incubator-spec-ledger.png`, `incubator-test-ingest.png`) from `spechatch-screenshots/` to `docs/images/`.
   - Crop top 24px tmux bar from `man-page-agents.png` and mask the Teams organization footer in `teams-webhook-cards.png`, then visually inspect both with `read_file`.
   - Add `spechatch-screenshots/` to `.gitignore`.
2. **Author the 5 guides (`docs/*.md`)**:
   - `docs/methodology-and-philosophy.md` — Why SDD solves team/agent sync, software engineering thinking at the core of every spec, always human-in-the-loop (`human` vs `agent`/`ci` keys & checkpoints), architecture blueprinting (`spechatch create blueprint` + custom templates), BDD `GIVEN / WHEN / THEN` living documentation, `specdriven.ai` + TDD + BDD roots, and canonical `Makefile`/`justfile` command entrypoints.
   - `docs/getting-started.md` — Install, `init --scan`, `constitute --scan`, `create blueprint`, `new`, `promote`, `test`, `verify`, `roadmap sync`, `changelog`, `version`, `doctor`, `completion`, `man`, `create makefile`/`justfile`.
   - `docs/ai-agents-and-mcp.md` — 3-tier skills/rules catalog, multi-IDE sync (Antigravity, Cursor, Claude Code, Codex, Copilot), Tier 3 custom `.spechatch/packs/`, project-specific `.spechatch/templates/` overrides, native MCP server (`15` tools + `3` resources), `SPECHATCH_INCUBATOR_AUTO_SYNC`.
   - `docs/incubator-setup.md` — Server/operator-only `SPECHATCH_DATABASE_URL` security boundary, Neon/MySQL/SQLite DB setup, `spechatch incubator init` + Docker build/run (`--env-file`), `spechatch admin init`, `spechatch incubator user|key|project|member|audit`, developer workstation setup (`URL` + `API_KEY` only), RBAC roles, `bootstrap`, `test run --remote`, `version bump --remote`.
   - `docs/webhooks-and-notifications.md` — Event catalog, `spechatch webhook add|update|test|toggle|deliveries|delete`, Slack/Discord/Teams built-in cards, custom JSON/Markdown templates, HMAC-SHA256 verification.
   - `docs/cli-reference.md` — Exhaustive CLI reference of all 34 top-level commands, every nested subcommand, flag, option, choice, example, file, and exit code generated directly from `build_parser()` and `COMMAND_DOCS` (`manpage.py`).
3. **Wire links & automated integrity tests**:
   - Add Documentation Guides section to `README.md` (with `methodology-and-philosophy.md` first).
   - Add tests in `tests/test_readme_docs.py` checking all 5 guides, `README.md` links, `.gitignore`, and every `images/*.png` reference (`>= 11`).
