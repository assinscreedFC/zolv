<div align="center">

# Zolv

**L'agent de support client autonome, open source et souverain.**

Résout les tickets routiniers de bout en bout — **cite ses sources**, escalade en cas de doute, trace chaque décision. Vos données ne quittent jamais votre infra.

[![License: AGPL-3.0](https://img.shields.io/badge/License-AGPL--3.0-blue.svg)](#licence)
[![Python 3.12](https://img.shields.io/badge/python-3.12-3776AB.svg?logo=python&logoColor=white)](https://www.python.org/)
[![Tests](https://img.shields.io/badge/tests-173%20passed-success.svg)](#développement)
[![Coverage](https://img.shields.io/badge/coverage-86%25-success.svg)](#développement)
[![RGPD](https://img.shields.io/badge/RGPD-zéro%20egress-success.svg)](#souveraineté)
[![Self-host](https://img.shields.io/badge/deploy-docker%20compose-2496ED.svg?logo=docker&logoColor=white)](#démarrage-rapide)

</div>

---

Une question client arrive → Zolv la classe, cherche dans votre base de connaissance (RAG hybride + rerank), rédige une réponse **contrainte au contexte** avec citation obligatoire, score sa confiance, et **répond seul** si elle est fiable — sinon il **escalade vers un humain** avec l'historique et un brouillon prêt. Le tout via un seul `docker compose up`, avec **votre** clé LLM, sans jamais envoyer vos données à un tiers.

> **Core value** : une question → une réponse correcte **sourcée**, ou une escalade propre. La confiance (anti-hallucination, citation obligatoire, éval au cœur) prime sur l'autonomie maximale.

## Pourquoi Zolv

Le créneau « agent de support autonome, open source et self-hostable » est libre :

| | Zolv | Intercom Fin · Sierra · Decagon · Ada | Chatwoot |
|---|:---:|:---:|:---:|
| Open source | ✅ AGPL-3.0 | ❌ propriétaire | ✅ |
| IA incluse (gratuite) | ✅ | ❌ ($$$/résolution) | ❌ (add-on payant) |
| Self-host / souverain | ✅ zéro egress | ❌ cloud US | ✅ |
| BYO clé LLM | ✅ | ❌ | partiel |
| Citation obligatoire + anti-hallucination | ✅ in-graph | opaque | n/a |
| Éval qualité intégrée (RAGAS) | ✅ | ❌ | ❌ |

Cible : **PME/ETI européennes** que les solutions US à 30 k$+/an ignorent, et **devs** qui veulent un agent qu'ils contrôlent.

## Démarrage rapide

Prérequis : Docker + Docker Compose, et une clé LLM. **Pas envie de payer ?** [Plusieurs fournisseurs sont gratuits](#démarrer-sans-payer-llm-gratuits).

```bash
git clone <repo> zolv && cd zolv

# 1. Configurer
cp .env.example .env
#   éditer .env : renseigner UNE clé LLM (GITHUB_MODELS_KEY gratuit, ou OPENAI/ANTHROPIC)
#   changer POSTGRES_PASSWORD / LITELLM_MASTER_KEY / ADMIN_API_KEY

# 2. Lancer toute la stack (API + widget + inbox + migrations, build inclus)
docker compose up --build
```

Démarrage : Postgres + Redis + Infinity (embeddings, ~1-2 min au 1ᵉʳ boot) + LiteLLM + migrations + API + worker.

| Service | URL |
|---------|-----|
| **API** | http://localhost:8000 (`/healthz`, `/chat`, `/admin/*`) |
| **Widget** | `http://localhost:8000/widget/widget.iife.js` (à injecter via `<script>`) |
| **Inbox + Dashboard admin** | http://localhost:8000/admin-inbox/ (clé `ADMIN_API_KEY`) |

Puis : ouvrez l'admin, **uploadez un document** (ou crawlez une URL), et posez une question au widget. Démo locale prête à l'emploi : [`widget-demo.html`](widget-demo.html).

> Sans clé LLM valide, la stack démarre quand même : retrieval et embeddings (Infinity) tournent sans clé externe, mais l'agent ne peut pas rédiger.

### Intégrer le widget sur n'importe quel site

```html
<script src="https://votre-domaine/widget/widget.iife.js"
        data-api="https://votre-domaine"></script>
```

Une bulle de chat apparaît en bas à droite. Isolation totale (Shadow DOM) — aucun conflit CSS avec votre site.

## Démarrer sans payer (LLM gratuits)

Zolv route les appels LLM via LiteLLM (BYO clé). Plusieurs fournisseurs offrent un tier gratuit, déjà câblés avec **fallback automatique** (`litellm/config.yaml`) :

| Fournisseur | Quota gratuit | Clé |
|-------------|---------------|-----|
| **GitHub Models** | dev/dogfooding | token GitHub (scope models) → `GITHUB_MODELS_KEY` |
| **Groq** (llama-3.3-70b) | ~1000 req/jour, très rapide | https://console.groq.com/keys → `GROQ_API_KEY` |
| **Google AI Studio** (Gemini) | 20 req/jour/modèle | https://aistudio.google.com/apikey → `GEMINI_API_KEY` |

Chaîne de fallback : GitHub Models → Groq → Gemini. Si l'un est rate-limité (429), LiteLLM bascule automatiquement. Pour la prod souveraine, pointez vers votre propre endpoint (vLLM, Ollama, Mistral EU…).

## Profils de déploiement

La différence tient au **reranker** (cross-encoder `bge-reranker-v2-m3`), qui produit les scores de pertinence dont l'agent a besoin pour décider entre **répondre seul** et **escalader**.

| Profil | RAM | Reranker | Comportement |
|--------|-----|----------|--------------|
| **Léger** (défaut) | ~8 Go | off | Mode assistant : confiance plafonnée ~0.73 < seuil 0.85 → **escalade systématique**. Sûr, zéro hallucination, mais ne résout rien en autonomie. |
| **Standard** (prod) | ~16 Go | on | Autonomie : les vrais scores du reranker dépassent 0.85 → l'agent **auto-envoie** les réponses fiables, escalade le reste. |

```bash
docker compose up -d                                                         # Léger
docker compose -f docker-compose.yml -f docker-compose.standard.yml up -d     # Standard
```

Le seuil d'auto-envoi (`CONFIDENCE_THRESHOLD=0.85`) est **identique** sur les deux profils : on n'abaisse jamais le seuil pour gagner en autonomie. La confiance prime — c'est le contrat anti-hallucination.

## Comment ça marche

```
Client ──widget──► POST /chat (SSE streaming)
                      │
                      ▼
        LangGraph : classify → retrieve → draft → guardrail → decide
                       │           │          │         │         │
                    intent    RAG hybride  contraint  citation  confiance ≥ 0.85 ?
                              (vecteur+BM25  au contexte obligatoire  ├─ oui → auto-send
                               +RRF+rerank)                            └─ non → escalade
                                                                              │
                                                                              ▼
                                                      inbox humaine (/admin/inbox)
                                                      historique + brouillon + sources
                                                      → l'humain répond → resolved
```

- **État persisté** : checkpointer Postgres (`AsyncPostgresSaver`) — une conversation escaladée survit à un redémarrage.
- **Garde-fous in-graph** : réponse contrainte au contexte récupéré, citation obligatoire, score de confiance dérivé du rerank (sigmoid). Robuste multi-LLM (citations normalisées — fonctionne avec Llama/Mistral, pas que OpenAI).
- **Canal-agnostique** : le widget est le 1ᵉʳ canal ; email/Telegram/Slack/WhatsApp en v1.
- **Qualité mesurée** : éval RAGAS offline contre un golden dataset FR (faithfulness 0.889 mesuré).

## Stack

| Couche | Techno |
|--------|--------|
| API | FastAPI (async) |
| Agent | LangGraph — 5 nœuds, état persisté Postgres |
| Retrieval | pgvector HNSW + Postgres FTS (BM25) → RRF → rerank cross-encoder |
| Embeddings / rerank | Infinity (bge-m3 + bge-reranker-v2-m3), self-host CPU |
| Routing LLM | LiteLLM (BYO clé, fallback multi-fournisseurs) |
| Jobs | Arq + Redis |
| Frontend | React + Vite — widget Shadow DOM + SPA admin inbox/dashboard |
| Éval | RAGAS offline (faithfulness / answer relevancy / context precision) |
| DB | Postgres 16 + pgvector |

### Souveraineté

Tout est self-host. Embeddings, rerank et juge d'éval sont routés **en local**. La seule donnée qui sort de votre infra est l'appel au LLM via **votre** clé — et vous pouvez le pointer vers un modèle local (vLLM/Ollama) pour un **zéro egress total**. RGPD natif, conçu pour la souveraineté.

### Structure

```
src/
  rag/        pipeline retrieval hybride (embed, vecteur, lexical, fusion RRF, rerank)
  agent/      graphe LangGraph, nœuds, garde-fous, checkpointer, streaming
  routers/    chat (public SSE), admin_ingest, admin_inbox, admin_dashboard, search, health
  ingestion/  crawl + upload + parsing (Docling) + chunking
  eval/       CLI éval RAGAS offline (python -m src.eval)
  models/     Document, Chunk, Conversation, Message (ORM SQLAlchemy)
frontend/
  widget/     widget chat embeddable (Vite IIFE, Shadow DOM)
  inbox/      SPA admin (inbox handoff + dashboard)
alembic/      migrations typées 0001→0005
eval/         golden.jsonl (dataset d'éval FR)
```

## Endpoints

| Endpoint | Auth | Rôle |
|----------|------|------|
| `POST /chat` | public (rate-limit + CORS) | conversation client, réponse SSE streamée |
| `POST /admin/search` | `X-Admin-Key` | tester le pipeline RAG isolément |
| `POST /admin/agent` | `X-Admin-Key` | tester l'agent bout-en-bout |
| `POST /admin/ingest/*` | `X-Admin-Key` | crawl / upload / liste / delete de la KB |
| `GET /admin/inbox` · `/{id}` · `POST /{id}/reply` | `X-Admin-Key` | inbox handoff humain |
| `GET /admin/conversations` · `/admin/stats` | `X-Admin-Key` | dashboard (liste, taux de résolution, escalades) |
| `GET /healthz` · `/readyz` | public | liveness / readiness (postgres + redis) |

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
```

**173 tests, 86 % de couverture** (Postgres réel ; LLM mocké via `pytest_httpx`).

```bash
# Éval qualité RAG (nécessite LiteLLM/Infinity en service)
# Deps éval = groupe optionnel (non installé dans l'image Docker)
uv sync --group eval        # en local
python -m src.eval          # -> eval/report.json + table RAGAS

# Frontend
cd frontend/widget && npm install && npm run build   # -> dist/widget.iife.js
cd ../inbox        && npm install && npm run build    # -> dist/ (SPA admin)
```

## Configuration (`.env`)

| Variable | Rôle |
|----------|------|
| `POSTGRES_*`, `DATABASE_URL` | base Postgres |
| `REDIS_URL` | file de jobs Arq |
| `LITELLM_MASTER_KEY` | clé maître du proxy LiteLLM (**changez-la**) |
| `GITHUB_MODELS_KEY` / `GROQ_API_KEY` / `GEMINI_API_KEY` / `OPENAI_API_KEY` / `ANTHROPIC_API_KEY` | BYO clé LLM (au moins une) |
| `ADMIN_API_KEY` | protège tous les `/admin/*` (**changez-la**) |
| `CONFIDENCE_THRESHOLD` | seuil auto-send/escalade (défaut 0.85) |
| `RERANK_ENABLED` | active le reranker (profil Standard) |
| `CLASSIFY_MODEL` / `DRAFT_MODEL` | alias LiteLLM (classification / rédaction) |
| `CHAT_CORS_ORIGINS` | origines autorisées pour le widget (`*` par défaut — **restreindre en prod**) |
| `CRAWL_MAX_PAGES` / `CRAWL_MAX_DEPTH` | bornes anti-DoS du crawl |

Secrets jamais committés (`.env` est gitignored).

## Statut

**v1.0 MVP — shippé** (6 phases : fondation, ingestion, RAG, agent + garde-fous, widget + handoff, dashboard + éval). 173 tests verts sur Postgres réel, 86 % de couverture, flux client→réponse→escalade→inbox prouvé bout-en-bout.

**Roadmap v1** : canaux email/Telegram/Slack/WhatsApp, observabilité Langfuse + traces, gate CI DeepEval, LLM-as-judge runtime, multi-tenant/RBAC, connecteur e-commerce.

## Licence

Cœur sous **AGPL-3.0** — protège contre la copie-revente SaaS, tout en gardant l'IA ouverte (anti-Chatwoot). Un dossier `/ee` propriétaire est prévu pour les fonctions entreprise.

## Documents

- [CAHIER-DES-CHARGES.md](CAHIER-DES-CHARGES.md) — cadrage produit complet
- [docs/RESEARCH-APPENDIX.md](docs/RESEARCH-APPENDIX.md) — recherche sourcée
