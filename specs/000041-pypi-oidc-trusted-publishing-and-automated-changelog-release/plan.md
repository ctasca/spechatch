# 000041 — Technical Plan

1. Refactor `.github/workflows/release.yml` into `build` → `publish-pypi` → `github-release` with least-privilege permissions and Node 24-native actions (`actions/checkout@v7`, `astral-sh/setup-uv@v10.4.0`, `actions/upload-artifact@v7.0.2`, `actions/download-artifact@v8.0.2`, `softprops/action-gh-release@v3`).
2. Add tag-vs-`pyproject.toml` version parity guard and `spechatch changelog --version` release-notes generation in `build`.
3. Update `tests/test_ci_and_packaging.py` to assert the multi-job PyPI OIDC workflow contract.
