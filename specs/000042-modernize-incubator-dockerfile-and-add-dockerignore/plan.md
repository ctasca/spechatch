# 000042 — Technical Plan

1. Update `Dockerfile` with `LICENSE` copy, layered `uv sync --frozen --extra incubator --extra mysql`, `UV_COMPILE_BYTECODE=1`, `/app/.venv/bin` on `PATH`, non-root `USER spechatch`, direct `CMD ["spechatch", "serve", ...]`, and stdlib `HEALTHCHECK` on `/health`.
2. Add `.dockerignore` excluding VCS, virtualenvs, secrets, tests, specs, and caches.
3. Add `test_dockerfile_and_dockerignore_are_up_to_date` in `tests/test_ci_and_packaging.py`.
