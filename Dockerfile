# Image partagée multi-stage uv — api / worker / migrate
# Source: https://docs.astral.sh/uv/guides/integration/docker/

# --- Stage frontend-builder ---
# Construit le widget IIFE et la SPA inbox, copie les dist dans l'image finale
# Souveraineté : assets self-hosted, zero CDN tiers (T-05-24)
FROM node:22-alpine AS frontend-builder

WORKDIR /app

# Widget : copier package*.json en premier pour exploiter le cache layer
# npm install (pas npm ci) si package-lock.json absent — on le génère à la volée
COPY frontend/widget/package*.json ./frontend/widget/
RUN cd frontend/widget && \
    if [ -f package-lock.json ]; then npm ci; else npm install; fi

COPY frontend/widget/ ./frontend/widget/
RUN cd frontend/widget && npm run build

# Inbox SPA
COPY frontend/inbox/package*.json ./frontend/inbox/
RUN cd frontend/inbox && \
    if [ -f package-lock.json ]; then npm ci; else npm install; fi

COPY frontend/inbox/ ./frontend/inbox/
RUN cd frontend/inbox && npm run build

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
# Golden dataset pour l'éval RAGAS (EVAL-01) — deps eval non installées par défaut
# (groupe optionnel [eval], voir README) mais le dataset doit être présent dans l'image
COPY eval/ ./eval/

RUN --mount=type=cache,target=/root/.cache/uv \
    uv sync --locked --no-dev

# --- Stage final (image minimale) ---
FROM python:3.12-slim

# Utilisateur non-root (T-03-03 — sécurité : pas de root dans les containers)
# useradd -r = system user sans home dir → on crée /home/appuser manuellement
RUN groupadd -r appuser && useradd -r -g appuser -m -d /home/appuser appuser

# Répertoires accessibles en écriture par appuser :
# - /tmp/uploads : fichiers tmp ingestion worker
# - /home/appuser/.cache : cache HuggingFace tokenizer (AutoTokenizer.from_pretrained)
RUN mkdir -p /tmp/uploads /home/appuser/.cache && \
    chown -R appuser:appuser /tmp/uploads /home/appuser

WORKDIR /app
COPY --from=builder --chown=appuser:appuser /app /app

# Copier les dist frontend depuis le stage frontend-builder
COPY --from=frontend-builder --chown=appuser:appuser /app/frontend/widget/dist ./frontend/widget/dist
COPY --from=frontend-builder --chown=appuser:appuser /app/frontend/inbox/dist ./frontend/inbox/dist

USER appuser
ENV PATH="/app/.venv/bin:$PATH"

# CMD par défaut = api (override via command: dans compose pour worker/migrate)
CMD ["uvicorn", "src.main:app", "--host", "0.0.0.0", "--port", "8000"]
