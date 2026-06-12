# Roadmap: Zolv — v0 MVP

## Overview

De zéro à un agent de support autonome, fiable et auditable. La séquence suit les dépendances techniques : fondation Docker d'abord, puis la base de connaissance, puis le moteur RAG, puis la boucle agent avec ses garde-fous, puis l'exposition via le widget et le handoff humain, et enfin le pilotage (dashboard + éval offline). Chaque phase délivre une capacité vérifiable que la suivante peut consommer.

## Phases

- [x] **Phase 1: Fondation infra** - Stack Docker Compose complète opérationnelle, LiteLLM BYO key configuré
 (completed 2026-06-10)
- [x] **Phase 2: Ingestion connaissance** - Admin peut peupler la KB via crawl et upload de fichiers
 (completed 2026-06-10)
- [x] **Phase 3: Pipeline RAG** - Retrieval hybride pgvector+BM25, rerank cross-encoder, passages sourcés
 (completed 2026-06-10)
- [x] **Phase 4: Boucle agent + garde-fous** - Agent LangGraph complet avec décision auto-send/escalade et garde-fous anti-hallucination
 (completed 2026-06-11)
- [x] **Phase 5: Canal widget + handoff** - Widget embeddable streaming, API `/chat`, escalade humaine contextuelle
 (completed 2026-06-11)
- [x] **Phase 6: Dashboard + éval** - Pilotage minimal des conversations et éval offline RAGAS (completed 2026-06-11)

## Phase Details

### Phase 1: Fondation infra
**Goal**: La stack technique complète tourne en une commande, prête à accueillir le code applicatif
**Depends on**: Nothing (first phase)
**Requirements**: DEPLOY-01, DEPLOY-02
**Success Criteria** (what must be TRUE):
  1. `docker compose up` démarre tous les services (API, worker, Postgres, Redis, LiteLLM) sans erreur
  2. L'API FastAPI répond sur son port avec un endpoint `/healthz` retournant 200
  3. Une clé LLM externe (OpenAI ou Anthropic) est configurable via variable d'environnement et LiteLLM la route correctement
  4. Les migrations de schéma Postgres s'appliquent au démarrage (Alembic ou équivalent)
**Plans**: 3 plans (3 waves)
  - [x] 01-01-PLAN.md — Scaffolding monorepo + config fail-fast + FastAPI /healthz/readyz + infra test (Wave 0)
  - [x] 01-02-PLAN.md — Alembic async + migration baseline pgvector idempotente
  - [x] 01-03-PLAN.md — Docker orchestration (6 services) + LiteLLM BYO key + checkpoint cold start

### Phase 2: Ingestion connaissance
**Goal**: L'admin peut peupler la base de connaissance depuis un site web ou des fichiers — les documents sont stockés et prêts pour l'indexation
**Depends on**: Phase 1
**Requirements**: INGEST-01, INGEST-02, INGEST-03
**Success Criteria** (what must be TRUE):
  1. Admin peut soumettre une URL et voir les pages du site apparaître dans la KB après crawl
  2. Admin peut uploader un PDF, un DOCX ou un fichier Markdown et le voir ingéré avec succès (parsing Docling)
  3. Les documents ingérés sont automatiquement découpés en chunks et leurs embeddings sont stockés dans pgvector
  4. La KB reflète les documents ingérés et peut être listée/interrogée via l'API admin
**Plans**: 6 plans (5 waves)
  - [ ] 02-01-PLAN.md — Wave 0: stubs tests RED + conftest étendu (db_session, admin_key, embed mock)
  - [x] 02-02-PLAN.md — Modèles Document/Chunk + migration Alembic HNSW dim 1024
  - [x] 02-03-PLAN.md — Infra embeddings: container Infinity bge-m3 + route LiteLLM + deps + Settings fail-fast + volume uploads_tmp
  - [x] 02-04-PLAN.md — Modules métier: crawler (borné domaine + SSRF guard), parser Docling, embedder batch
  - [x] 02-05-PLAN.md — Repos upsert/cascade + pipeline parse→chunk→embed→index + jobs Arq scoped session
  - [ ] 02-06-PLAN.md — API admin (crawl/upload/list/delete) auth X-Admin-Key timing-safe + checkpoint e2e

### Phase 3: Pipeline RAG
**Goal**: Étant donné une question, le système récupère les passages les plus pertinents de la KB avec leur source, prêts pour la rédaction
**Depends on**: Phase 2
**Requirements**: RAG-01, RAG-02, RAG-03
**Success Criteria** (what must be TRUE):
  1. Une requête de recherche retourne des résultats issus de la recherche hybride (scores vecteur + BM25 fusionnés)
  2. Les candidats retournés sont rerankés par le cross-encoder avant d'être exposés
  3. Chaque passage retourné porte une référence à son document source (titre, URL ou nom de fichier)
  4. Le pipeline RAG est testable de façon isolée via un endpoint ou script dédié
**Plans**: 3 plans (3 waves)
  - [x] 03-01-PLAN.md — Wave 1: migration 0003 tsvector/GIN + ORM search_vector + config rerank + Infinity reranker + stubs tests RED + conftest seeding réel
  - [x] 03-02-PLAN.md — Wave 2: composants src/rag/ (RankedPassage, embed_query, retrievers vecteur+lexical, RRF, reranker Infinity)
  - [x] 03-03-PLAN.md — Wave 3: pipeline orchestration (D-04) + endpoint POST /admin/search monté dans main.py

### Phase 4: Boucle agent + garde-fous
**Goal**: L'agent résout une question client de bout en bout — de la classification à la décision auto-send ou escalade — avec des garde-fous anti-hallucination actifs
**Depends on**: Phase 3
**Requirements**: AGENT-01, AGENT-02, AGENT-03, AGENT-04, GUARD-01, GUARD-02, GUARD-03
**Success Criteria** (what must be TRUE):
  1. L'agent classifie l'intention d'un message entrant et sélectionne la stratégie de retrieval appropriée
  2. La réponse rédigée est contrainte au contexte récupéré (pas de génération libre hors contexte)
  3. Chaque réponse inclut une citation vers sa source et un score de confiance numérique
  4. L'agent auto-envoie si confiance >= 0,85 et escalade sinon — le comportement est observable via les logs
  5. L'état du graphe LangGraph persiste en Postgres : une conversation escaladée survit à un redémarrage de l'API
**Plans**: 3 plans (3 waves)
  - [x] 04-01-PLAN.md — Wave 1 (RED-first foundation): deps pinnées + settings agent + modèle/migration 0004 conversations + checkpointer psycopg + suite tests RED
  - [x] 04-02-PLAN.md — Wave 2: composants src/agent/ (AgentState, guardrails GUARD-01/02/03, nœuds classify/retrieve/draft/guardrail/decide)
  - [x] 04-03-PLAN.md — Wave 3: graphe LangGraph + run_agent + POST /admin/agent + lifespan checkpointer (AGENT-02/03/04)
**UI hint**: yes

### Phase 5: Canal widget + handoff
**Goal**: Un client final peut poser une question via le widget et recevoir une réponse streamée ; une conversation escaladée atterrit dans une inbox humaine avec tout le contexte
**Depends on**: Phase 4
**Requirements**: CHAN-01, CHAN-02, CHAN-03, HAND-01, HAND-02
**Success Criteria** (what must be TRUE):
  1. Le widget React s'intègre dans une page HTML via un script tag et affiche une interface de chat fonctionnelle
  2. La réponse de l'agent s'affiche en streaming (SSE ou WebSocket) — les tokens arrivent progressivement dans le widget
  3. L'endpoint `POST /chat` accepte un message JSON et retourne une réponse (synchrone ou streaming)
  4. Une conversation à faible confiance apparaît dans l'inbox humaine avec l'historique complet et le brouillon de l'agent
**Plans**: 5 plans (4 waves)
  - [x] 05-01-PLAN.md — Wave 1 (RED-first foundation): slowapi + Settings CORS/rate-limit + migration 0005 messages + modèle Message + suite tests RED (14)
  - [x] 05-02-PLAN.md — Wave 2: run_agent_stream (LangGraph astream + get_stream_writer) + draft token streaming + POST /chat public SSE + CORS/rate-limit (CHAN-02/03)
  - [x] 05-03-PLAN.md — Wave 3: router /admin/inbox (liste + détail + reply→resolved) X-Admin-Key (HAND-01/02)
  - [x] 05-04-PLAN.md — Wave 3: widget React/Vite IIFE Shadow DOM + useChat SSE + 12 composants (CHAN-01/02)
  - [x] 05-05-PLAN.md — Wave 4: inbox SPA React + Dockerfile frontend-builder + StaticFiles + checkpoint e2e (HAND-01/02)
**UI hint**: yes

### Phase 6: Dashboard + éval
**Goal**: L'admin peut piloter l'agent (conversations, taux de résolution, escalades) et un éval offline RAGAS valide la qualité du pipeline sur un golden dataset
**Depends on**: Phase 5
**Requirements**: DASH-01, DASH-02, EVAL-01
**Success Criteria** (what must be TRUE):
  1. L'admin peut lister les conversations depuis le dashboard avec leur statut (résolue / escaladée)
  2. Le dashboard affiche le taux de résolution et le nombre d'escalades sur une période donnée
  3. La commande d'éval RAGAS s'exécute contre le golden dataset et produit un rapport avec faithfulness, answer relevancy et context precision
**Plans**: 3 plans (2 waves)
  - [x] 06-01-PLAN.md — Backend RED->GREEN : router /admin/conversations + /admin/stats (agg SQL, eval channel exclu)
  - [x] 06-02-PLAN.md — Eval CLI RAGAS offline : src/eval + golden.jsonl + deps [eval] (souverain LiteLLM)
  - [x] 06-03-PLAN.md — Frontend Dashboard : vue SPA (cartes KPI + table conversations), tokens Phase 5
**UI hint**: yes

## Progress

| Phase | Plans Complete | Status | Completed |
|-------|----------------|--------|-----------|
| 1. Fondation infra | 3/3 | Complete   | 2026-06-10 |
| 2. Ingestion connaissance | 6/6 | Complete   | 2026-06-10 |
| 3. Pipeline RAG | 3/3 | Complete   | 2026-06-10 |
| 4. Boucle agent + garde-fous | 3/3 | Complete   | 2026-06-11 |
| 5. Canal widget + handoff | 5/5 | Complete   | 2026-06-11 |
| 6. Dashboard + éval | 3/3 | Complete   | 2026-06-11 |
