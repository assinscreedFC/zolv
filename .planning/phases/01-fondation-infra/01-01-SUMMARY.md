---
phase: 01-fondation-infra
plan: 01
subsystem: infra
tags: [fastapi, uv, pydantic-settings, sqlalchemy, asyncpg, arq, redis, pytest, pytest-asyncio, httpx]

requires: []

provides:
  - "Squelette Python monorepo src/ avec uv + pyproject.toml + uv.lock"
  - "Config fail-fast pydantic-settings (Settings, singleton, ValidationError si var manquante)"
  - "FastAPI app factory (src/main.py) avec /healthz 200 et /readyz 503/200 selon Postgres+Redis"
  - "Base DeclarativeBase SQLAlchemy 2.0 (src/models/__init__.py) — consommée par alembic plan 02"
  - "Engine async SQLAlchemy + async_session_factory (src/db.py)"
  - "Stub WorkerSettings Arq (src/worker.py) — lançable via arq src.worker.WorkerSettings"
  - "Infrastructure de test: pytest 8 + pytest-asyncio + httpx, asyncio_mode=auto, conftest async_client"
  - ".gitignore avec .env listé (T-01-01)"

affects: [01-02, 01-03, phase-02, phase-03, phase-04, phase-05, phase-06]

tech-stack:
  added:
    - "fastapi==0.136.3"
    - "uvicorn[standard]==0.49.0"
    - "sqlalchemy==2.0.50"
    - "asyncpg==0.31.0"
    - "alembic==1.18.4"
    - "pgvector==0.4.2"
    - "pydantic-settings==2.14.1"
    - "arq==0.28.0"
    - "redis>=5"
    - "pytest>=8, pytest-asyncio>=0.24, httpx>=0.27 (dev)"
    - "uv (gestionnaire dépendances)"
  patterns:
    - "pydantic-settings singleton fail-fast: settings = Settings() au module-level"
    - "FastAPI app factory: create_app() retourne app, app = create_app() en module-level"
    - "TDD: tests écrits avant implémentation, RED → GREEN"
    - "conftest.py: pytest_configure() pour injecter env vars avant import src.config"
    - "AsyncClient(transport=ASGITransport) pour tests intégration FastAPI"

key-files:
  created:
    - "pyproject.toml — deps uv, pytest asyncio_mode=auto, build backend hatchling"
    - "uv.lock — lockfile reproductible"
    - ".gitignore — .env gitignored (T-01-01)"
    - "src/config.py — Settings BaseSettings fail-fast, singleton settings"
    - "src/db.py — engine async SQLAlchemy, async_session_factory"
    - "src/main.py — create_app() factory, include_router(health.router)"
    - "src/models/__init__.py — Base DeclarativeBase"
    - "src/routers/health.py — /healthz + /readyz avec JSONResponse 503 si DB down"
    - "src/worker.py — WorkerSettings Arq stub"
    - "tests/conftest.py — fixture async_client + override env vars"
    - "tests/test_config.py — 3 tests pydantic-settings fail-fast"
    - "tests/test_health.py — 2 tests liveness/readiness"
    - "ee/README.md — note AGPL vs EE"
  modified: []

key-decisions:
  - "app factory create_app() plutôt que module-level direct: facilite les overrides de test et les futures extensions (lifespan, middleware)"
  - "/readyz utilise engine SQLAlchemy (src.db) plutôt qu'asyncpg.connect brut: cohérence et réutilisation du pool"
  - "conftest.py utilise pytest_configure() pour injecter les env vars AVANT l'import de src.config, évitant l'échec du singleton fail-fast hors Docker"
  - "src/models/__init__.py expose Base dès la phase 1 pour que alembic env.py (plan 02) puisse l'importer"

patterns-established:
  - "Pattern config: pydantic-settings avec _env_file=None dans les tests pour isoler l'environnement"
  - "Pattern health: liveness shallow /healthz immédiat, readiness deep /readyz avec try/except par service"
  - "Pattern worker: stub WorkerSettings Arq functions=[] en phase 1, enrichi aux phases suivantes"

requirements-completed: [DEPLOY-01]

duration: 35min
completed: 2026-06-09
---

# Phase 01 Plan 01: Squelette Python Zolv Summary

**Monorepo Python uv avec FastAPI app factory, config pydantic-settings fail-fast (3 vars requises), /healthz shallow et /readyz deep Postgres+Redis, stub Arq WorkerSettings, et infrastructure pytest-asyncio avec 5 tests verts**

## Performance

- **Duration:** 35 min
- **Started:** 2026-06-09T14:30:00Z
- **Completed:** 2026-06-09T15:05:00Z
- **Tasks:** 3
- **Files modified:** 14

## Accomplishments

- Monorepo uv avec `pyproject.toml` verrouillé (versions exactes du RESEARCH), `uv.lock` généré, layout `src/` + `tests/` + `ee/` + `widget/`
- Config fail-fast prouvée par test: `Settings()` lève `ValidationError` sans `DATABASE_URL`/`REDIS_URL`/`LITELLM_MASTER_KEY` (D-06, T-01-02, T-01-03)
- `/healthz` retourne 200 immédiatement (D-08 shallow), `/readyz` retourne 503 avec clés `postgres`/`redis` quand les services sont indisponibles (D-08, D-09)
- `Base` DeclarativeBase et `engine` async exportés depuis `src/models` et `src/db` — contrats consommés par plan 02 (Alembic) et plan 03 (Docker)
- `.gitignore` avec `.env` listé (T-01-01)

## Task Commits

1. **Task 1: Scaffolding projet + infrastructure de test** - `adc57f5` (chore)
2. **Task 2: Config fail-fast + base SQLAlchemy + engine async** - `88c9eae` (feat)
3. **Task 3: App FastAPI + /healthz + /readyz + stub worker Arq** - `a6fed8e` (feat)

## Files Created/Modified

- `pyproject.toml` — deps exactes (fastapi==0.136.3, pydantic-settings==2.14.1), asyncio_mode=auto
- `uv.lock` — lockfile reproductible 44 packages
- `.gitignore` — .env listé (T-01-01)
- `src/config.py` — Settings BaseSettings fail-fast, singleton module-level
- `src/db.py` — create_async_engine(pool_pre_ping=True), async_session_factory
- `src/main.py` — create_app() factory, include_router(health.router), app = create_app()
- `src/models/__init__.py` — Base DeclarativeBase SQLAlchemy 2.0
- `src/routers/health.py` — /healthz 200 + /readyz JSONResponse 503/200
- `src/worker.py` — WorkerSettings stub Arq functions=[]
- `tests/conftest.py` — pytest_configure() + fixture async_client ASGITransport
- `tests/test_config.py` — 3 tests fail-fast
- `tests/test_health.py` — 2 tests liveness/readiness
- `ee/README.md` — note AGPL vs EE

## Decisions Made

- **App factory create_app()** plutôt que module-level: facilite les overrides de test et les futures extensions (lifespan, middleware)
- **/readyz via engine SQLAlchemy** plutôt qu'asyncpg.connect brut: cohérence avec src/db et réutilisation du pool de connexions
- **pytest_configure() pour env vars** plutôt que monkeypatch dans conftest: injecte les vars AVANT l'import de src.config, évitant l'échec du singleton fail-fast
- **src/models exporte Base dès phase 1** pour que alembic env.py (plan 02) puisse faire `from src.models import Base`

## Deviations from Plan

None — plan exécuté exactement tel qu'écrit. Les fichiers `src/config.py`, `src/main.py` et `src/routers/health.py` ont été créés en Task 1 (en parallèle du scaffolding) pour permettre la collecte pytest, mais cela correspond au plan qui les liste comme fichiers à créer dans ce plan.

## Issues Encountered

- `.python-version` ignoré par le `.gitignore` global de l'utilisateur — résolu en l'excluant du commit (le fichier est présent sur disque, simplement non versionné)
- `uv run python -c "from src.main import app"` échoue hors Docker (attendu) car le singleton `settings = Settings()` lève `ValidationError` sans `.env` — comportement correct, prouvé par test

## User Setup Required

None — pas de service externe à configurer dans ce plan. Les services Postgres/Redis seront dans Docker (plan 03).

## Next Phase Readiness

- **Plan 02 (Alembic)** : peut importer `from src.models import Base` et `from src.config import settings` — contrats respectés
- **Plan 03 (Docker Compose)** : peut lancer `uvicorn src.main:app` et `arq src.worker.WorkerSettings` — module paths confirmés
- **Aucun bloqueur**

## Self-Check: PASSED

- `src/config.py` existe: FOUND
- `src/main.py` existe: FOUND
- `src/routers/health.py` existe: FOUND
- `src/worker.py` existe: FOUND
- `src/db.py` existe: FOUND
- `uv.lock` existe: FOUND
- `tests/test_config.py` existe: FOUND
- `tests/test_health.py` existe: FOUND
- Commit `adc57f5` existe: FOUND
- Commit `88c9eae` existe: FOUND
- Commit `a6fed8e` existe: FOUND

---
*Phase: 01-fondation-infra*
*Completed: 2026-06-09*
