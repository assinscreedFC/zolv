# Zolv

> Agent de support client **autonome, open source, self-hostable et souverain (RGPD)**.

Zolv résout de bout en bout les tickets routiniers (statut commande, retours, FAQ) à partir d'une base de connaissance auto-gérée, **cite ses sources**, escalade vers un humain en cas de doute, et trace chaque décision. Vos données ne quittent pas votre infra — zéro egress, BYO clé LLM, un seul `docker compose up`.

Le créneau « agent de support autonome OSS self-host » est libre : les leaders (Intercom Fin, Sierra, Decagon, Ada) sont propriétaires et cloud US ; le plus proche OSS (Chatwoot) garde son IA payante.

**Core value** : une question client → une réponse correcte **sourcée**, ou une escalade propre. La confiance (anti-hallucination, citation obligatoire) prime sur l'autonomie maximale.

---

## Stack

| Couche | Techno |
|--------|--------|
| API | FastAPI (async) |
| Agent | LangGraph (5 nœuds, état persisté Postgres) |
| Retrieval | pgvector HNSW + Postgres FTS (BM25) → RRF → rerank cross-encoder |
| Embeddings / rerank | Infinity (bge-m3 + bge-reranker-v2-m3), self-host CPU |
| Routing LLM | LiteLLM (BYO clé OpenAI/Anthropic/…) |
| Jobs | Arq + Redis |
| Frontend | React + Vite (widget embeddable Shadow DOM + SPA admin inbox/dashboard) |
| Éval | RAGAS offline (faithfulness / answer relevancy / context precision) |
| DB | Postgres 16 + pgvector |

Souveraineté : tout self-host, embeddings/rerank/juge d'éval routés en local, aucune donnée vers un tiers hormis la clé LLM que **vous** fournissez.

---

## Démarrage rapide

Prérequis : Docker + Docker Compose. Une clé LLM (OpenAI ou Anthropic) pour que l'agent rédige.

```bash
# 1. Configurer l'environnement
cp .env.example .env
#   éditer .env : mettre une vraie OPENAI_API_KEY (ou ANTHROPIC_API_KEY)
#   et changer POSTGRES_PASSWORD / LITELLM_MASTER_KEY / ADMIN_API_KEY

# 2. Lancer toute la stack (build inclus : API + widget + inbox + migrations)
docker compose up --build
```

Au démarrage : Postgres + Redis + Infinity (charge bge-m3, ~1-2 min la 1ʳᵉ fois) + LiteLLM + migrations Alembic + API + worker.

Services exposés :
- **API** : http://localhost:8000 (`/healthz`, `/readyz`, `/chat`, `/admin/*`)
- **Widget** : `http://localhost:8000/widget/widget.iife.js` (à injecter via `<script>`)
- **Inbox + Dashboard admin** : http://localhost:8000/admin-inbox/ (clé `ADMIN_API_KEY`)
- **LiteLLM** : http://localhost:4000

> Sans clé LLM valide, la stack démarre mais l'agent ne peut pas rédiger (`/chat` renvoie une erreur sur l'appel LLM). Le retrieval et les embeddings (Infinity) fonctionnent sans clé externe.

---

## Profils de déploiement

Zolv a deux profils, selon la RAM disponible. La différence : le **reranker** (cross-encoder `bge-reranker-v2-m3`), qui produit les scores de pertinence permettant à l'agent de décider s'il **répond seul** ou **escalade**.

| Profil | RAM | Reranker | Comportement agent |
|--------|-----|----------|--------------------|
| **Léger** (défaut) | ~8 Go | off | Mode assistant : confidence plafonnée ~0.73 < seuil 0.85 → **escalade systématique** vers l'inbox humaine. Sûr, zéro hallucination, mais ne résout aucun ticket en autonomie. |
| **Standard** (prod recommandée) | ~16 Go | on | Autonomie : les vrais scores du reranker peuvent dépasser 0.85 → l'agent **auto-envoie** les réponses fiables, escalade le reste. |

```bash
# Léger (défaut) — 1 modèle Infinity, RERANK_ENABLED=false
docker compose up -d

# Standard — 2 modèles Infinity (embed + rerank), RERANK_ENABLED=true
docker compose -f docker-compose.yml -f docker-compose.standard.yml up -d
```

Le seuil d'auto-envoi (`CONFIDENCE_THRESHOLD=0.85`, AGENT-03) est identique sur les deux profils : la **confiance prime sur l'autonomie** (anti-hallucination). Le profil léger n'abaisse pas le seuil — il escalade simplement tant que la confiance n'est pas atteignable sans reranker.

> En mode léger, mettre `RERANK_ENABLED=false` dans `.env` (déjà le défaut documenté) supprime le warning « rerank indisponible » à chaque requête.

---

## Architecture

```
Client ──widget──► POST /chat (SSE streaming)
                      │
                      ▼
        LangGraph : classify → retrieve → draft → guardrail → decide
                      │            │                  │          │
                  intent      RAG hybride        anti-halluc.   confiance >= 0.85 ?
                              (vecteur+BM25         (RAG-only,    ├─ oui -> auto-send
                               +RRF+rerank)          citation,    └─ non -> escalade
                                                     score)              │
                                                                         ▼
                                              inbox humaine (/admin/inbox)
                                              historique + brouillon + sources
                                              -> l'humain répond -> resolved
```

- **État persisté** : checkpointer Postgres (AsyncPostgresSaver) — une conversation escaladée survit à un redémarrage.
- **Garde-fous in-graph** (v0) : réponse contrainte au contexte récupéré, citation obligatoire, score de confiance dérivé des scores de rerank (sigmoid). NeMo Guardrails différé en v1.
- **Canal-agnostique** : le widget est le 1ᵉʳ canal ; email/Telegram/Slack/WhatsApp en v1.

### Modules

```
src/
  rag/       pipeline retrieval hybride (embed, vecteur, lexical, fusion RRF, rerank)
  agent/     graphe LangGraph, nœuds, garde-fous, checkpointer, streaming
  routers/   chat (public SSE), admin_ingest, admin_inbox, admin_dashboard, search, health
  eval/      CLI éval RAGAS offline (python -m src.eval)
  models/    Document, Chunk, Conversation, Message (ORM SQLAlchemy)
  ingestion/ crawl + upload + parsing (Docling) + chunking
frontend/
  widget/    widget chat embeddable (Vite IIFE, Shadow DOM)
  inbox/     SPA admin (inbox handoff + dashboard)
alembic/     migrations typées 0001->0005
eval/        golden.jsonl (dataset d'éval FR)
```

---

## Endpoints

| Endpoint | Auth | Rôle |
|----------|------|------|
| `POST /chat` | public (rate-limit + CORS) | conversation client, réponse SSE streamée |
| `POST /admin/search` | `X-Admin-Key` | tester le pipeline RAG isolément |
| `POST /admin/agent` | `X-Admin-Key` | tester l'agent bout-en-bout |
| `POST /admin/ingest/*` | `X-Admin-Key` | crawl / upload / liste / delete de la KB |
| `GET /admin/inbox` · `/{id}` · `POST /{id}/reply` | `X-Admin-Key` | inbox handoff humain |
| `GET /admin/conversations` · `/admin/stats` | `X-Admin-Key` | dashboard (liste, taux de résolution, escalades) |
| `GET /healthz` · `/readyz` | public | liveness / readiness (postgres+redis) |

---

## Développement

```bash
# Tests (Postgres réel requis — pas de mock DB)
docker run -d --name zolv-test-pg -e POSTGRES_USER=zolv -e POSTGRES_PASSWORD=testpass \
  -e POSTGRES_DB=zolv_test -p 5432:5432 pgvector/pgvector:pg16

export DATABASE_URL="postgresql+asyncpg://zolv:testpass@localhost:5432/zolv_test"
export REDIS_URL="redis://localhost:6379/0" LITELLM_MASTER_KEY="sk-test-master-key" \
  ADMIN_API_KEY="test-admin-key-0123456789"
python -m alembic upgrade head
python -m pytest --cov=src --cov-report=term-missing

# Éval qualité RAG (nécessite LiteLLM/Infinity en service)
# Les deps éval (ragas, langchain) sont un groupe optionnel — non installées dans l'image Docker.
uv sync --group eval      # en local, OU dans le container :
# docker compose exec -u root api python -m ensurepip && \
# docker compose exec -u root api python -m pip install 'ragas==0.4.3' 'langchain-community<0.4' 'langchain-openai' 'datasets'
python -m src.eval        # -> eval/report.json + table
```

Tests : **160 passants, ~86 % de couverture** (Postgres réel ; LLM mocké via `pytest_httpx`).

### Frontend

```bash
cd frontend/widget && npm install && npm run build   # -> dist/widget.iife.js
cd ../inbox        && npm install && npm run build    # -> dist/ (SPA admin)
```

---

## Configuration (.env)

| Variable | Rôle |
|----------|------|
| `POSTGRES_USER/PASSWORD/DB`, `DATABASE_URL` | base Postgres |
| `REDIS_URL` | file de jobs Arq |
| `LITELLM_MASTER_KEY` | clé maître du proxy LiteLLM (changez-la) |
| `OPENAI_API_KEY` / `ANTHROPIC_API_KEY` | BYO clé LLM (au moins une) |
| `ADMIN_API_KEY` | protège tous les endpoints `/admin/*` (changez-la) |
| `CONFIDENCE_THRESHOLD` | seuil auto-send/escalade (défaut 0.85) |
| `CLASSIFY_MODEL` / `DRAFT_MODEL` | alias LiteLLM (classification / rédaction) |
| `CHAT_CORS_ORIGINS` | origines autorisées pour le widget (défaut `*` — restreindre en prod) |
| `CRAWL_MAX_PAGES` / `CRAWL_MAX_DEPTH` | bornes anti-DoS du crawl |

Secrets : jamais committés (`.env` est gitignored).

---

## Statut

**v0 MVP — code complet sur les 6 phases** (fondation, ingestion, RAG, agent + garde-fous, widget + handoff, dashboard + éval). Tests verts sur Postgres réel.

Vérifications humaines en attente (navigateur / services live) : voir les fichiers `*-HUMAN-UAT.md` sous `.planning/phases/` (widget streaming, inbox/dashboard, crawl/upload e2e, run RAGAS live).

Roadmap v1 (hors scope v0) : canaux email/Telegram/Slack/WhatsApp, observabilité Langfuse + traces, gate CI DeepEval, LLM-as-judge runtime, multi-tenant/RBAC.

---

## Licence

Cœur sous **AGPL-3.0** (protège contre la copie-revente SaaS). Dossier `/ee` propriétaire prévu pour les fonctions entreprise. L'IA est comprise dans l'open source (anti-Chatwoot).

## Documents

- [CAHIER-DES-CHARGES.md](CAHIER-DES-CHARGES.md) — cadrage produit complet.
- [docs/RESEARCH-APPENDIX.md](docs/RESEARCH-APPENDIX.md) — recherche sourcée.
