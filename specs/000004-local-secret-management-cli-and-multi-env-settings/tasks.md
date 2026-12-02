# 000004 — Atomic Tasks

- [x] **T1 — Implement `src/spechatch/secrets.py`:** `.env` parser/writer, key normalization, `chmod 0600`, `.gitignore` guard, masking, and `put`/`edit`/`get`/`list`/`delete` operations.
- [x] **T2 — Update `src/spechatch/settings.py`:** Add `api_key`, `table_prefix`, `auth_enabled`, `effective_api_key`, and multi-file `.env` precedence (`env > .spechatch/.env > .env > ~/.config/spechatch/.env`).
- [x] **T3 — Wire CLI subcommands in `src/spechatch/cli.py`:** `spechatch secret put|edit|get|list|delete` with `getpass` fallback and `--local` / `--global` / `--reveal`.
- [x] **T4 — Write unit & CLI tests:** `tests/test_secrets.py`, `tests/test_cli_secret.py`, and expand `tests/test_settings.py`.
- [x] **T5 — Verify & sync roadmap:** Run `uv run spechatch test`, `uv run spechatch roadmap sync`, and `make check`.
