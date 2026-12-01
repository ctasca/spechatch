# 000039 — Technical Plan

1. Add MIT `LICENSE` at repo root.
2. Update `pyproject.toml` with real description, `license = "MIT"`, `authors = [{ name = "Carlo Tasca" }]`, `keywords`, `classifiers`, and `[project.urls]`.
3. Create `.github/workflows/ci.yml` (multi-OS matrix: `ubuntu-latest`, `macos-latest`, `windows-latest`, using `astral-sh/setup-uv@v5`).
4. Create `.github/workflows/release.yml` (tag `v*.*.*` → verify → `uv build` → `softprops/action-gh-release@v2`).
5. Add CI & License badges to `README.md`.
6. Add `tests/test_ci_and_packaging.py` and run `make format`, `make test`, `make typecheck`.
