# Stateless non-root spechatch Incubator container
# Supports PostgreSQL (Neon), MySQL/MariaDB, and SQLite via SPECHATCH_DATABASE_URL
FROM python:3.11-slim@sha256:d53230baf257e695b3d3096b8bfe47bb24ebde171eb74b9d3c5164cf017849cf

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    UV_NO_DEV=1 \
    UV_COMPILE_BYTECODE=1 \
    PATH="/app/.venv/bin:$PATH"

WORKDIR /app

# Install exact-pinned uv from PyPI (no external container registry auth required)
RUN pip install --no-cache-dir uv==0.10.4

# Install third-party dependencies first for better Docker layer caching
COPY pyproject.toml uv.lock README.md LICENSE alembic.ini ./
RUN uv sync --frozen --no-install-project --extra incubator --extra mysql

# Copy package source (includes bundled Alembic migrations), then install spechatch into /app/.venv
COPY src ./src
RUN uv sync --frozen --extra incubator --extra mysql

# Run as non-root user
RUN useradd --create-home --shell /bin/bash spechatch \
    && chown -R spechatch:spechatch /app
USER spechatch

EXPOSE 8787

HEALTHCHECK --interval=30s --timeout=5s --start-period=10s --retries=3 \
    CMD ["python", "-c", "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8787/api/spechatch/v1/health', timeout=3)"]

CMD ["spechatch", "serve", "--host", "0.0.0.0", "--port", "8787"]
