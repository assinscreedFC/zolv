---
phase: "04"
plan: "01"
subsystem: agent-foundation
tags: [langgraph, checkpointer, psycopg, litellm, migration, tdd-red]
dependency_graph:
  requires: [03-03]
  provides: [agent-infrastructure, conversations-table, checkpointer-psycopg, red-test-suite]
  affects: [04-02, 04-03]
tech_stack:
  added:
    - langgraph==1.2.4
    - langgraph-checkpoint-postgres==3.1.0
    - psycopg[binary]==3.3.4
    - psycopg-pool==3.3.1
    - litellm==1.88.1
  patterns:
    - AsyncPostgresSaver avec pool psycopg dédié (distinct du pool asyncpg SQLAlchemy)
    - URL conversion postgresql+asyncpg → postgresql pour psycopg
    - TDD RED-first — tests échouent à l'import des modules Wave 2/3
key_files:
  created:
    - src/agent/__init__.py
    - src/agent/checkpointer.py
    - src/models/conversation.py
    - alembic/versions/0004_conversations.py
    - tests/agent/__init__.py
    - tests/agent/conftest.py
    - tests/agent/test_classify.py
    - tests/agent/test_graph.py
    - tests/agent/test_guardrail.py
    - tests/agent/test_decide.py
    - tests/agent/test_checkpoint.py
    - tests/agent/test_runner.py
    - tests/test_router_agent.py
  modified:
    - pyproject.toml
    - src/config.py
    - src/models/__init__.py
decisions:
  - "psycopg[binary] requis sur Windows (pas de libpq — binary wheel contient psycopg_binary)"
  - "Pool psycopg min_size=1 requis (psycopg-pool 3.3.1 valide max_size >= min_size)"
  - "WindowsSelectorEventLoopPolicy dans tests/conftest.py (déjà présent) règle la compatibilité psycopg async"
  - "URL LiteLLM proxy : http://litellm:4000/chat/completions (A3 RESEARCH confirmé via get_requests())"
  - "id composé {document_id}:{chunk_index} dans mock_passages pour aligner avec retrieve_node 04-02"
metrics:
  duration: "176m"
  completed_date: "2026-06-11"
  tasks_completed: 3
  files_changed: 15
---

# Phase 04 Plan 01: Agent Foundation + RED Test Suite Summary

Fondation complète de la phase 4 : deps pinnées, settings agent, modèle ORM Conversation, migration 0004, module checkpointer psycopg dédié, et suite de tests RED définissant le contrat des nœuds LangGraph.

## What Was Built

### Task 1 — Dépendances pinnées + settings agent

Ajout dans `pyproject.toml` des 5 nouvelles dépendances avec pin exact :
`langgraph==1.2.4`, `langgraph-checkpoint-postgres==3.1.0`, `psycopg[binary]==3.3.4`,
`psycopg-pool==3.3.1`, `litellm==1.88.1`. Installation effective via pip.

Dans `src/config.py` : 4 nouveaux champs Settings avec defaults :
- `CONFIDENCE_THRESHOLD = 0.85` (seuil auto-send figé ROADMAP, AGENT-03)
- `RELEVANCE_FLOOR = 0.30` (floor sigmoid top passage, GUARD-01)
- `CLASSIFY_MODEL = "gpt-4o-mini"` (alias LiteLLM classification, GA2)
- `DRAFT_MODEL = "gpt-4o-mini"` (alias LiteLLM rédaction, GA4)

### Task 2 — Modèle Conversation + migration 0004 + checkpointer psycopg

`src/models/conversation.py` : ORM `Conversation` miroir exact de `document.py` —
champs `id (UUID PK)`, `status (String 20)`, `channel (String 20)`, `draft (Text nullable)`,
`created_at`, `updated_at`. Enregistré dans `Base.metadata` via `src/models/__init__.py`.

`alembic/versions/0004_conversations.py` : migration 100% API typée (zero `op.execute`
conformément T-04-02), `down_revision="0003"`, appliquée avec succès sur le Postgres de test.

`src/agent/checkpointer.py` : `init_checkpointer()` / `get_checkpointer()` / `close_checkpointer()`
selon Pattern 2 RESEARCH — pool `AsyncConnectionPool(max_size=5, kwargs={"autocommit": True})`,
URL convertie `replace("postgresql+asyncpg://", "postgresql://")` (Pitfall 1),
`await checkpointer.setup()` idempotent (Pitfall 3), pas de `pipeline=True` (Pitfall 5).
Intégration vérifiée : `checkpoint_migrations` présente après `setup()`.

### Task 3 — Suite de tests RED (Wave 1 — RED-first foundation)

9 fichiers de tests créés dans `tests/agent/` et `tests/test_router_agent.py` :

| Fichier | Requirement | Contrat |
|---------|-------------|---------|
| test_classify.py | AGENT-01 | classify_node + fallback + capture URL A3 |
| test_graph.py | AGENT-02 | routing smalltalk + full pipeline |
| test_guardrail.py | GUARD-01/02/03 | fonctions pures compute_confidence + guardrail_node |
| test_decide.py | AGENT-03 | auto_sent/escalated + intégration Postgres |
| test_checkpoint.py | AGENT-04 | persistance cross-restart (integration) |
| test_runner.py | — | run_agent end-to-end (mock LiteLLM + vrai Postgres) |
| test_router_agent.py | — | 401/422/200 POST /admin/agent |

Fixtures conftest.py : `mock_passages` (id composé `{doc_id}:{chunk_index}`, champ `score` logit brut),
`seeded_conversation` (intégration Postgres), `agent_checkpointer` (pool psycopg dédié pour tests).

**Statut RED confirmé** : 6 fichiers échouent à l'import (`ModuleNotFoundError` sur
`src.agent.nodes`, `src.agent.graph`, `src.agent.guardrails`, `src.agent.runner`) —
exactement le RED attendu. `test_router_agent.py` collecte 3 tests (route non montée).
Aucune régression : 83 tests existants passent.

## Deviations from Plan

### Auto-fixed Issues

**1. [Rule 1 - Bug] psycopg sans binary échoue sur Windows (no libpq)**
- **Found during:** Task 1 verification
- **Issue:** `psycopg==3.3.4` seul → `ImportError: no pq wrapper available` (pas de libpq sur Windows, pas de `psycopg_c`, pas de `psycopg_binary`)
- **Fix:** Pin changé en `psycopg[binary]==3.3.4` + `python -m pip install "psycopg[binary]==3.3.4"` — binary wheel inclut `psycopg_binary`
- **Files modified:** `pyproject.toml`
- **Commit:** 784868c

**2. [Rule 1 - Bug] AsyncConnectionPool requiert min_size dans la vérification**
- **Found during:** Task 2 verify script
- **Issue:** `AsyncConnectionPool(max_size=1)` sans `min_size` → `ValueError: max_size must be greater or equal than min_size` (psycopg-pool 3.3.1 default min_size=4 > max_size=1)
- **Fix:** Script de vérification corrigé avec `min_size=1, max_size=2`
- **Files modified:** aucun fichier source modifié (vérification uniquement)

**3. [Rule 1 - Bug] Windows ProactorEventLoop incompatible avec psycopg async**
- **Found during:** Task 2 verify script
- **Issue:** `asyncio.run()` sur Windows utilise `ProactorEventLoop` → `Psycopg cannot use the 'ProactorEventLoop'`
- **Fix:** Script de vérification utilise `loop_factory=lambda: asyncio.SelectorEventLoop(...)`. En production/tests, `WindowsSelectorEventLoopPolicy` est déjà setté dans `tests/conftest.py` (fix phase précédente)
- **Files modified:** aucun fichier source — `WindowsSelectorEventLoopPolicy` déjà présent dans conftest.py

## Known Stubs

Aucun stub dans les fichiers créés par ce plan. `src/agent/__init__.py` re-exporte
uniquement le checkpointer (implémentation complète), les modules `nodes/`, `graph`,
`runner` arrivent en Wave 2/3 (04-02/04-03).

## Threat Flags

Aucune nouvelle surface réseau ou auth introduite dans ce plan.
La migration 0004 est statique (zero input utilisateur, T-04-02 mitigé).
L'URL DATABASE_URL n'est pas loggée dans `checkpointer.py` (T-04-01 mitigé).
Pool `max_size=5` borné (T-04-03 mitigé).

## Self-Check: PASSED

All created files verified present on disk.
All 3 task commits verified in git log (784868c, dd94e44, e99e8e8).
83 existing tests pass — no regression.
RED test suite: 6 collection errors (ModuleNotFoundError expected) + 3 router tests collected.
