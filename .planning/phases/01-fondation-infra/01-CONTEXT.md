# Phase 1: Fondation infra - Context

**Gathered:** 2026-06-09
**Status:** Ready for planning

<domain>
## Phase Boundary

La stack technique complète tourne en une commande (`docker compose up`), prête à accueillir le code applicatif. Périmètre : orchestration Docker des services (API FastAPI, worker Arq, Postgres+pgvector, Redis, LiteLLM Proxy), endpoint `/healthz`, migrations Postgres, config BYO key LLM. Requirements : DEPLOY-01, DEPLOY-02.

**Hors périmètre :** code métier (ingestion, RAG, agent), observabilité Laminar (reportée — pas un service v0 phase 1), tout canal. Ces capacités sont des phases ultérieures.

</domain>

<decisions>
## Implementation Decisions

### Migrations Postgres
- **D-01:** Migrations via **Alembic**, appliquées par un **service `migrate` dédié one-shot** dans `docker compose`, pas en auto-apply dans l'entrypoint API.
- **D-02:** Le service `migrate` tourne `alembic upgrade head` AVANT le démarrage de `api` et `worker` (via `depends_on` avec condition `service_completed_successfully`).
- **D-03:** Boot déterministe : un échec de migration empêche le démarrage de la stack (pas de service applicatif sur schéma incohérent). Évite aussi les races de migration si scaling horizontal plus tard.

### LiteLLM (routing / BYO key)
- **D-04:** **LiteLLM Proxy en container séparé** + `config.yaml` (verrouillé section 0 du cahier : "LiteLLM Proxy"). L'app pointe vers `http://litellm:4000` (API compatible OpenAI).
- **D-05:** Providers **OpenAI + Anthropic** préconfigurés dans `config.yaml`. Clés fournies en BYO via variables d'environnement (jamais en clair dans le repo).

### Config / secrets
- **D-06:** **Un seul `.env` racine** + **`pydantic-settings`** pour le chargement et la validation au startup (fail-fast si une clé requise manque).
- **D-07:** `.env.example` **versionné** (sans secrets) documentant toutes les variables. Le `.env` réel est gitignored. Compose injecte les vars par service selon le besoin.

### Healthcheck
- **D-08:** **Split liveness/readiness.** `/healthz` shallow (200 immédiat = process vivant — satisfait le critère de succès phase 1). `/readyz` deep (ping Postgres + Redis prêts).
- **D-09:** `/readyz` (et healthchecks Postgres/Redis natifs) servent aux `depends_on` de compose pour ordonner le boot.

### Claude's Discretion
- **Structure repo + tooling** (axe non discuté, délégué) : layout monorepo organisant `api/`, `worker/`, `widget/` (React, phase 5), et dossier `/ee` propriétaire (séparation licence AGPL cœur vs propriétaire). Gestionnaire de dépendances Python : **uv** privilégié (vitesse + lockfile reproductible) sauf contre-indication. Layout `src/`, `pyproject.toml`.
- **DX** : hot reload uvicorn en dev, `Makefile`/`justfile` pour les commandes courantes, structure des volumes/réseau Docker.
- **Versions** : versions épinglées Python (3.12+), Postgres (16+ avec extension pgvector), Redis — au choix de Claude lors du planning, alignées sur le stack du cahier.
- Image partagée api/worker vs images séparées — décision technique au planning.

</decisions>

<canonical_refs>
## Canonical References

**Downstream agents MUST read these before planning or implementing.**

### Stack & décisions verrouillées
- `CAHIER-DES-CHARGES.md` §0 (ligne ~16, "Décisions verrouillées 2026-06-07") — stack verrouillé, licence AGPL+/ee, LiteLLM Proxy, observabilité Laminar (reportée v0).
- `CAHIER-DES-CHARGES.md` §"Stack recommandé" (ligne ~212) — table des choix techniques : pgvector HNSW+BM25, Arq+Redis, LiteLLM Proxy, packaging Docker Compose (6-8 services : api + worker + postgres + redis + litellm + ...).
- `CAHIER-DES-CHARGES.md` lignes 149-150, 327 — exigences déploiement : `docker compose up`, BYO key via LiteLLM (OpenAI/Anthropic/Azure/local), pas de login cloud obligatoire jour 1.

### Recherche / alternatives
- `docs/RESEARCH-APPENDIX.md` — rapports de recherche bruts justifiant les choix de stack (alternatives évaluées, benchmarks sourcés).

### Planning interne
- `.planning/ROADMAP.md` §"Phase 1: Fondation infra" — goal, success criteria (4 critères), requirements DEPLOY-01/02.
- `.planning/REQUIREMENTS.md` — DEPLOY-01 (`docker compose up` unique), DEPLOY-02 (BYO key LiteLLM).

</canonical_refs>

<code_context>
## Existing Code Insights

### Reusable Assets
- Aucun — **greenfield**. Pas de code applicatif (`src/` absent). Seuls le cadrage (`CAHIER-DES-CHARGES.md`), la recherche (`docs/RESEARCH-APPENDIX.md`) et les artefacts `.planning/` existent.

### Established Patterns
- Aucun pattern de code établi. Cette phase POSE les patterns (structure repo, config, compose) que les phases suivantes consommeront.

### Integration Points
- Cette phase crée les points d'intégration : services compose nommés (`api`, `worker`, `postgres`, `redis`, `litellm`, `migrate`), réseau Docker interne, schéma Postgres de base. Phases 2-6 brancheront leur code dessus.

</code_context>

<specifics>
## Specific Ideas

- Packaging "un seul `docker compose up`" est l'exigence produit n°1 du self-host (cahier §4 self-host/BYO key/local-first) — la fondation doit le respecter strictement.
- Séparation AGPL cœur vs `/ee` propriétaire doit être structurellement visible dès la fondation (dossier `/ee` distinct), pour ne pas avoir à re-séparer plus tard.

</specifics>

<deferred>
## Deferred Ideas

- Observabilité Laminar + OpenTelemetry — décision verrouillée mais reportée hors v0/phase 1 (moins de services à self-host pour le MVP). Reviendra en v1.
- CI / gate d'éval, dual-export Langfuse — v1.
- Versions multi-LLM routing/fallback avancé au-delà du préconfig OpenAI+Anthropic — v1.

None bloquant — discussion restée dans le périmètre infra.

</deferred>

---

*Phase: 01-fondation-infra*
*Context gathered: 2026-06-09*
