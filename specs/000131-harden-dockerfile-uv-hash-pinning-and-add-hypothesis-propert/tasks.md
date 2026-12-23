# 000131 — Atomic Tasks

- [x] **T1 — Hash-pin `uv==0.10.4` in `Dockerfile` and `incubator_init.py`:** Replace `pip install --no-cache-dir uv==0.10.4` with `--require-hashes -r /dev/stdin` and verified PyPI SHA-256 digests in both root `Dockerfile` and `src/spechatch/incubator_init.py` (zero `ghcr.io`).
- [x] **T2 — Update supply-chain & incubator-init parity tests:** Update `tests/test_supply_chain_and_governance.py` and `tests/test_incubator_init.py` to assert `--require-hashes`, SHA-256 hashes, and exact root/generated Dockerfile parity.
- [x] **T3 — Add `hypothesis` dev dependency and parser fuzz suite:** Run `uv add --dev hypothesis` (after user confirmation) and create `tests/test_fuzz_parsers.py` covering frontmatter, slugify, link parsing, search tokenization/sections, and SemVer computation.
- [x] **T4 — Run full quality gates and verify `000131`:** Run `make lint`, `make typecheck`, `spechatch_security(mode="audit")`, and `spechatch_test_run(remote=True)`.
