# Tasks — 000072: Interactive CLI Status Cockpit (`spechatch status`)

- [x] **T-1:** Implement `src/spechatch/status_view.py` (typed `StatusSnapshot` models, `build_status_snapshot`, and `render_status_cockpit`, `render_status_board`, `render_status_graph` with ANSI color + ASCII fallback).
- [x] **T-2:** Wire `spechatch status` (`--board`, `--graph`, `--epic`, `--recent`, `--remote`/`--local`, `--no-color`, `--json`) into `src/spechatch/cli.py`.
- [x] **T-3:** Add `"status"` documentation to `src/spechatch/manpage.py`, regenerate `docs/cli-reference.md`, and update `README.md`.
- [x] **T-4:** Add comprehensive tests in `tests/test_status_cli.py` covering `AC-1` through `AC-5`.
- [x] **T-5:** Run `make format`, `make typecheck`, `make test`, then (after user confirmation) `make check` and `spechatch verify`.
