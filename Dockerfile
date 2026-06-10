# Image partagée multi-stage uv — api / worker / migrate
# Source: https://docs.astral.sh/uv/guides/integration/docker/

# --- Stage builder ---
FROM python:3.12-slim AS builder

COPY --from=ghcr.io/astral-sh/uv:latest /uv /uvx /bin/

# UV_LINK_MODE=copy obligatoire sur overlay2 Docker (Pitfall 5)
ENV UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy \
    UV_PYTHON_DOWNLOADS=0

WORKDIR /app

# Installer les dépendances en premier pour exploiter le cache layer
COPY pyproject.toml uv.lock ./
RUN --mount=type=cache,target=/root/.cache/uv \
    uv sync --locked --no-install-project --no-dev

# Copier le code source
COPY src/ ./src/
COPY alembic/ ./alembic/
COPY alembic.ini ./

RUN --mount=type=cache,target=/root/.cache/uv \
    uv sync --locked --no-dev

# --- Stage final (image minimale) ---
FROM python:3.12-slim

# Utilisateur non-root (T-03-03 — sécurité : pas de root dans les containers)
RUN groupadd -r appuser && useradd -r -g appuser appuser

WORKDIR /app
COPY --from=builder --chown=appuser:appuser /app /app

USER appuser
ENV PATH="/app/.venv/bin:$PATH"

# CMD par défaut = api (override via command: dans compose pour worker/migrate)
CMD ["uvicorn", "src.main:app", "--host", "0.0.0.0", "--port", "8000"]
