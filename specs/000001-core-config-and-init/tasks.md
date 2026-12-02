# 000001 — Atomic Tasks

- [x] **T1 — Add YAML dependency:** Install `pyyaml` (runtime) and `types-pyyaml` (dev) via `uv add`.
- [x] **T2 — Implement `src/spechatch/settings.py`:** `SpechatchSettings` + `get_settings()` + unit tests in `tests/test_settings.py`.
- [x] **T3 — Implement `src/spechatch/config.py`:** Full `ProjectConfig` Pydantic schema, validators, default factory, YAML loader/renderer + unit tests in `tests/test_config.py`.
- [x] **T4 — Implement `src/spechatch/scanner.py`:** Deterministic repo scanner (`pyproject.toml`, `package.json`, `Makefile`, `go.mod`, `Cargo.toml`, `specs/`) + unit tests in `tests/test_scanner.py`.
- [x] **T5 — Implement `src/spechatch/constitution.py` & `src/spechatch/cli.py`:** `spechatch init [--scan]`, `spechatch constitute [--scan]`, `--version`, update `pyproject.toml` script entrypoint + CLI tests in `tests/test_cli_init_constitute.py`.
- [x] **T6 — Dogfood & Verify:** Run `uv run spechatch init --scan` and `uv run spechatch constitute --scan` on `spechatch` itself, verify `make check` passes with 0 issues.
