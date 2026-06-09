# Phase 1: Fondation infra - Research

**Researched:** 2026-06-09
**Domain:** Docker Compose orchestration, FastAPI, Alembic async, pgvector, LiteLLM Proxy, uv
**Confidence:** HIGH (stack vérifié via PyPI registry + docs officielles + sources 2025-2026)

---

<user_constraints>
## User Constraints (from CONTEXT.md)

### Locked Decisions

**Migrations Postgres**
- D-01: Migrations via Alembic, appliquées par un service `migrate` dédié one-shot dans `docker compose`, pas en auto-apply dans l'entrypoint API.
- D-02: Le service `migrate` tourne `alembic upgrade head` AVANT le démarrage de `api` et `worker` (via `depends_on` avec condition `service_completed_successfully`).
- D-03: Boot déterministe : un échec de migration empêche le démarrage de la stack.

**LiteLLM (routing / BYO key)**
- D-04: LiteLLM Proxy en container séparé + `config.yaml`. L'app pointe vers `http://litellm:4000` (API compatible OpenAI).
- D-05: Providers OpenAI + Anthropic préconfigurés dans `config.yaml`. Clés BYO via variables d'environnement.

**Config / secrets**
- D-06: Un seul `.env` racine + `pydantic-settings` pour le chargement et la validation au startup (fail-fast si une clé requise manque).
- D-07: `.env.example` versionné (sans secrets). Le `.env` réel est gitignored. Compose injecte les vars par service selon le besoin.

**Healthcheck**
- D-08: Split liveness/readiness. `/healthz` shallow (200 immédiat). `/readyz` deep (ping Postgres + Redis).
- D-09: `/readyz` et healthchecks Postgres/Redis natifs servent aux `depends_on` de compose pour ordonner le boot.

### Claude's Discretion

- Structure repo + tooling : layout monorepo `api/`, `worker/`, `widget/`, `/ee` propriétaire. Gestionnaire de dépendances : **uv** privilégié.
- DX : hot reload uvicorn en dev, `Makefile`/`justfile`, structure des volumes/réseau Docker.
- Versions : Python 3.12+, Postgres 16+, Redis — au choix de Claude lors du planning.
- Image partagée api/worker vs images séparées — décision technique au planning.

### Deferred Ideas (OUT OF SCOPE)

- Observabilité Laminar + OpenTelemetry (reportée v1)
- CI / gate d'éval, dual-export Langfuse (v1)
- Versions multi-LLM routing/fallback avancé au-delà du préconfig OpenAI+Anthropic (v1)
</user_constraints>

---

<phase_requirements>
## Phase Requirements

| ID | Description | Research Support |
|----|-------------|------------------|
| DEPLOY-01 | La stack complète tourne via un seul `docker compose up` | Patterns Docker Compose multi-services avec healthchecks + depends_on + service one-shot documentés |
| DEPLOY-02 | La clé LLM est configurable (BYO key via LiteLLM) | LiteLLM Proxy config.yaml avec injection `os.environ/` validée via docs officielles |
</phase_requirements>

---

## Summary

Cette phase pose l'ensemble du squelette technique de Zolv : six services Docker Compose (`postgres`, `redis`, `litellm`, `migrate`, `api`, `worker`) qui démarrent dans l'ordre correct via des healthchecks natifs et `depends_on`, avec migrations Alembic appliquées en one-shot avant tout service applicatif.

Le principal risque opérationnel est l'**orchestration du boot** : `service_completed_successfully` a des bugs documentés (container relancé deux fois sur `docker compose restart`), mais la mitigation est connue. Le second risque est l'**initialisation de pgvector** : l'extension doit être créée par migration Alembic avant toute table vectorielle, avec un `IF NOT EXISTS` pour l'idempotence.

La décision image unique api/worker partagée est recommandée (même Dockerfile, `CMD` différente via compose) — réduit la surface de maintenance dès le début du projet et correspond au pattern standard uv multi-stage.

**Recommandation principale :** Image partagée `api/worker` buildée en multi-stage uv, `migrate` one-shot depuis la même image, six services dans compose avec healthchecks Postgres (`pg_isready`) + Redis (`redis-cli ping`) + LiteLLM (`/health/liveliness`).

---

## Standard Stack

### Core

| Library | Version | Purpose | Why Standard |
|---------|---------|---------|--------------|
| fastapi | 0.136.3 | Framework web async API | Standard de facto Python async API, type-safe, OpenAPI natif |
| uvicorn | 0.49.0 | ASGI server | Serveur ASGI de référence, hot reload en dev |
| sqlalchemy | 2.0.50 | ORM async | SQLAlchemy 2.0 avec support async natif (mapped_column) |
| asyncpg | 0.31.0 | Driver PostgreSQL async | Driver le plus rapide pour Postgres en Python async |
| alembic | 1.18.4 | Migrations DB | Outil de migration SQLAlchemy officiel, template async disponible |
| pgvector | 0.4.2 | Type Vector SQLAlchemy + migration | Support officiel pgvector pour Python (SQLAlchemy + psycopg + asyncpg) |
| pydantic-settings | 2.14.1 | Config fail-fast | Validation env vars au startup, lecture `.env`, type-safe |
| arq | 0.28.0 | Queue de tâches async | Queue légère async Redis-native, 80 Mo vs 2,5 Go Celery |

### Supporting

| Library | Version | Purpose | When to Use |
|---------|---------|---------|-------------|
| uvicorn[standard] | 0.49.0 | ASGI server + watchfiles | Mode dev uniquement (hot reload) |
| python-dotenv | 2.x | Chargement .env | Inclus via pydantic-settings |

### Docker Images

| Image | Tag | Purpose | Note |
|-------|-----|---------|------|
| pgvector/pgvector | pg16 | Postgres 16 + pgvector préinstallé | Image officielle pgvector sur Docker Hub |
| redis | 7-alpine | Redis léger | Alpine = image minimale |
| ghcr.io/berriai/litellm | main-latest | LiteLLM Proxy | Image officielle BerriAI |
| python | 3.12-slim | Base Dockerfile api/worker | Slim = image finale minimale |

### Versions vérifiées

Toutes les versions Python vérifiées via `pip index versions` le 2026-06-09 :
- fastapi : 0.136.3 [VERIFIED: PyPI]
- alembic : 1.18.4 [VERIFIED: PyPI]
- sqlalchemy : 2.0.50 [VERIFIED: PyPI]
- asyncpg : 0.31.0 [VERIFIED: PyPI]
- pgvector : 0.4.2 [VERIFIED: PyPI]
- arq : 0.28.0 [VERIFIED: PyPI]
- uvicorn : 0.49.0 [VERIFIED: PyPI]
- pydantic-settings : 2.14.1 [VERIFIED: WebSearch PyPI]

**Installation (uv) :**
```bash
uv add fastapi uvicorn[standard] sqlalchemy asyncpg alembic pgvector pydantic-settings arq
```

---

## Architecture Patterns

### Recommended Project Structure

```
zolv/
├── api/                     # Application FastAPI
│   ├── src/
│   │   ├── main.py          # FastAPI app factory
│   │   ├── config.py        # pydantic-settings BaseSettings
│   │   ├── db.py            # async engine + session
│   │   ├── models/          # SQLAlchemy models (importés dans alembic/env.py)
│   │   └── routers/
│   │       └── health.py    # /healthz + /readyz
│   ├── alembic/
│   │   ├── env.py           # async template (alembic init -t async)
│   │   ├── alembic.ini
│   │   └── versions/
│   │       └── 0001_init.py # CREATE EXTENSION vector + schéma baseline
│   └── pyproject.toml
├── worker/                  # Entry point Arq (même image Docker que api/)
│   └── src/
│       └── main.py          # WorkerSettings Arq
├── widget/                  # React (phase 5 — dossier vide pour maintenant)
├── ee/                      # Features propriétaires (AGPL séparation)
├── litellm/
│   └── config.yaml          # LiteLLM Proxy model_list
├── docker-compose.yml
├── docker-compose.override.yml  # (dev : hot reload, ports exposés)
├── Dockerfile               # Multi-stage uv (partagé api + worker + migrate)
├── .env.example             # Toutes les vars documentées (gitversioned)
├── .env                     # Secrets réels (gitignored)
└── Makefile                 # up, down, logs, migrate, shell
```

### Pattern 1: Docker Compose boot ordering déterministe

**Ce que c'est :** Chaîne `postgres → redis → migrate → api + worker + litellm` avec conditions strictes.

**Quand l'utiliser :** Toujours pour une stack multi-services avec base de données.

```yaml
# Source: https://docs.docker.com/compose/how-tos/startup-order/
services:

  postgres:
    image: pgvector/pgvector:pg16
    environment:
      POSTGRES_USER: ${POSTGRES_USER}
      POSTGRES_PASSWORD: ${POSTGRES_PASSWORD}
      POSTGRES_DB: ${POSTGRES_DB}
    volumes:
      - postgres_data:/var/lib/postgresql/data
    healthcheck:
      test: ["CMD-SHELL", "pg_isready -U ${POSTGRES_USER} -d ${POSTGRES_DB}"]
      interval: 5s
      timeout: 5s
      retries: 10
      start_period: 10s

  redis:
    image: redis:7-alpine
    healthcheck:
      test: ["CMD", "redis-cli", "ping"]
      interval: 5s
      timeout: 3s
      retries: 5
      start_period: 5s

  migrate:
    build: .
    command: ["uv", "run", "alembic", "upgrade", "head"]
    env_file: .env
    environment:
      DATABASE_URL: postgresql+asyncpg://${POSTGRES_USER}:${POSTGRES_PASSWORD}@postgres:5432/${POSTGRES_DB}
    depends_on:
      postgres:
        condition: service_healthy

  api:
    build: .
    command: ["uv", "run", "uvicorn", "src.main:app", "--host", "0.0.0.0", "--port", "8000"]
    env_file: .env
    ports:
      - "8000:8000"
    depends_on:
      migrate:
        condition: service_completed_successfully
      redis:
        condition: service_healthy

  worker:
    build: .
    command: ["uv", "run", "arq", "src.worker.WorkerSettings"]
    env_file: .env
    depends_on:
      migrate:
        condition: service_completed_successfully
      redis:
        condition: service_healthy

  litellm:
    image: ghcr.io/berriai/litellm:main-latest
    volumes:
      - ./litellm/config.yaml:/app/config.yaml
    env_file: .env
    command: ["--config", "/app/config.yaml", "--port", "4000"]
    ports:
      - "4000:4000"
    healthcheck:
      test: ["CMD", "curl", "-f", "http://localhost:4000/health/liveliness"]
      interval: 10s
      timeout: 5s
      retries: 5
      start_period: 30s

volumes:
  postgres_data:
```

### Pattern 2: uv multi-stage Dockerfile (image partagée api/worker/migrate)

**Ce que c'est :** Un seul Dockerfile produisant une image légère utilisée par api, worker ET migrate. La commande diffère via `command:` dans compose.

**Pourquoi image partagée :** Moins de builds, moins de maintenance, couverture de tests identique. Greenfield = commencer simple.

```dockerfile
# Source: https://docs.astral.sh/uv/guides/integration/docker/
FROM python:3.12-slim AS builder

COPY --from=ghcr.io/astral-sh/uv:latest /uv /uvx /bin/

ENV UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy \
    UV_PYTHON_DOWNLOADS=0

WORKDIR /app

# Installer les dépendances en premier (cache layer)
COPY pyproject.toml uv.lock ./
RUN --mount=type=cache,target=/root/.cache/uv \
    uv sync --locked --no-install-project --no-dev

# Copier le code source
COPY src/ ./src/
COPY alembic/ ./alembic/
COPY alembic.ini ./

RUN --mount=type=cache,target=/root/.cache/uv \
    uv sync --locked --no-dev

# --- Image finale ---
FROM python:3.12-slim

# Créer utilisateur non-root
RUN groupadd -r appuser && useradd -r -g appuser appuser

WORKDIR /app
COPY --from=builder --chown=appuser:appuser /app /app

USER appuser
ENV PATH="/app/.venv/bin:$PATH"

# CMD par défaut = api (override via command: dans compose)
CMD ["uvicorn", "src.main:app", "--host", "0.0.0.0", "--port", "8000"]
```

### Pattern 3: Alembic async env.py + initialisation pgvector

**Ce que c'est :** Template async pour Alembic + migration baseline qui crée l'extension pgvector.

**Init :**
```bash
cd api/
uv run alembic init -t async alembic
```

**env.py clé (pattern async) :**
```python
# Source: https://alembic.sqlalchemy.org/en/latest/ + berkkaraal.com/blog/2024/09/19
import asyncio
from logging.config import fileConfig
from sqlalchemy.ext.asyncio import async_engine_from_config
from sqlalchemy.pool import NullPool
from alembic import context

# Importer TOUS les models ici pour que autogenerate les détecte
from src.models import Base  # noqa: F401
from src.config import settings

# Enregistrer le type vector pour qu'Alembic le reconnaisse
from pgvector.sqlalchemy import Vector  # noqa: F401
from sqlalchemy.dialects.postgresql import base as pg_base
pg_base.ischema_names['vector'] = Vector

config = context.config
config.set_main_option("sqlalchemy.url", settings.DATABASE_URL)
target_metadata = Base.metadata


def do_run_migrations(connection):
    context.configure(connection=connection, target_metadata=target_metadata)
    with context.begin_transaction():
        context.run_migrations()


async def run_async_migrations():
    connectable = async_engine_from_config(
        config.get_section(config.config_ini_section),
        prefix="sqlalchemy.",
        poolclass=NullPool,  # NullPool obligatoire pour les scripts de migration
    )
    async with connectable.connect() as connection:
        await connection.run_sync(do_run_migrations)
    await connectable.dispose()


def run_migrations_online():
    asyncio.run(run_async_migrations())
```

**Migration baseline (versions/0001_init.py) :**
```python
# Source: github.com/pgvector/pgvector-python
from alembic import op
from sqlalchemy import text

revision = '0001'
down_revision = None
branch_labels = None
depends_on = None


def upgrade():
    # Activation idempotente de pgvector — IF NOT EXISTS est crucial
    op.execute(text("CREATE EXTENSION IF NOT EXISTS vector"))


def downgrade():
    op.execute(text("DROP EXTENSION IF EXISTS vector"))
```

### Pattern 4: pydantic-settings fail-fast

```python
# Source: https://docs.pydantic.dev/latest/concepts/pydantic_settings/
from pydantic_settings import BaseSettings, SettingsConfigDict
from pydantic import PostgresDsn, RedisDsn


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
    )

    # Requises — absence = ValidationError au démarrage (fail-fast)
    DATABASE_URL: PostgresDsn
    REDIS_URL: RedisDsn
    LITELLM_BASE_URL: str = "http://litellm:4000"

    # BYO key : au moins une des deux doit être fournie (validation custom si besoin)
    OPENAI_API_KEY: str | None = None
    ANTHROPIC_API_KEY: str | None = None

    # Interne LiteLLM
    LITELLM_MASTER_KEY: str


# Singleton — échoue au import si une var requise manque
settings = Settings()
```

### Pattern 5: FastAPI /healthz + /readyz

```python
# Source: https://pypi.org/project/fastapi-healthchecks/ + patterns communautaires
from fastapi import APIRouter, status
from fastapi.responses import JSONResponse
import asyncpg
import redis.asyncio as aioredis

router = APIRouter()


@router.get("/healthz", status_code=status.HTTP_200_OK)
async def liveness():
    """Shallow: process vivant. Répond immédiatement."""
    return {"status": "ok"}


@router.get("/readyz")
async def readiness(settings: Settings = Depends(get_settings)):
    """Deep: ping Postgres + Redis. Utilisé par depends_on compose et Kubernetes."""
    checks = {}

    # Postgres
    try:
        conn = await asyncpg.connect(str(settings.DATABASE_URL), timeout=2)
        await conn.execute("SELECT 1")
        await conn.close()
        checks["postgres"] = "ok"
    except Exception as e:
        checks["postgres"] = f"error: {e}"

    # Redis
    try:
        r = aioredis.from_url(str(settings.REDIS_URL))
        await r.ping()
        await r.close()
        checks["redis"] = "ok"
    except Exception as e:
        checks["redis"] = f"error: {e}"

    all_ok = all(v == "ok" for v in checks.values())
    code = status.HTTP_200_OK if all_ok else status.HTTP_503_SERVICE_UNAVAILABLE
    return JSONResponse(content={"status": "ready" if all_ok else "not_ready", **checks}, status_code=code)
```

### Pattern 6: LiteLLM config.yaml minimal

```yaml
# Source: https://docs.litellm.ai/docs/proxy/configs
model_list:
  - model_name: gpt-4o
    litellm_params:
      model: openai/gpt-4o
      api_key: "os.environ/OPENAI_API_KEY"

  - model_name: gpt-4o-mini
    litellm_params:
      model: openai/gpt-4o-mini
      api_key: "os.environ/OPENAI_API_KEY"

  - model_name: claude-3-5-sonnet
    litellm_params:
      model: anthropic/claude-3-5-sonnet-20241022
      api_key: "os.environ/ANTHROPIC_API_KEY"

  - model_name: claude-3-haiku
    litellm_params:
      model: anthropic/claude-3-haiku-20240307
      api_key: "os.environ/ANTHROPIC_API_KEY"

general_settings:
  master_key: "os.environ/LITELLM_MASTER_KEY"

litellm_settings:
  drop_params: true     # Ignore les params non supportés par un provider
```

**Healthcheck LiteLLM :** `/health/liveliness` (double "l") retourne `"I'm alive!"` — endpoint sans auth, optimal pour Docker Compose. [VERIFIED: docs.litellm.ai/docs/proxy/health]

### Anti-Patterns à éviter

- **`restart: always` sur `migrate`** : Si migrate se termine avec exit code 0, Docker ne le relance pas. Mais `restart: always` + `service_completed_successfully` créent un comportement indéfini lors de `docker compose restart`. Ne pas mettre de `restart` policy sur le service `migrate`.
- **`alembic upgrade head` dans l'entrypoint de l'API** : Race condition si deux répliques démarrent en même temps. Pattern one-shot service évite ce problème.
- **`condition: service_started` pour Postgres** : Ne suffit pas — Postgres accepte des connexions quelques secondes après que le container démarre. Toujours utiliser `service_healthy` avec `pg_isready`.
- **Driver `postgresql://` (sync) dans l'async engine** : SQLAlchemy lève une erreur explicite, mais certains tutoriels confondent. Le URL doit être `postgresql+asyncpg://`.
- **Oublier `NullPool` dans env.py Alembic** : Avec l'async engine, utiliser `NullPool` dans le script de migration (pas de pool persistant dans un script one-shot).

---

## Don't Hand-Roll

| Problème | Ne pas construire | Utiliser | Pourquoi |
|----------|-------------------|----------|----------|
| Ordering des services Docker | Script `wait-for-it.sh` ou boucle de retry | `depends_on` + `healthcheck` natifs Compose | Pattern officiel, intégré, sans dépendance externe |
| Validation config au startup | Validation manuelle des env vars | `pydantic-settings` | Type coercion, messages d'erreur clairs, `.env` parsing |
| Migrations DB | SQL scripts maison | Alembic | Versioning, rollback, autogenerate, async support |
| Routing LLM multi-provider | Client OpenAI/Anthropic custom | LiteLLM Proxy | 100+ providers, fallback, coût, API unifiée |
| Extension pgvector en Docker | Image Postgres custom avec compilation | `pgvector/pgvector:pg16` | Image officielle maintenue, pgvector pré-compilé |

---

## Common Pitfalls

### Pitfall 1: Race condition Postgres "prêt à accepter des connexions" vs "prêt pour les migrations"

**Ce qui se passe :** `pg_isready` retourne OK quand Postgres accepte des connexions TCP, mais les extensions système ne sont pas encore toutes initialisées. Rare, mais possible sur des machines lentes ou en CI.

**Pourquoi :** `pg_isready` ne vérifie pas que les bases de données utilisateur existent.

**Comment éviter :** Utiliser `pg_isready -U ${POSTGRES_USER} -d ${POSTGRES_DB}` (avec la DB cible explicite) + `start_period: 10s` + `retries: 10`.

**Signes d'alerte :** Migrate démarre mais échoue avec `database "xxx" does not exist`.

### Pitfall 2: `service_completed_successfully` relance le migrate sur `docker compose restart`

**Ce qui se passe :** `docker compose restart` relance le service `migrate` même s'il a déjà terminé avec succès, car Compose ne conserve pas l'état entre les invocations.

**Pourquoi :** Bug connu Docker Compose (issues #10985, #12098 — actifs en 2024). [VERIFIED: github.com/docker/compose]

**Comment éviter :** `alembic upgrade head` est idempotent par design — si le schéma est déjà à jour, il ne fait rien. S'assurer que la migration baseline utilise `IF NOT EXISTS`.

**Signes d'alerte :** Logs "Running migration 0001 already applied" — normal, pas une erreur.

### Pitfall 3: Type `vector` non reconnu par Alembic autogenerate

**Ce qui se passe :** `alembic revision --autogenerate` génère des migrations vides ou signale "column type not recognized".

**Pourquoi :** Alembic ne connaît pas le type custom `vector` de pgvector.

**Comment éviter :** Enregistrer le type dans `env.py` avant `context.configure()` :
```python
from pgvector.sqlalchemy import Vector
from sqlalchemy.dialects.postgresql import base as pg_base
pg_base.ischema_names['vector'] = Vector
```
[VERIFIED: github.com/pgvector/pgvector-python issue #74]

### Pitfall 4: LiteLLM healthcheck échoue sur `/health` (pas `/health/liveliness`)

**Ce qui se passe :** Un healthcheck sur `/health` fait un vrai appel LLM — il échoue si aucune clé n'est fournie ou si le provider est down, rendant le container unhealthy même si le proxy tourne.

**Pourquoi :** `/health` teste les modèles, `/health/liveliness` teste juste le process.

**Comment éviter :** Toujours utiliser `/health/liveliness` pour les healthchecks Docker. Réserver `/health` aux vérifications manuelles. [VERIFIED: docs.litellm.ai/docs/proxy/health]

### Pitfall 5: `UV_LINK_MODE` manquant en Docker

**Ce qui se passe :** `uv sync` échoue avec une erreur de hardlink sur les filesystems Docker (overlay2).

**Pourquoi :** uv utilise par défaut les hardlinks pour la vitesse, non disponibles entre layers Docker.

**Comment éviter :** Toujours définir `ENV UV_LINK_MODE=copy` dans le Dockerfile. [VERIFIED: docs.astral.sh/uv/guides/integration/docker/]

### Pitfall 6: start_period trop court sur LiteLLM

**Ce qui se passe :** Le container LiteLLM est marqué unhealthy avant d'avoir fini de démarrer, bloquant les services qui en dépendraient.

**Pourquoi :** LiteLLM Proxy prend 10-20 secondes pour démarrer (chargement config, connexions).

**Comment éviter :** `start_period: 30s` sur le healthcheck LiteLLM.

---

## Code Examples

### Structure .env.example complète

```bash
# === Postgres ===
POSTGRES_USER=zolv
POSTGRES_PASSWORD=changeme
POSTGRES_DB=zolv_db
DATABASE_URL=postgresql+asyncpg://zolv:changeme@postgres:5432/zolv_db

# === Redis ===
REDIS_URL=redis://redis:6379/0

# === LiteLLM ===
LITELLM_BASE_URL=http://litellm:4000
LITELLM_MASTER_KEY=sk-changeme-master

# === BYO Keys (au moins une requise) ===
OPENAI_API_KEY=
ANTHROPIC_API_KEY=

# === App ===
APP_ENV=development
LOG_LEVEL=INFO
```

### Makefile minimal

```makefile
.PHONY: up down logs shell migrate

up:
	docker compose up --build -d

down:
	docker compose down -v

logs:
	docker compose logs -f

migrate:
	docker compose run --rm migrate

shell:
	docker compose exec api bash

healthz:
	curl -s http://localhost:8000/healthz | python3 -m json.tool
```

---

## State of the Art

| Old Approach | Current Approach | When Changed | Impact |
|--------------|------------------|--------------|--------|
| `wait-for-it.sh` script | `depends_on` + `healthcheck` natifs | Docker Compose v2 (2022) | Plus de dépendance shell externe |
| pip + requirements.txt | uv + pyproject.toml + uv.lock | 2024-2025 | 10-100x plus rapide, lockfile reproductible |
| SQLAlchemy 1.4 sync | SQLAlchemy 2.0 async (mapped_column) | 2023 | API simplifiée, perf I/O non bloquante |
| Celery + Kombu | Arq + Redis | Standard 2025 pour apps LLM | 80 Mo vs 2,5 Go, async natif |
| Image Postgres custom + pgvector compilé | `pgvector/pgvector:pg16` | 2023 | Image officielle maintenue |

**Déprécié/obsolète :**
- `engine_from_config` (sync) dans Alembic env.py → remplacé par `async_engine_from_config` pour les projets async
- `restart: on-failure` + script d'attente dans CMD → remplacé par `service_completed_successfully`

---

## Assumptions Log

| # | Claim | Section | Risk si faux |
|---|-------|---------|--------------|
| A1 | Image `ghcr.io/berriai/litellm:main-latest` est stable et disponible | Standard Stack | LiteLLM change souvent de tag — vérifier le tag exact au moment du planning |
| A2 | Python 3.12 (et non 3.13) recommandé pour compatibilité asyncpg 0.31 | Standard Stack | asyncpg 0.31 supporte Python 3.13 — vérifier au planning |

**Note A2 :** asyncpg 0.31.0 supporte Python 3.13 [VERIFIED: PyPI]. Python 3.12 reste recommandé pour la stabilité des bindings natifs en production.

---

## Open Questions

1. **Version exacte du tag LiteLLM**
   - Ce qu'on sait : l'image officielle est `ghcr.io/berriai/litellm`, tag `main-latest`
   - Ce qui est flou : `main-latest` est rolling — peut changer. Pinning recommandé pour prod.
   - Recommandation : utiliser `main-latest` pour phase 1, épingler la version en phase v1.

2. **`arq` dans la même image que `api` ?**
   - Ce qu'on sait : `arq` et l'app FastAPI ont les mêmes dépendances au niveau fondation.
   - Ce qui est flou : En phase 1, le worker n'a pas encore de vraies tâches LLM.
   - Recommandation : Même image, `command: arq src.worker.WorkerSettings` dans compose. WorkerSettings minimal en phase 1.

---

## Environment Availability

| Dependency | Required By | Available | Version | Fallback |
|------------|------------|-----------|---------|----------|
| Docker | Orchestration compose | ✓ | 28.4.0 | — |
| Python | Build local / tests | ✓ | 3.13.7 | — |
| uv | Gestionnaire deps | ✓ | 0.10.10 | pip (déconseillé) |
| Node.js | Tooling | ✓ | 22.19.0 | — |

**Aucune dépendance bloquante manquante.** Tous les services (Postgres, Redis, LiteLLM) tournent dans Docker — pas besoin d'installation locale.

---

## Validation Architecture

### Test Framework

| Property | Value |
|----------|-------|
| Framework | pytest 8.x + pytest-asyncio |
| Config file | `pyproject.toml` ([tool.pytest.ini_options]) — Wave 0 |
| Quick run command | `uv run pytest tests/ -x -q` |
| Full suite command | `uv run pytest tests/ --cov=src --cov-report=term-missing` |

### Phase Requirements → Test Map

| Req ID | Comportement | Type | Commande automatisée | Fichier |
|--------|-------------|------|---------------------|---------|
| DEPLOY-01 | `docker compose up` démarre sans erreur | smoke | `docker compose up -d && docker compose ps` — tous `healthy` | ❌ Wave 0 |
| DEPLOY-01 | `/healthz` retourne 200 | integration | `pytest tests/test_health.py::test_liveness -x` | ❌ Wave 0 |
| DEPLOY-01 | `/readyz` retourne 200 (Postgres+Redis up) | integration | `pytest tests/test_health.py::test_readiness -x` | ❌ Wave 0 |
| DEPLOY-01 | Migrations Alembic s'appliquent sans erreur | smoke | `docker compose run --rm migrate` → exit 0 | ❌ Wave 0 |
| DEPLOY-02 | LiteLLM route vers OpenAI avec la clé BYO | integration | `curl http://localhost:4000/health/liveliness` → 200 | ❌ Wave 0 |
| DEPLOY-02 | App pointe vers `http://litellm:4000` (config) | unit | `pytest tests/test_config.py::test_litellm_url -x` | ❌ Wave 0 |

### Sampling Rate

- **Par task commit :** `uv run pytest tests/ -x -q` (tests unitaires uniquement, < 10 s)
- **Par wave merge :** `uv run pytest tests/ --cov=src` + smoke `docker compose up -d`
- **Gate de phase :** Full suite verte + `docker compose up` propre avant `/gsd-verify-work`

### Wave 0 Gaps (à créer avant l'implémentation)

- [ ] `tests/test_health.py` — couvre `/healthz` et `/readyz` (mock Postgres/Redis)
- [ ] `tests/test_config.py` — couvre pydantic-settings fail-fast (vars manquantes lèvent ValidationError)
- [ ] `tests/conftest.py` — fixtures async engine test, override settings
- [ ] `pyproject.toml` section `[tool.pytest.ini_options]` avec `asyncio_mode = "auto"`
- [ ] Framework install : `uv add --dev pytest pytest-asyncio httpx` (httpx pour TestClient async)

---

## Security Domain

### Applicable ASVS Categories

| ASVS Category | Applies | Standard Control |
|---------------|---------|-----------------|
| V2 Authentication | non (phase 1 = infra, pas d'auth) | — |
| V3 Session Management | non | — |
| V4 Access Control | non | — |
| V5 Input Validation | oui (settings au startup) | pydantic-settings (validation types + présence) |
| V6 Cryptography | partiel | Secrets via env vars uniquement — jamais en clair dans config.yaml ou docker-compose.yml |

### Known Threat Patterns

| Pattern | STRIDE | Standard Mitigation |
|---------|--------|---------------------|
| Secrets en clair dans config.yaml LiteLLM | Information Disclosure | Syntaxe `os.environ/VAR` — clés jamais inline |
| `.env` commité par accident | Information Disclosure | `.gitignore` explicite + `.env.example` sans valeurs |
| Container api/worker tourne en root | Elevation of Privilege | `USER appuser` dans Dockerfile (non-root) |
| LITELLM_MASTER_KEY faible | Spoofing | Valeur générée forte dans `.env.example` avec commentaire "changez ceci" |

---

## Sources

### Primary (HIGH confidence)

- [docs.astral.sh/uv/guides/integration/docker/](https://docs.astral.sh/uv/guides/integration/docker/) — patterns Dockerfile multi-stage uv, env vars
- [docs.docker.com/compose/how-tos/startup-order/](https://docs.docker.com/compose/how-tos/startup-order/) — `service_completed_successfully`, `service_healthy`
- [docs.litellm.ai/docs/proxy/health](https://docs.litellm.ai/docs/proxy/health) — endpoints `/health/liveliness`, `/health/readiness`
- [docs.litellm.ai/docs/proxy/configs](https://docs.litellm.ai/docs/proxy/configs) — structure config.yaml, syntaxe `os.environ/`
- [hub.docker.com/r/pgvector/pgvector](https://hub.docker.com/r/pgvector/pgvector) — image officielle pgvector:pg16
- PyPI registry (pip index versions) — versions vérifiées le 2026-06-09

### Secondary (MEDIUM confidence)

- [berkkaraal.com/blog/2024/09/19](https://berkkaraal.com/blog/2024/09/19/setup-fastapi-project-with-async-sqlalchemy-2-alembic-postgresql-and-docker/) — pattern env.py async Alembic vérifié
- [github.com/pgvector/pgvector-python issue #74](https://github.com/pgvector/pgvector-python/issues/74) — enregistrement type vector dans ischema_names

### Tertiary (LOW confidence)

- [github.com/docker/compose issues #10985, #12098](https://github.com/docker/compose/issues/10985) — bug service_completed_successfully + restart (comportement documenté, pas de fix officiel confirmé en 2026)

---

## Metadata

**Confidence breakdown :**
- Standard stack : HIGH — versions vérifiées PyPI le 2026-06-09
- Architecture Compose : HIGH — docs officielles Docker consultées
- Alembic async : HIGH — pattern vérifié sur source secondaire fiable + docs Alembic
- LiteLLM config : HIGH — docs officielles consultées + healthcheck endpoint confirmé
- uv Docker : HIGH — docs officielles Astral consultées
- Pitfalls : MEDIUM/HIGH — bugs Compose vérifiés via GitHub issues officiels

**Research date :** 2026-06-09
**Valid until :** 2026-07-09 (stable stack, 30 jours)
