# 000090 — Atomic Tasks

- [x] **T1 — Draft spec scaffolding engine (`src/spechatch/hatch.py`):** Implement `HatchedSpecResult`, `HatchRunReport`, idempotent `hatched_from` detection, enriched `specification.md`/`plan.md` renderers, and `hatch_candidates()` with `sync_roadmap()`.
- [x] **T2 — CLI flags, interactive picker & docs (`src/spechatch/cli.py`, `src/spechatch/manpage.py`, `docs/cli-reference.md`, `README.md`):** Add `--write`, `--all`, `-i`/`--interactive`, `--force`, `--epic`, `--lang` to `spechatch hatch` and update docs.
- [x] **T3 — Scaffolding regression tests (`tests/test_hatch_scaffolding.py`):** Verify `spechatch inspect` conformance, `spechatch clarify` markers, `tests.paths` linking, idempotent skip, `--force`, `--dry-run`, and `-i` selection.
- [x] **T4 — Finalize, verify & sync Incubator:** Mark `000090` `done`, bump `0.81.0` → `0.82.0`, run MCP `spechatch_roadmap_sync` & `spechatch_test_run`, run `make check` and `spechatch verify`, and merge into local `develop` with `(spec 000090, v0.82.0)` / `(v0.82.0)`.
