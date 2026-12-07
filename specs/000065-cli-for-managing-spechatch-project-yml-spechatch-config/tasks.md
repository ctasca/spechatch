# Tasks — 000065: CLI for Managing `spechatch.project.yml` (`spechatch config`)

- [x] **T-1:** Create `src/spechatch/config_ops.py` with dot-path resolution, strict Pydantic model field validation (`find_unknown_keys`, `validate_target_path`), CLI value coercion, and `get`/`set`/`add`/`remove`/`unset`/`validate` operations.
- [x] **T-2:** Wire `spechatch config` (`show`, `get`, `set`, `add`, `remove`, `unset`, `validate`, `path`) into `src/spechatch/cli.py`.
- [x] **T-3:** Add `"config"` documentation to `src/spechatch/manpage.py`, regenerate `docs/cli-reference.md`, and add `spechatch config` to `README.md`.
- [x] **T-4:** Add unit and CLI integration tests in `tests/test_config_cli.py` covering `AC-1` through `AC-7`.
- [x] **T-5:** Run `make format`, `make typecheck`, `make test`, then (after user confirmation) `make check` and `spechatch verify`.
