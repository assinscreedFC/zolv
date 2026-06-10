# Phase 4: Boucle agent + garde-fous - Context

**Gathered:** 2026-06-11
**Status:** Ready for planning
**Mode:** Smart discuss (autonomous) — 4 grey areas, all recommended answers accepted

<domain>
## Phase Boundary

L'agent résout une question client de bout en bout : classification de l'intention →
sélection de la stratégie de retrieval → rédaction contrainte au contexte → garde-fous
anti-hallucination → décision auto-send (confiance ≥ 0,85) ou escalade. L'état du graphe
LangGraph persiste en Postgres pour qu'une conversation escaladée survive à un redémarrage.

Couvre AGENT-01..04 + GUARD-01..03. **N'inclut PAS** l'inbox humain réel ni le widget/canal
(Phase 5), ni le dashboard/éval (Phase 6). Pas de vraie UI dans cette phase (backend agent).
</domain>

<decisions>
## Implementation Decisions

### GA1 — Graphe LangGraph & état (AGENT-02, AGENT-04)
- **Découpage en 5 nœuds** exact cahier : `classify → retrieve → draft → guardrail → decide`.
- **Persistance** via `langgraph-checkpoint-postgres` (AsyncPostgresSaver) sur la **même** base Postgres — nouvelle dépendance. Honore AGENT-04 (escalade survit au redémarrage) sans nouvelle infra.
- **Schéma state** = `TypedDict` : `message, intent, passages, draft, citations, confidence, decision` (+ `conversation_id`).
- **Table `conversations`** (migration 0004) : `id (UUID), status, channel, created_at, updated_at`. Son `id` sert de **thread_id** LangGraph → survit aux redémarrages et reste lisible par le dashboard Phase 6. `status ∈ {open, auto_sent, escalated}`.

### GA2 — Classification (AGENT-01)
- **Méthode** : LLM **petit modèle** via LiteLLM, **sortie structurée JSON** (pas de règles mots-clés).
- **Taxonomie v0** : `kb_question`, `order_status`, `return`, `smalltalk`, `other`.
- **Stratégie retrieval pilotée par l'intent** : `smalltalk` court-circuite le retrieval (réponse directe ou escalade) ; les autres déclenchent le pipeline RAG.
- **Modèle** : alias LiteLLM **cheap** dédié à la classification (distinct du modèle de rédaction). Alias config, pas en dur.

### GA3 — Garde-fous (GUARD-01/02/03)
- **Garde-fous in-graph déterministes en v0 — NeMo Guardrails DIFFÉRÉ.** Écart **assumé** vs stack verrouillé (§0 cahier cite NeMo). Justification : les 3 garanties sont des checks déterministes (grounding, citation, score) mieux exécutés dans le nœud `guardrail` ; NeMo ajoute un runtime Colang + service self-host pour peu de valeur v0. NeMo pourra wrapper le graphe plus tard sans migration.
- **GUARD-01 (RAG-only)** : prompt de rédaction strictement contraint aux passages récupérés ; si aucun passage au-dessus d'un seuil de pertinence → **pas de draft, escalade directe**.
- **GUARD-02 (citation)** : la réponse doit référencer les `id`/source des passages utilisés ; **citation invalide ou absente → confiance basse → escalade**.
- **GUARD-03 (score)** : **confiance hybride dérivée des scores rerank** des passages cités (+ pénalité si citation manquante), pas un self-report LLM (plus fiable).

### GA4 — Décision & escalade (AGENT-03)
- **Seuil** : auto-send si `confidence >= 0.85` sinon escalade — exposé via `settings.CONFIDENCE_THRESHOLD` (pas en dur).
- **Escalade v0** : marque `conversation.status = escalated` + persiste le `draft` (pour reprise humaine) + log structuré. **Pas de notification/inbox** (Phase 5).
- **Observabilité** : **logs structurés** décision + confiance + intent maintenant (critère succès #4 « observable via logs »). Spans OTel/Laminar = optionnels, discrétion planning.
- **Surface de test** : fonction réutilisable `run_agent(...)` (appelée par Phase 5) **+ endpoint mince** `POST /admin/agent` (réutilise l'auth `X-Admin-Key`).

### Claude's Discretion
- Découpage interne du module `src/agent/` (graph, nodes, state, guardrails).
- Prompts exacts (classify, draft), format des citations dans la réponse.
- Seuil de pertinence « hors-contexte » (floor sur le score rerank du top passage).
- Formule exacte de la confiance hybride (mapping scores rerank → [0,1]).
- Aliases LiteLLM concrets (modèle classify vs draft) — BYO clé, config.json/env.
- Schéma précis de la table `conversations` au-delà des champs cœur.
</decisions>

<code_context>
## Existing Code Insights

### Reusable Assets
- `src/rag/pipeline.py::retrieve(...) -> list[RankedPassage]` — pipeline RAG complet (embed→vecteur+lexical→RRF→rerank), appelé par le nœud `retrieve`.
- `src/rag/models.py::RankedPassage` — porte `text, relevance_score, document_id, title, source_url|filename, page_no, headings, chunk_index` → tout ce qu'il faut pour GUARD-02 (citation) et GUARD-03 (score).
- `src/config.py::settings` — pattern pydantic-settings ; ajouter `CONFIDENCE_THRESHOLD`, aliases modèles classify/draft.
- `src/routers/admin_auth.py` — auth `X-Admin-Key` timing-safe (Phase 2), réutilisée par `POST /admin/agent`.
- `src/db.py` — engine/session async SQLAlchemy ; même DB pour le checkpointer LangGraph.
- `src/models/` + Alembic (`0001..0003`) — pattern migration typée ; migration `0004` pour `conversations`.
- LiteLLM déjà routé pour embeddings/rerank (Infinity) — réutiliser l'abstraction pour les appels LLM classify/draft.

### Established Patterns
- Migrations Alembic typées (API typée ; `op.execute` réservé aux fonctions SQL).
- Tests pytest + **vrai Postgres** (pas de mock DB) ; `tests/conftest.py` fournit `db_session` ; conftest spécifique par domaine (`tests/rag/conftest.py`).
- Endpoints admin sous `src/routers/`, montés dans `src/main.py`, bornes DoS sur les entrées.
- Appels réseau LLM mockés via `pytest_httpx` (cf. tests rerank/pipeline).

### Integration Points
- `src/main.py` — monter `POST /admin/agent`.
- Nouveau module `src/agent/` (graph LangGraph + nodes + state + guardrails).
- Migration `0004_conversations.py`.
- `pyproject.toml` — ajouter `langgraph` + `langgraph-checkpoint-postgres`.
</code_context>

<specifics>
## Specific Ideas

- Seuil de confiance **0,85** figé par les critères de succès ROADMAP (AGENT-03).
- Boucle exacte imposée : `classify → retrieve → draft → guardrail → decide` (AGENT-02).
- Souveraineté : zéro egress hors LLM BYO ; le checkpointer reste sur le Postgres local.
- Écart documenté vs cahier : garde-fous in-graph au lieu de NeMo Guardrails en v0.
</specifics>

<deferred>
## Deferred Ideas

- NeMo Guardrails (Colang runtime) — wrapper possible post-v0.
- Inbox humain réel + notification d'escalade — Phase 5.
- Streaming SSE/WebSocket de la réponse — Phase 5 (widget).
- Spans OTel/Laminar complets + éval RAGAS — Phase 6.
- Cache de réponses / petits modèles par tâche (optimisation coût) — au-delà du périmètre v0 strict.
</deferred>
