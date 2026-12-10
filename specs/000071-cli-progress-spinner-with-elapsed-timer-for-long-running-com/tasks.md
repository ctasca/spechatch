# Tasks — 000071: CLI Progress Spinner with Elapsed Timer

- [x] **T-1:** Implement `src/spechatch/spinner.py` (`Spinner`, `should_enable_spinner`, `cli_spinner`).
- [x] **T-2:** Add `no_spinner: bool = False` (`SPECHATCH_NO_SPINNER`) to `src/spechatch/settings.py` and document in `.env.example` and `README.md`.
- [x] **T-3:** Wire `cli_spinner(...)` into long-running commands in `src/spechatch/cli.py` (`agents market`, `test`, `security scan`, `verify --run-linked`, `roadmap sync --remote`, `sync`, `doctor`, `healthcheck`).
- [x] **T-4:** Add comprehensive unit & CLI tests in `tests/test_spinner.py` covering `AC-1` through `AC-5`.
- [x] **T-5:** Run `make format`, `make typecheck`, `make test`, then (after user confirmation) `make check` and `spechatch verify`.
