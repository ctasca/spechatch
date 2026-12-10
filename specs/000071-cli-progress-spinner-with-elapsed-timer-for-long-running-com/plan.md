# Implementation Plan — 000071: CLI Progress Spinner with Elapsed Timer

## Architecture & Module Breakdown

1. **`src/spechatch/spinner.py` (new stdlib-only module):**
   - `Spinner` context manager with thread-safe `update(message: str)` method, daemon worker thread (`threading.Event` for immediate stop), Braille vs. ASCII frame selection based on stream encoding, elapsed seconds formatting (`(Ns)`), and clean line-clearing teardown on exit/exception.
   - `should_enable_spinner(*, stream, no_spinner=False) -> bool` checking `isatty()`, `no_spinner`, `CI`, and `TERM=dumb`.
   - `cli_spinner(message: str, *, cwd=None, global_env=None, enabled=True, stream=None) -> Spinner` resolving `load_settings(...).no_spinner` cleanly via `pydantic-settings`.

2. **`src/spechatch/settings.py`, `.env.example`, `README.md`:**
   - Add `no_spinner: bool = False` to `SpechatchSettings` and `no_spinner: bool | None = None` to `_OptionalSettingsFields`.
   - Document `SPECHATCH_NO_SPINNER` in `.env.example` and `README.md`.

3. **`src/spechatch/cli.py`:**
   - Wrap `agents market` (`list`, `search`, `install`, `update`), `test`, `security scan`, `verify --run-linked`, `roadmap sync --remote`, `sync`, `doctor`, and `healthcheck` calls with `cli_spinner(...)`.

4. **`tests/test_spinner.py`:**
   - Tests covering `AC-1` through `AC-5` (fake TTY stream, non-TTY no-op, `SPECHATCH_NO_SPINNER`, `CI=true`, `cp1252` ASCII fallback, exception teardown, and CLI wiring).
