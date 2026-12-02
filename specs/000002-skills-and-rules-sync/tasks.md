# 000002 — Atomic Tasks

- [x] **T1 — Implement skill & rule renderers in `src/spechatch/agents.py`:** Bundled `spechatch-driven-development`, `spechatch-context`, `spechatch-sync-cursor` skills, rule packs (`spechatch-core`, `gitflow`, `quality-gate`, `release`), and `spechatch-command-entrypoints.md`.
- [x] **T2 — Implement non-destructive syncer, diff/status inspection, and Cursor mirror in `src/spechatch/agents.py`:** `sync_skills`, `sync_rules`, `list_skills`, `list_rules` with `<!-- managed-by: spechatch -->`, `--dry-run`, `--diff`, `--force`, and `.cursor/rules/*.mdc` mirror + prune.
- [x] **T3 — Wire CLI subcommands in `src/spechatch/cli.py`:** `spechatch skills list|sync`, `spechatch rules list|sync`, and `spechatch agents list|sync`.
- [x] **T4 — Write unit & CLI tests:** `tests/test_agents_sync.py` and `tests/test_cli_skills_rules.py`.
- [x] **T5 — Dogfood & retire duplicate skill:** Run `uv run spechatch agents sync` on this repo, remove `.agents/skills/sync-rules-to-cursor/`, and verify `make check` passes with 0 issues.
