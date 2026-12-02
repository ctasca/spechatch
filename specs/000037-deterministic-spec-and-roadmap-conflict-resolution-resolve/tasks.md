# 000037 — Atomic Tasks

- [x] **T1 — Implement `src/spechatch/resolve.py`:** Add `ResolveReport`, prose conflict detection, deterministic duplicate spec ID renumbering (with `--keep` and `--dry-run`), and `ROADMAP.md` conflict regeneration.
- [x] **T2 — Wire `spechatch resolve` CLI, man page, and README:** Register `resolve` in `LOCAL_COMMANDS` and `cli.py`, add `CommandDoc` in `manpage.py`, and document in `README.md`.
- [x] **T3 — Tests & verification:** Add `tests/test_resolve.py` covering all ACs (`AC-1`–`AC-7`), run `make format`, `make test`, `make typecheck`, and `spechatch verify`.
