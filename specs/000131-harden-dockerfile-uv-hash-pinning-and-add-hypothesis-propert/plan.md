# 000131 — Technical Plan

## 1. Architecture & Modules

### 1.1 Dockerfile & Incubator Init Hash Pinning
- **`Dockerfile`:** Replace `RUN pip install --no-cache-dir uv==0.10.4` with a POSIX `printf ... | pip install --no-cache-dir --require-hashes -r /dev/stdin` block pinning `uv==0.10.4` with all 12 official PyPI SHA-256 digests (Linux `manylinux`/`musllinux` wheels + `tar.gz` sdist).
- **`src/spechatch/incubator_init.py`:** Add `_PINNED_UV_HASHES: tuple[str, ...]` and `_render_uv_install_block()` helper so `render_incubator_dockerfile()` emits the exact same hash-pinned `RUN` block as the root `Dockerfile`, keeping `spechatch incubator init` self-contained with zero extra files to scaffold.

### 1.2 Property-Based Fuzz Testing (`hypothesis`)
- **`pyproject.toml` & `uv.lock`:** Add `hypothesis` to the `dev` dependency group using `uv add --dev hypothesis` (after explicit user confirmation per `.agents/rules/always-uv-add.md`).
- **`tests/test_fuzz_parsers.py`:** Create a dedicated property-based fuzzing test module using `hypothesis` (`@given`, `@settings(max_examples=50, deadline=None)`, `strategies as st`) covering:
  - `spechatch.specs.parse_frontmatter(text)` — arbitrary text and `---`-delimited strings never crash; always returns `(dict | None, str)`.
  - `spechatch.specs.slugify(title)` — arbitrary Unicode strings always return lowercase ASCII-safe slug matching `^[a-z0-9-]*$` (or fallback).
  - `spechatch.links.normalize_link_url(url)` & `find_unsafe_link_issues(url)` — arbitrary strings never crash; `find_unsafe_link_issues` always returns `list[str]`.
  - `spechatch.links.parse_external_link(raw_url)` — arbitrary strings either return a valid `ExternalLink` or raise `ValueError` (never unexpected crashes).
  - `spechatch.search.tokenize(text)` & `_parse_markdown_sections(raw_text, rel_path)` — arbitrary Markdown/Unicode text never crashes and returns valid token/section lists.
  - `spechatch.versioning.compute_next_semver(current, target)` — arbitrary `(major, minor, patch)` triples with `"patch" | "minor" | "major"` always produce strictly increasing valid SemVer strings.

## 2. Data Contracts & Dependencies

- **New dev-only dependency:** `hypothesis` (added via `uv add --dev hypothesis`; zero runtime dependency impact).
- **MCP surface:** Unchanged (11 `full` / 5 `core` tools).
- **Environment variables / settings:** Unchanged.

## 3. Test Strategy

- `tests/test_supply_chain_and_governance.py`: Update `test_dockerfile_pins_all_images_by_sha256_digest` and `test_incubator_init_dockerfile_matches_root_dockerfile_pins` to verify `--require-hashes`, `--hash=sha256:<64-hex>`, and full multi-line `RUN` block parity between root `Dockerfile` and `render_incubator_dockerfile()`.
- `tests/test_incubator_init.py`: Update `test_incubator_init_creates_dockerfile_and_dockerignore` to assert `--require-hashes` and `--hash=sha256:`.
- `tests/test_fuzz_parsers.py`: New Hypothesis property-based fuzz suite linked in `000131` frontmatter `tests.files`.
- Quality gates: `make lint`, `make typecheck`, `spechatch_security(mode="audit")`, and `spechatch_test_run(remote=True)`.
