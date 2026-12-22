# 000122 — Atomic Tasks

- [x] **T1 — Build enterprise zero-XSS `board.html`, `board.css`, and `board.js`:** Implement Kanban Board (dual status + kind color coding, collapsible Done, KPI strip), layered SVG Dependency Graph (pan/zoom, hover lineage), Decisions view, slide-out inspector drawer, and live SSE auto-updates.
- [x] **T2 — Implement `board_local.py`, `client.py`, and `spechatch board` CLI:** Add `IncubatorClient.create_board_session()`, local offline board builder & `127.0.0.1` server (`--local`), and `spechatch board` CLI subcommand.
- [x] **T3 — Update docs & close Epic `E-0009`:** Regenerate `docs/cli-reference.md`, update `docs/incubator-setup.md` & `README.md`, and mark `000122` + `E-0009` `done`.
- [x] **T4 — Security & CLI tests + verification:** Add `tests/test_board_ui_and_cli.py` (including zero-XSS static scan), bump version (`v0.111.0`), and run single-pass verification.
