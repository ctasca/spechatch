# Stateless non-root spechatch Incubator container
# Supports PostgreSQL (Neon), MySQL/MariaDB, and SQLite via SPECHATCH_DATABASE_URL
FROM python:3.11-slim@sha256:d53230baf257e695b3d3096b8bfe47bb24ebde171eb74b9d3c5164cf017849cf

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    UV_NO_DEV=1 \
    UV_COMPILE_BYTECODE=1 \
    PATH="/app/.venv/bin:$PATH"

WORKDIR /app

# Install exact-pinned, SHA-256 hash-verified uv from PyPI (no external container registry auth required)
RUN printf '%s\n' \
    'uv==0.10.4 \' \
    '  --hash=sha256:82978155e571f2ac3dd57077bd746bfe41b65fa19accc3c92d1f09632cd36c63 \' \
    '  --hash=sha256:c184891b496c5fa04a7e1396d7f1953f52c97a5635636330854ab68f9e8ec212 \' \
    '  --hash=sha256:8437e56a7d0f8ecd7421e8b84024dd8153179b8f1371ca1bd66b79fa7fb4c2c1 \' \
    '  --hash=sha256:7d514b30877fda6e83874ccbd1379e0249cfa064511c5858433edcf697d0d4e3 \' \
    '  --hash=sha256:5b8a2170ecc700d82ed322fa056789ae2281353fef094e44f563c2f32ab8f438 \' \
    '  --hash=sha256:decaf620106efa0d09ca27a8301dd83b8a5371e42649cd2704cfd11fe31af7d7 \' \
    '  --hash=sha256:f7d1035db05ac5b94387395428bdcbfce685f6c8eb2b711b66a5a1b397111913 \' \
    '  --hash=sha256:e754f9c8fd7532a28da7deaa6e400de5e7b459f7846bd5320db215a074fa8664 \' \
    '  --hash=sha256:d419ef8d4fbd5be0af952a60c76d4f6183acb827cc729095d11c63e7dfaec24c \' \
    '  --hash=sha256:ff1c6a465ec035dfe2dfd745b2e85061f47ab3c5cc626eead491994c028eacc6 \' \
    '  --hash=sha256:525dc49a02b78fcd77431f013f2c48b2a152e31808e792c0d1aee4600495a320 \' \
    '  --hash=sha256:b9ecf9f9145b95ddd6627b106e2e74f4204393b41bea2488079872699c03612e' \
    | pip install --no-cache-dir --require-hashes -r /dev/stdin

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
