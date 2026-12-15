<div align="center">

# Zolv

**Agent de support client open source et self-host : il répond en citant ses sources, ou il passe la main à un humain.**

[![CI](https://github.com/assinscreedFC/zolv/actions/workflows/ci.yml/badge.svg)](https://github.com/assinscreedFC/zolv/actions/workflows/ci.yml)
[![License: AGPL-3.0](https://img.shields.io/badge/License-AGPL--3.0-blue.svg)](#licence)
[![Python 3.12](https://img.shields.io/badge/python-3.12-3776AB.svg?logo=python&logoColor=white)](https://www.python.org/)
[![Self-host](https://img.shields.io/badge/deploy-docker%20compose-2496ED.svg?logo=docker&logoColor=white)](#démarrage-rapide)

</div>

---

Une question client arrive par le widget, l'e-mail, Telegram, Slack ou WhatsApp. Zolv la classe, cherche dans ta base de connaissance (RAG hybride), rédige une réponse limitée à ce qu'il a trouvé, avec citation obligatoire, puis calcule un score de confiance. Au-dessus du seuil, il répond seul. En dessous, il escalade vers un humain avec l'historique, les sources et un brouillon prêt à envoyer.

Tout tourne chez toi avec `docker compose`, avec ta propre clé LLM.

> Le seuil d'envoi automatique ne baisse jamais pour faire grimper le taux de résolution. Une réponse non sourcée part chez un humain.

## Pourquoi Zolv

| | Zolv | Intercom Fin, Sierra, Decagon, Ada | Chatwoot |
|---|:---:|:---:|:---:|
| Open source | ✅ AGPL-3.0 | ❌ propriétaire | ✅ |
| Agent IA inclus | ✅ | ✅ facturé à la résolution | ❌ add-on payant |
| Self-host, données chez toi | ✅ | ❌ cloud | ✅ |
| Ta propre clé LLM | ✅ | ❌ | partiel |
| Citation obligatoire et garde-fous dans le graphe | ✅ | opaque | n/a |
| Éval qualité intégrée (RAGAS, DeepEval) | ✅ | ❌ | ❌ |

Pour qui : les petites entreprises et les e-commerçants qui veulent un agent de support sans abonnement à la résolution, et les devs qui veulent un agent qu'ils contrôlent.

## Ce que fait Zolv (v2.0)

- **Réponses sourcées** : retrieval hybride (pgvector + recherche plein texte française, fusion RRF, rerank optionnel), réponse contrainte au contexte, citation obligatoire, score de confiance.
- **Escalade humaine** : inbox admin avec historique, sources et brouillon de l'agent. L'humain corrige et répond.
- **Multi-canal** : widget web (Shadow DOM, streaming SSE), e-mail (fils In-Reply-To, filtre des réponses automatiques), Telegram, Slack, WhatsApp (Cloud API, ou WPPConnect en dev). Un canal s'ajoute par un adaptateur, sans toucher l'agent.
- **Connecteur Shopify** (lecture seule) : statut de commande et éligibilité au retour injectés dans le contexte. Les données personnelles Shopify ne sont jamais stockées en base.
- **Apprend des corrections** : chaque correction humaine est journalisée, passe un contrôle qualité DeepEval (≥ 0,85) avant d'entrer dans la base de connaissance, et le seuil de confiance est recalibré chaque nuit dans des bornes fixes.
- **Observabilité locale** : une trace OpenTelemetry par nœud de l'agent (latence, coût), avec masquage des données personnelles. Rien ne part vers un service externe.
- **Éval qualité** : RAGAS hors ligne contre un jeu de questions de référence en français, et un juge LLM échantillonné en production.

## Démarrage rapide

Prérequis : Docker avec Docker Compose, et une clé LLM. [Plusieurs fournisseurs ont une offre gratuite](#démarrer-sans-payer).

```bash
git clone https://github.com/assinscreedFC/zolv.git && cd zolv

# 1. Configurer
cp .env.example .env
#   dans .env : renseigner GROQ_API_KEY (gratuit), et GEMINI_API_KEY en secours
#   et changer POSTGRES_PASSWORD, LITELLM_MASTER_KEY, ADMIN_API_KEY

# 2. Lancer la stack (API, worker, widget, inbox, migrations)
docker compose up --build
```

Au premier démarrage, Infinity télécharge le modèle d'embeddings (1 à 2 minutes).

| Service | URL |
|---------|-----|
| **API** | http://localhost:8000 (`/healthz`, `/chat`, `/admin/*`) |
| **Widget** | `http://localhost:8000/widget/widget.iife.js` (à charger avec une balise `<script>`) |
| **Inbox et dashboard** | http://localhost:8000/admin-inbox/ (clé `ADMIN_API_KEY`) |

Ensuite : ouvre l'admin, ajoute un document (ou crawle une URL), puis pose une question dans le widget. Une page de démo locale est fournie : [`widget-demo.html`](widget-demo.html).

> Sans clé LLM valide, la stack démarre quand même : l'ingestion et la recherche marchent, mais l'agent ne peut pas rédiger.

### Ajouter le widget à un site

```html
<script src="https://ton-domaine/widget/widget.iife.js"
        data-api="https://ton-domaine"></script>
```

Une bulle de chat apparaît en bas à droite. Le widget vit dans un Shadow DOM : aucun conflit avec le CSS du site.

## Démarrer sans payer

Zolv passe par LiteLLM (`litellm/config.yaml`). Par défaut, l'alias `zolv-chat` sert à la classification, à la rédaction et au juge :

| Fournisseur | Rôle | Variable |
|-------------|------|----------|
| **Groq** (`qwen/qwen3.8-27b`) | modèle par défaut, offre gratuite | `GROQ_API_KEY` ([console.groq.com/keys](https://console.groq.com/keys)) |
| **Google AI Studio** (Gemini 2.5 Flash-Lite) | secours, 20 requêtes par jour et par modèle | `GEMINI_API_KEY` ([aistudio.google.com/apikey](https://aistudio.google.com/apikey)) |

Si Groq renvoie une erreur (quota, clé absente), LiteLLM bascule sur Gemini. Avec une clé payante, choisis un autre alias dans `.env` : `DRAFT_MODEL=openai/gpt-4o-mini`, `openai/claude-haiku` ou `openai/claude-sonnet` (le préfixe `openai/` fait passer l'appel par le proxy LiteLLM). Pour ne rien envoyer à l'extérieur, pointe LiteLLM vers ton propre modèle (vLLM, Ollama).

## Profils de déploiement

Le reranker (`bge-reranker-v2-m3`) produit les scores qui permettent à l'agent de répondre seul.

| Profil | RAM | Reranker | Comportement |
|--------|-----|----------|--------------|
| **Léger** (défaut) | ~8 Go | non | Mode assistant : la confiance plafonne vers 0,73, sous le seuil de 0,85, donc tout part en escalade avec un brouillon sourcé. |
| **Standard** | ~16 Go | oui | Les réponses fiables partent seules, le reste est escaladé. |

```bash
docker compose up -d                                                         # Léger
docker compose -f docker-compose.yml -f docker-compose.standard.yml up -d     # Standard
```

Le seuil (`CONFIDENCE_THRESHOLD=0.85`) est le même dans les deux profils.

## Comment ça marche

```
Canal (widget, e-mail, Telegram, Slack, WhatsApp)
        │
        ▼
LangGraph : classify → retrieve → draft → guardrail → decide
              │          │          │         │          │
           intention  RAG hybride  limité   citation   confiance ≥ 0,85 ?
                     (+ Shopify)  au contexte obligatoire ├─ oui → réponse envoyée
                                                          └─ non → escalade
                                                                     │
                                                                     ▼
                                              inbox humaine : historique, sources, brouillon
                                              → correction → contrôle DeepEval → base de connaissance
```

- **État persisté** : checkpointer Postgres (`AsyncPostgresSaver`). Une conversation escaladée survit à un redémarrage.
- **Plusieurs LLM** : les citations sont normalisées et le JSON des réponses est lu même entouré d'un bloc Markdown, ce qui arrive avec Gemini.
- **Webhooks signés** : chaque canal vérifie la signature (HMAC ou jeton secret) et renvoie 403 si elle est fausse.

## Stack

| Couche | Techno |
|--------|--------|
| API | FastAPI (async) |
| Agent | LangGraph, 5 nœuds, état persisté dans Postgres |
| Retrieval | pgvector HNSW + recherche plein texte Postgres, fusion RRF, rerank cross-encoder |
| Embeddings et rerank | Infinity (bge-m3, bge-reranker-v2-m3), sur CPU |
| Ingestion | Docling (PDF, DOCX, Markdown) et crawl d'URL |
| Routage LLM | LiteLLM (ta clé, bascule entre fournisseurs) |
| Jobs | Arq + Redis |
| Canaux | aiogram (Telegram), slack-sdk, aiosmtplib, WhatsApp Cloud API |
| Frontend | React + Vite : widget Shadow DOM, SPA inbox et dashboard |
| Qualité | RAGAS, DeepEval, OpenTelemetry |
| Base | Postgres 16 + pgvector |

### Données

Embeddings, rerank, traces et éval tournent sur ta machine. Le seul appel sortant est celui du LLM, avec ta clé, et tu peux le remplacer par un modèle local.

### Structure

```
src/
  agent/         graphe LangGraph, nœuds, garde-fous, checkpointer, streaming
  rag/           retrieval hybride (vecteur, plein texte, RRF, rerank)
  channels/      adaptateurs e-mail, Telegram, Slack, WhatsApp
  integrations/  Shopify (lecture seule)
  learning/      recalibrage nocturne du seuil de confiance
  ingestion/     crawl, upload, parsing Docling, découpage
  routers/       chat, channels, admin (ingest, inbox, dashboard, agent, search), health
  eval/          éval RAGAS hors ligne, juge LLM, contrôle des corrections
  repos/         accès base (documents, conversations, corrections)
  models/        modèles SQLAlchemy
frontend/
  widget/        widget de chat (Vite IIFE, Shadow DOM)
  inbox/         SPA admin (inbox et dashboard)
alembic/         migrations 0001 à 0008
eval/            golden.jsonl (questions de référence en français)
```

## Endpoints

| Endpoint | Auth | Rôle |
|----------|------|------|
| `POST /chat` | public (limite de débit, CORS) | conversation client, réponse en SSE |
| `POST /channels/{name}/webhook` | signature du canal | messages entrants e-mail, Telegram, Slack, WhatsApp |
| `GET /channels/{name}/webhook` | jeton de vérification | validation du webhook WhatsApp |
| `POST /admin/ingest/upload` · `/crawl` | `X-Admin-Key` | alimenter la base de connaissance |
| `GET /admin/documents` · `DELETE /admin/documents/{id}` | `X-Admin-Key` | lister ou supprimer des documents |
| `GET /admin/inbox` · `/{id}` · `POST /{id}/reply` | `X-Admin-Key` | inbox d'escalade |
| `GET /admin/conversations` · `/admin/stats` | `X-Admin-Key` | dashboard |
| `POST /admin/search` · `/admin/agent` | `X-Admin-Key` | tester le RAG ou l'agent seul |
| `GET /healthz` · `/readyz` | public | liveness, readiness (Postgres et Redis) |

## Développement

```bash
# Tests : Postgres et Redis réels, pas de base simulée
docker run -d --rm --name zolv-test-pg -e POSTGRES_USER=zolv -e POSTGRES_PASSWORD=testpass \
  -e POSTGRES_DB=zolv_test -p 5432:5432 pgvector/pgvector:pg16
docker run -d --rm --name zolv-test-redis -p 6379:6379 redis:7-alpine

uv sync --group dev --group obs
export DATABASE_URL="postgresql+asyncpg://zolv:testpass@localhost:5432/zolv_test"
uv run alembic upgrade head
uv run pytest --cov=src
```

La CI lance la même suite sur Linux, puis vérifie que l'image Docker démarre (API et worker). Les appels LLM sont simulés avec `pytest-httpx`.

```bash
# Éval qualité (LiteLLM et Infinity doivent tourner)
uv sync --group eval
uv run python -m src.eval          # écrit eval/report.json

# Frontend
cd frontend/widget && npm install && npm run build
cd ../inbox        && npm install && npm run build
```

## Configuration (`.env`)

Voir [`.env.example`](.env.example) pour la liste complète, canaux compris.

| Variable | Rôle |
|----------|------|
| `POSTGRES_*`, `DATABASE_URL` | base Postgres |
| `REDIS_URL` | file de jobs Arq |
| `LITELLM_MASTER_KEY` | clé du proxy LiteLLM (**à changer**) |
| `GROQ_API_KEY`, `GEMINI_API_KEY`, `OPENAI_API_KEY`, `ANTHROPIC_API_KEY` | clés LLM (Groq suffit pour démarrer) |
| `CLASSIFY_MODEL`, `DRAFT_MODEL`, `LLM_JUDGE_MODEL` | alias LiteLLM utilisés (`openai/zolv-chat` par défaut) |
| `ADMIN_API_KEY` | protège les routes `/admin/*` (**à changer**) |
| `CONFIDENCE_THRESHOLD` | seuil d'envoi automatique (0,85 par défaut) |
| `RERANK_ENABLED` | active le reranker (profil Standard) |
| `CHAT_CORS_ORIGINS` | origines autorisées pour le widget (`*` par défaut, **à restreindre en prod**) |
| `CRAWL_MAX_PAGES`, `CRAWL_MAX_DEPTH` | limites du crawl |

Le `.env` n'est jamais commité.

## Statut

**v2.0** (juin 2026) : multi-canal, Shopify, boucle d'apprentissage et observabilité, après une v1.0 centrée sur le widget, le RAG et l'escalade.

Ce qui n'est pas encore vérifié en conditions réelles :
- les allers-retours complets avec les vrais services e-mail, Telegram, Slack et WhatsApp (testés avec des simulations) ;
- le profil Standard sur une machine de 16 Go ;
- le contrôle qualité RAGAS en CI, qui demande un jeu de référence pré-calculé avec un vrai LLM (`tools/precompute_golden.py`).

Pistes suivantes : création de retours Shopify après validation humaine, lecture des pièces jointes, identité client commune à tous les canaux.

## Licence

Code sous **AGPL-3.0** : libre à utiliser et à modifier, mais un service hébergé basé sur Zolv doit publier ses modifications. Le dossier `/ee` est réservé à de futures fonctions entreprise.

## Documents

- [CAHIER-DES-CHARGES.md](CAHIER-DES-CHARGES.md) : cadrage produit
- [docs/RESEARCH-APPENDIX.md](docs/RESEARCH-APPENDIX.md) : recherche sourcée
