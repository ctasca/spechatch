# 000019 — Technical Plan

## 1. Architecture & Modules

- **`src/spechatch/settings.py`**:
  - Add `author: str | None = None` to `SpechatchSettings` and `_OptionalSettingsFields`.
- **`src/spechatch/cli.py`**:
  - In `_cmd_new`, resolve `effective_author`:
    - `raw_author = args.author if args.author is not None else load_settings(cwd=cwd, global_env=global_env).author`
    - `authors = [raw_author.strip()] if raw_author and raw_author.strip() else []`
  - Update `--author` help text in `build_parser()` to note `(defaults to SPECHATCH_AUTHOR if set)`.
- **`src/spechatch/mcp_server.py`**:
  - In `SpechatchMCPToolset.new_spec`, resolve `raw_author = author if author is not None else load_settings(cwd=self.cwd, global_env=self.global_env).author` and strip/filter empty strings.
- **`src/spechatch/manpage.py`**:
  - Add `"author"` entry to `_ENV_DESCRIPTIONS`.
- **`.env.example` & `README.md`**:
  - Add `SPECHATCH_AUTHOR` under Client / Developer Machine Settings in `.env.example` and in the `SPECHATCH_*` reference table in `README.md`.

## 2. Data Contracts & Dependencies

- Zero new dependencies.
- Environment variable: `SPECHATCH_AUTHOR` (and project-prefixed `SPECHATCH_<SECRET_PREFIX>_AUTHOR`).

## 3. Test Strategy

- `tests/test_default_author.py`:
  - `load_settings()` resolves `SPECHATCH_AUTHOR` and `SPECHATCH_<PREFIX>_AUTHOR` across env, local `.spechatch/.env`, and global `.env` layers.
  - `spechatch new` auto-populates `authors:` from `SPECHATCH_AUTHOR`, overrides with `--author`, and omits `authors:` when whitespace/unset.
  - `SpechatchMCPToolset.new_spec` auto-populates `authors:` from `SPECHATCH_AUTHOR` and allows explicit override.
  - `spechatch man --raw` includes `SPECHATCH_AUTHOR`.
- `tests/test_readme_docs.py`:
  - Automatically verifies `SPECHATCH_AUTHOR` appears in both `README.md` and `.env.example`.
