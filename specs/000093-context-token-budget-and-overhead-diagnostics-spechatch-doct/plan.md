# Plan — 000093: Context Token Budget & Overhead Diagnostics (`spechatch doctor --tokens`)

## 1. Architecture & Modules

- **`src/spechatch/doctor.py`:**
  - Add `TokenBreakdownItem` and `TokenBudgetReport` Pydantic models and attach `token_budget: TokenBudgetReport | None = None` to `DoctorReport`.
  - Add `_estimate_tokens(chars: int) -> int` (`0` if `chars <= 0` else `max(1, round(chars / 4))`).
  - Add `compute_token_budget(cwd, *, config, settings, budget_limit=4000) -> TokenBudgetReport` and `_check_tokens(budget) -> DoctorCheck`.
  - Extend `run_doctor(..., include_tokens: bool = False, token_budget: int = 4000)` so `--tokens` is strictly opt-in and backward-compatible.
  - Add `render_token_budget_table(budget: TokenBudgetReport) -> str` for crisp terminal output.
- **`src/spechatch/cli.py`:**
  - Add `--tokens` and `--token-budget` options to the `doctor` subparser.
  - Pass `include_tokens=bool(args.tokens)` and `token_budget=args.token_budget` in `_cmd_doctor()`, validate `token_budget >= 1`, and print `render_token_budget_table(report.token_budget)` when `--tokens` is set in non-JSON mode.
- **`src/spechatch/manpage.py`, `docs/cli-reference.md`, `README.md`:**
  - Document `spechatch doctor --tokens` and `--token-budget` and regenerate `docs/cli-reference.md`.

## 2. Data Contracts & Dependencies

- `TokenBreakdownItem(layer: str, count: int, chars: int, est_tokens: int, note: str = "")`
- `TokenBudgetReport(items: list[TokenBreakdownItem], always_on_tokens: int, mcp_profile: str, mcp_tokens: int, total_session_tokens: int, core_mcp_tokens: int | None, full_mcp_tokens: int | None, budget_limit: int, exceeded: bool)`
- Zero new third-party dependencies (reuses stdlib `json`, `pathlib`, `pydantic`, and optional `spechatch.mcp_server.create_mcp_server`).

## 3. Test Strategy

- Add regression tests in `tests/test_doctor_and_cli_auto_sync.py` covering AC-1 through AC-5:
  - AC-1: `spechatch doctor --tokens --skip-remote` prints the token breakdown table and `tokens` check.
  - AC-2: `spechatch doctor --tokens --skip-remote --json` validates `token_budget` via `TokenBudgetReport.model_validate(...)`.
  - AC-3: Exceeding `--token-budget` emits `status="warn"` and fails under `--strict`.
  - AC-4: Default `spechatch doctor --skip-remote` (without `--tokens`) preserves backward compatibility (`token_budget is None`).
  - AC-5: Simulated missing `mcp` extra degrades cleanly without `ImportError`.
- Run `make check` (`ruff`, `mypy`, `pytest`) and `spechatch verify`.
