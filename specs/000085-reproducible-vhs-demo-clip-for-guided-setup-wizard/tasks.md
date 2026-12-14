# 000085 — Atomic Tasks

- [x] **T1 — Author VHS tape script:** Create `media/clips/setup-wizard/clip8-setup-wizard.tape` exercising interactive `spechatch setup` (including Architecture Blueprint), `spechatch setup summarize`, and `spechatch status` in `/tmp/acme-service`.
- [x] **T2 — Render & inspect media:** Run `vhs media/clips/setup-wizard/clip8-setup-wizard.tape` to generate `.gif` and `.mp4` and visually inspect keyframes.
- [x] **T3 — Embed clip in `docs/getting-started.md`:** Add the relative GIF embed near the top of `docs/getting-started.md`.
- [x] **T4 — Add integrity tests & verify gates:** Add assertions in `tests/test_readme_docs.py`, sync & ingest via MCP (`spechatch_roadmap_sync`, `spechatch_test_run`), bump patch version (`0.77.2`), and confirm `make check` before committing.
