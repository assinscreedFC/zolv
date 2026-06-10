---
phase: 01-fondation-infra
plan: 03
subsystem: infra
tags: [docker, docker-compose, litellm, uv, makefile, devops]

requires:
  - "01-01: src/main.py, src/worker.py, src/config.py"
  - "01-02: alembic/, alembic.ini, migration 0001"

provides:
  - "Dockerfile multi-stage uv (image partagée api/worker/migrate, non-root appuser)"
  - "docker-compose.yml 6 services ordonnancement déterministe (DEPLOY-01)"
  - "litellm/config.yaml BYO key OpenAI+Anthropic via os.environ/ (DEPLOY-02)"
  - ".env.example documenté sans secrets"
  - "Makefile DX (up/down/logs/migrate/shell/healthz/ps/test)"

affects: [phase-02, phase-03, phase-04, phase-05, phase-06]

tech-stack:
  added:
    - "pgvector/pgvector:pg16 (image Docker officielle)"
    - "redis:7-alpine"
    - "ghcr.io/berriai/litellm:main-latest"
    - "python:3.12-slim (base image Dockerfile)"
  patterns:
    - "service_completed_successfully: migrate one-shot avant api/worker"
    - "UV_LINK_MODE=copy: obligatoire sur overlay2 Docker"
    - "os.environ/ syntaxe LiteLLM: secrets jamais inline dans config.yaml"
    - "/health/liveliness: healthcheck LiteLLM sans appel LLM réel"
    - "start_period 30s: LiteLLM prend 10-20s à démarrer"

key-files:
  created:
    - "Dockerfile — multi-stage builder+final, non-root, CMD uvicorn"
    - ".dockerignore — .env exclu (T-03-02), .venv/, tests/, .planning/"
    - "docker-compose.yml — 6 services, healthchecks, ordonnancement déterministe"
    - "docker-compose.override.yml — hot reload dev, mount ./src"
    - "litellm/config.yaml — 4 modèles, master_key, drop_params"
    - ".env.example — toutes vars documentées, sans secrets réels"
    - "Makefile — cibles up/down/logs/migrate/shell/healthz/ps/test"
  modified:
    - "src/worker.py — ajout tâche ping (Arq exige >=1 fonction enregistrée) [fix cold start]"
    - "docker-compose.yml — litellm sans DATABASE_URL + healthcheck python [fix cold start]"

decisions:
  - "Image partagée api/worker/migrate: un seul Dockerfile, CMD différent via compose — moins de maintenance en greenfield"
  - "migrate sans restart policy: one-shot idempotent, restart: always crée comportement indéfini (Anti-Pattern évité)"
  - "docker-compose.override.yml pour hot reload: sépare dev/prod proprement, pas de --reload en prod"
  - "start_period 30s sur litellm: LiteLLM prend 10-20s, pitfall 6 évité"

metrics:
  duration: 60min
  completed: 2026-06-10
---

# Phase 01 Plan 03: Docker Compose Stack Complète Summary

**Dockerfile multi-stage uv image partagée non-root + docker-compose.yml 6 services ordonnancement déterministe (migrate one-shot avant api/worker) + LiteLLM BYO key via os.environ/ + .env.example + Makefile DX**

## Performance

- **Duration:** ~60 min (tâches 1+2 puis cold start verification + 3 fixes)
- **Started:** 2026-06-09T15:23:13Z
- **Completed:** 2026-06-10 (cold start validé de bout en bout)
- **Tasks:** 3/3
- **Files modified:** 8 (7 créés + src/worker.py)

## Accomplishments

- Dockerfile multi-stage uv : stage builder (UV_LINK_MODE=copy, uv sync --locked) + stage final non-root (groupadd appuser, USER appuser), CMD uvicorn override par compose pour worker/migrate
- .dockerignore : `.env` exclu (T-03-02), `.venv/`, `tests/`, `*.md`, `.planning/`
- docker-compose.yml : 6 services (postgres pgvector:pg16, redis:7-alpine, migrate one-shot, api, worker, litellm) avec chaîne de dépendances postgres→migrate→api+worker
- Ordonnancement déterministe : `service_completed_successfully` sur migrate, `service_healthy` sur postgres et redis avec `pg_isready` et `redis-cli ping`
- Sécurité (T-03-01) : postgres et redis sans `ports:` publics — réseau interne compose uniquement
- Sécurité (T-03-02/T-03-04) : litellm/config.yaml sans secret inline, `master_key: os.environ/LITELLM_MASTER_KEY`
- Sécurité (T-03-03) : `USER appuser` non-root dans Dockerfile
- LiteLLM : 4 modèles (gpt-4o, gpt-4o-mini, claude-3-5-sonnet, claude-3-haiku), healthcheck `/health/liveliness` + `start_period: 30s`
- docker-compose.override.yml : override api avec `--reload` + mount `./src` pour hot reload dev
- .env.example : 12 vars documentées, aucun secret réel (OPENAI_API_KEY et ANTHROPIC_API_KEY vides)
- Makefile : 9 cibles (up/down/logs/migrate/shell/healthz/ps/test)

## Task Commits

1. **Task 1: Dockerfile multi-stage uv + .dockerignore** - `3ff37e1` (chore)
2. **Task 2: docker-compose.yml + override + litellm config + .env.example + Makefile** - `033118d` (feat)
3. **Task 3: Cold start verification + fixes** - `f4f84d3` (fix)

## Cold Start — 3 défauts trouvés et corrigés (Task 3)

Cold start exécuté avec Docker Desktop. Trois défauts d'intégration invisibles en statique :

1. **worker crashait** — `RuntimeError: at least one function or cron_job must be registered`. Le stub `WorkerSettings.functions = []` est rejeté par Arq au démarrage. → ajout d'une tâche `ping` noop dans `src/worker.py`.
2. **litellm unhealthy** — recevait `DATABASE_URL=postgresql+asyncpg://...` via `env_file: .env`, mais le Prisma de litellm exige le scheme `postgresql://` (rejette `+asyncpg`). → litellm ne reçoit plus que ses clés LLM ; tourne sans DB en v0.
3. **healthcheck litellm cassé** — `test: ["CMD","curl",...]` mais l'image litellm n'embarque pas `curl`. Proxy sain (liveliness 200) mais marqué unhealthy. → healthcheck basculé sur `python urllib`.

**État final vérifié :** 6 services verts — postgres healthy, redis healthy, migrate exit 0 (applique `0001` pgvector), api Up, worker Up (`1 functions: ping`), litellm healthy. Endpoints : `/healthz` 200, `/readyz` 200 `{postgres:ok,redis:ok}`, litellm `/health/liveliness` 200. Boot order confirmé : migrate termine avant api/worker. Call LLM réel non testé (pas de clé BYO valide) — infra routing en place.

## Files Created/Modified

- `Dockerfile` — multi-stage builder+final, UV_LINK_MODE=copy, USER appuser, CMD uvicorn
- `.dockerignore` — .env, .venv/, __pycache__/, tests/, .planning/, etc.
- `docker-compose.yml` — 6 services, healthchecks pg_isready+redis-cli+/health/liveliness
- `docker-compose.override.yml` — hot reload dev (--reload + mount ./src)
- `litellm/config.yaml` — 4 modèles BYO key, master_key, drop_params
- `.env.example` — template documenté sans secrets
- `Makefile` — DX up/down/logs/migrate/shell/healthz/ps/test

## Decisions Made

- **Image partagée** api/worker/migrate : un seul Dockerfile, CMD différent via compose — minimise la surface de maintenance en greenfield, pattern standard uv multi-stage
- **migrate sans restart policy** : one-shot idempotent (`alembic upgrade head` est idempotent), `restart: always` crée comportement indéfini avec `service_completed_successfully` (Anti-Pattern évité, bug Compose #10985)
- **docker-compose.override.yml pour hot reload** : séparation propre dev/prod, pas de `--reload` en prod par accident
- **start_period 30s sur litellm** : LiteLLM prend 10-20s à démarrer, pitfall 6 documenté dans RESEARCH

## Deviations from Plan

None — plan exécuté exactement tel qu'écrit. Les patterns du RESEARCH (Pattern 1, 2, 6) ont été suivis fidèlement.

Note: `docker build -t zolv:test .` n'a pas pu être exécuté automatiquement (Docker Desktop non démarré dans ce contexte d'exécution). Le build sera validé lors du checkpoint humain Task 3.

## Known Stubs

None — tous les fichiers sont complets et fonctionnels. Le Dockerfile attend que Docker daemon soit disponible pour le build réel (checkpoint Task 3).

## Threat Flags

Aucune surface de sécurité hors plan. Les mitigations T-03-01 à T-03-05 sont toutes implémentées :
- T-03-01 : postgres/redis sans ports publics ✓
- T-03-02 : .env dans .dockerignore, os.environ/ dans config.yaml ✓
- T-03-03 : USER appuser dans Dockerfile ✓
- T-03-04 : master_key via os.environ/LITELLM_MASTER_KEY ✓
- T-03-05 : start_period 30s sur litellm healthcheck ✓

## Self-Check: PASSED

- `Dockerfile` existe: FOUND
- `.dockerignore` existe et contient `.env`: FOUND
- `docker-compose.yml` existe: FOUND
- `docker-compose.override.yml` existe: FOUND
- `litellm/config.yaml` existe: FOUND
- `.env.example` existe: FOUND
- `Makefile` existe: FOUND
- `UV_LINK_MODE=copy` dans Dockerfile: FOUND
- `USER appuser` dans Dockerfile: FOUND
- `service_completed_successfully` dans docker-compose.yml: FOUND
- `pg_isready` dans docker-compose.yml: FOUND
- `redis-cli` dans docker-compose.yml: FOUND
- `/health/liveliness` dans docker-compose.yml: FOUND
- `start_period: 30s` dans docker-compose.yml: FOUND
- `os.environ/OPENAI_API_KEY` dans litellm/config.yaml: FOUND
- `master_key` dans litellm/config.yaml: FOUND
- `OPENAI_API_KEY` dans .env.example: FOUND
- `LITELLM_BASE_URL=http://litellm:4000` dans .env.example: FOUND
- postgres sans ports publics: FOUND (aucun ports: sur postgres/redis)
- migrate sans restart policy: FOUND
- `docker compose config -q` (avec .env temporaire): EXIT 0
- Commit `3ff37e1` existe: FOUND
- Commit `033118d` existe: FOUND

---
*Phase: 01-fondation-infra*
*Completed: 2026-06-10 (cold start validé, 3 défauts corrigés)*
