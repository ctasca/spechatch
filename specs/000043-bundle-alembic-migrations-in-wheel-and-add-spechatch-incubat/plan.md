# 000043 — Technical Plan

1. Move `migrations/` to `src/spechatch/incubator/migrations/` via `git mv` (so Git history is preserved).
2. Update `alembic.ini`, `src/spechatch/incubator/database.py` (`get_alembic_config()`), and `Dockerfile` (remove redundant `COPY migrations ./migrations`).
3. Create `src/spechatch/incubator_init.py` with `IncubatorInitError`, `IncubatorInitResult`, `render_incubator_dockerfile()`, `render_incubator_dockerignore()`, and `init_incubator_docker()`.
4. Wire `spechatch incubator init [--path DIR] [--filename NAME] [--version VER] [--force]` in `src/spechatch/cli.py` (`INCUBATOR_COMMANDS`), `src/spechatch/manpage.py` (`COMMAND_DOCS`), and `README.md`.
5. Add `tests/test_incubator_init.py` and update `tests/test_incubator_migrations.py` & `tests/test_ci_and_packaging.py`.
