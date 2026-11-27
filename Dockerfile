# Stateless non-root spechatch Incubator container (connects to Neon / external PostgreSQL)
FROM python:3.11-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    UV_NO_DEV=1

WORKDIR /app

# Install uv
COPY --from=ghcr.io/astral-sh/uv:latest /uv /uvx /usr/local/bin/

# Copy project manifests and migrations
COPY pyproject.toml uv.lock README.md alembic.ini ./
COPY migrations ./migrations
COPY src ./src

# Install package with [incubator] extra into system virtualenv
RUN uv sync --frozen --extra incubator

# Run as non-root user
RUN useradd --create-home --shell /bin/bash spechatch \
    && chown -R spechatch:spechatch /app
USER spechatch

EXPOSE 8787

CMD ["uv", "run", "--no-sync", "--extra", "incubator", "spechatch", "serve", "--host", "0.0.0.0", "--port", "8787"]
