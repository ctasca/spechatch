# 000108 — Atomic Tasks

- [x] **T1 — Flip Default & Update `spechatch serve` (`src/spechatch/settings.py`, `src/spechatch/cli.py`):** Set `SpechatchSettings.auth_enabled = True`, make `--allow-insecure-open-mode` explicitly disable auth with a stderr warning, keep `--auth` override and non-loopback refusal intact, and update CLI help text.
- [x] **T2 — Sync Docs & CLI Reference (`.env.example`, `README.md`, `SECURITY.md`, `docs/incubator-setup.md`, `src/spechatch/manpage.py`, `docs/cli-reference.md`):** Document secure-by-default auth and regenerate `docs/cli-reference.md`.
- [x] **T3 — Update & Expand Tests (`tests/test_settings.py`, `tests/test_incubator_security_and_settings.py`):** Cover AC-1 through AC-5 and verify zero regressions across the full test suite.
- [x] **T4 — Verify & Sync:** Run `spechatch_verify`, sync `specs/ROADMAP.md`, bump minor version (`0.98.0`), and run `make check` (after confirmation).
