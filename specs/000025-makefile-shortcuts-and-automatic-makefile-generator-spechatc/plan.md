# 000025 — Technical Plan

## 1. Architecture & Modules

- **`src/spechatch/makefile_gen.py`** (new module):
  - `MANAGED_BEGIN = "# --- spechatch:begin ---"`
  - `MANAGED_END = "# --- spechatch:end ---"`
  - `MakefileGenError(Exception)`
  - `detect_spechatch_runner(cwd: Path) -> str`
  - `render_makefile_block(*, runner: str, include_incubator: bool = True) -> str`
  - `create_makefile(cwd: Path, *, directory: str | None = None, output_path: str | None = None, runner: str | None = None, include_incubator: bool = True, append: bool = False, force: bool = False) -> tuple[Path, str]`
- **`src/spechatch/cli.py`**:
  - Register `makefile` subparser under `create_sub` (`spechatch create makefile [--dir PATH] [--output PATH] [--runner CMD] [--local-only] [--append] [--force]`).
  - Extend `_cmd_create()` to handle `args.subcommand == "makefile"`.
- **`Makefile`**:
  - Dogfood `spechatch create makefile --append --runner "uv run --all-extras spechatch"` on this repository's `Makefile` and mention `make sh-help` in `make help`.
- **`README.md`**:
  - Document `spechatch create makefile` under `spechatch create`.

## 2. Data Contracts & Dependencies

- Zero new dependencies (Python stdlib only).

## 3. Test Strategy

- `tests/test_create_makefile.py`:
  - Standalone creation, TAB recipe verification, runner auto-detection (`uv run spechatch` vs `spechatch`), `--runner` override.
  - `--local-only` excludes incubator targets.
  - Overwrite protection without `--force`/`--append`.
  - `--append` preserves existing targets and updates idempotently on second run.
  - Malformed begin/end markers raise `MakefileGenError`.
  - Live `make -f <tmp_makefile> sh-help` check when `make` is available on `PATH`.
