# 000126 — Technical Plan

## 1. Architecture & Modules

Configuration, CI/CD workflow, container, and governance updates (zero runtime Python changes):

- **`.github/workflows/ci.yml`**
  - Pin `actions/checkout` (`3d3c42e5aac5ba805825da76410c181273ba90b1 # v7`) and `astral-sh/setup-uv` (`36300bab3f61b84e19f32b6bd26b7897f3c7e951 # v10.4.2`).
- **`.github/workflows/release.yml`**
  - Pin `actions/checkout`, `astral-sh/setup-uv`, `actions/upload-artifact` (`cf430e030ddbb5b0abf93d22962f4752f3646cd9 # v7.0.2`), `actions/download-artifact` (`9000827ccba6bdab643e8b6fd33ac0654aef8333 # v8.0.2`), and `softprops/action-gh-release` (`b8fc24e13ab96efed5a0dd7ec0e96411a26065e3 # v3`).
  - Add SLSA build provenance attestation step using `actions/attest-build-provenance@e8998f949152b193b063cb0ec769d69d929409be # v2` in `build` (with `id-token: write`, `attestations: write`, `contents: read`).
  - Replace `uv publish` in `publish-pypi` with `pypa/gh-action-pypi-publish@7245906fb61fa33a13554f9d5fb856fe61758086 # release/v1` (preserving OIDC `id-token: write`).
- **`.github/workflows/codeql.yml`** (new)
  - Weekly + push/PR (`main`, `develop`) CodeQL SAST workflow for `python` and `javascript-typescript`, using SHA-pinned `actions/checkout` and `github/codeql-action/init` + `analyze` (`107d1bed955603d0450c957e04541fd3660ec063 # v3`) with minimal `permissions: { actions: read, contents: read, security-events: write }`.
- **`Dockerfile`**
  - Pin `FROM python:3.11-slim@sha256:d53230baf257e695b3d3096b8bfe47bb24ebde171eb74b9d3c5164cf017849cf`.
  - Replace `RUN pip install --no-cache-dir uv` with `COPY --from=ghcr.io/astral-sh/uv:0.10.4@sha256:4cac394b6b72846f8a85a7a0e577c6d61d4e17fe2ccee65d9451a8b3c9efb4ac /uv /uvx /bin/`.
- **`README.md`, `AGENTS.md`, `GOVERNANCE.md`, `SUPPORT.md`, `.github/CODEOWNERS`**
  - Add OpenSSF Best Practices badge (`18542`) to `README.md`.
  - Author concise, accurate `AGENTS.md`, `GOVERNANCE.md`, `SUPPORT.md`, and `.github/CODEOWNERS`.

## 2. Data Contracts & Dependencies

- Zero new runtime Python dependencies.
- All GitHub Actions and Docker images pinned to immutable cryptographic digests.

## 3. Test Strategy

- **`tests/test_supply_chain_and_governance.py`** (new):
  - Parse all `.github/workflows/*.yml` files via `yaml.safe_load`, assert every `uses:` matches `^[^@]+@[0-9a-f]{40}$`, assert `codeql.yml` covers `python` and `javascript-typescript`, assert `release.yml` includes `actions/attest-build-provenance` and `pypa/gh-action-pypi-publish`.
  - Assert `Dockerfile` pins every `FROM` and `COPY --from=` with `@sha256:[0-9a-f]{64}` and contains no `pip install`.
  - Assert `README.md` contains the OpenSSF Best Practices badge (`18542`) and `AGENTS.md`, `GOVERNANCE.md`, `SUPPORT.md`, and `.github/CODEOWNERS` exist and are non-empty.
