---
phase: "04"
plan: "02"
subsystem: agent-nodes
tags: [langgraph, litellm, guardrails, sigmoid, anti-hallucination, tdd-green]
dependency_graph:
  requires: [04-01]
  provides: [AgentState, sigmoid, compute_confidence, classify_node, retrieve_node, draft_node, guardrail_node, decide_node]
  affects: [04-03]
tech_stack:
  added: []
  patterns:
    - TypedDict AgentState avec 9 champs JSON-sérialisables (Pitfall 2 checkpointer)
    - sigmoid(logit) normalise scores bruts bge-reranker vers [0,1] (Pitfall 4)
    - LiteLLM acompletion avec litellm.disable_aiohttp_transport=True pour httpx_mock compat
    - sqlalchemy.update() Core SQL dans decide_node pour éviter greenlet cross-loop NullPool+asyncpg
    - seeded_conversation fixture sync avec loop dédiée (évite asyncpg cross-loop)
key_files:
  created:
    - src/agent/state.py
    - src/agent/guardrails.py
    - src/agent/nodes/__init__.py
    - src/agent/nodes/classify.py
    - src/agent/nodes/retrieve.py
    - src/agent/nodes/draft.py
    - src/agent/nodes/guardrail.py
    - src/agent/nodes/decide.py
  modified:
    - tests/agent/conftest.py
decisions:
  - "litellm.disable_aiohttp_transport=True requis — LiteLLM 1.88.1 utilise aiohttp async par défaut, invisible à pytest-httpx qui ne patche que httpx.AsyncHTTPTransport"
  - "decide_node utilise sqlalchemy.update() Core SQL + flush() — session.get()+commit() échoue avec greenlet cross-loop asyncpg NullPool en tests d'intégration"
  - "seeded_conversation fixture rendue synchrone avec new_event_loop() — évite le cross-loop quand un test async utilise db_session après que la fixture a fait du travail asyncpg dans la boucle session"
  - "id de citation construit {document_id}:{chunk_index} dans retrieve_node — RankedPassage n'a pas de champ id natif"
metrics:
  duration: "120m"
  completed_date: "2026-06-11"
  tasks_completed: 3
  files_changed: 9
---

# Phase 04 Plan 02: Agent Nodes + Guardrails (GREEN) Summary

Implémentation complète des composants internes du module `src/agent/` : schéma d'état TypedDict, fonctions pures sigmoid/confiance hybride (GUARD-03), et 5 nœuds LangGraph (classify/retrieve/draft/guardrail/decide). RED tests de Wave 1 maintenant GREEN — AGENT-01 + GUARD-01/02/03 opérationnels.

## What Was Built

### Task 1 — AgentState + fonctions pures guardrails (GUARD-03)

`src/agent/state.py` : `AgentState` TypedDict avec 9 champs JSON-sérialisables.
Constante `INTENTS = ("kb_question", "order_status", "return", "smalltalk", "other")`.

`src/agent/guardrails.py` :
- `sigmoid(x: float) -> float` = `1/(1+exp(-x))` — normalise logits bruts bge-reranker vers [0,1]
- `compute_confidence(passages, citations) -> float` — mean(sigmoid(score)) sur passages cités, 0.0 si vide
- `RELEVANCE_FLOOR` importé de `settings.RELEVANCE_FLOOR` (pas hardcodé)

**Commit:** 06b5cdf

### Task 2 — Nœuds classify + retrieve + draft (AGENT-01, GUARD-01)

`src/agent/nodes/classify.py` :
- `acompletion` avec `response_format={"type": "json_object"}` et `temperature=0.0`
- `CLASSIFY_SYSTEM` prompt statique — le message client dans le rôle `user` uniquement (T-04-04)
- Fallback `intent="other"` si JSON malformé ou hors-taxonomie

`src/agent/nodes/retrieve.py` :
- Appelle `rag_retrieve(session, query, top_k=20, top_n=5)`
- `dataclasses.asdict(p)` + `d["document_id"] = str(...)` + `d["id"] = f"{document_id}:{chunk_index}"`
- Le champ `score` (logit brut) est conservé pour GUARD-03

`src/agent/nodes/draft.py` :
- Retourne `{"draft": None, "citations": []}` si pas de passages (GUARD-01)
- `context_block` construit avec les passages — `.format()` contrôlé (T-04-05)
- Fallback silencieux si LLM échoue → `draft=None`

`tests/agent/conftest.py` : autouse fixture `litellm_use_httpx` (session-scoped) — force `litellm.disable_aiohttp_transport=True`.

**Commit:** 14ce2e2

### Task 3 — Nœuds guardrail + decide (GUARD-01/02/03, AGENT-03)

`src/agent/nodes/guardrail.py` — 6 checks déterministes dans l'ordre Pattern 6 :
1. `GUARD-01:no_passages` — liste vide
2. `GUARD-01:low_relevance` — sigmoid(top_score) < RELEVANCE_FLOOR
3. `GUARD-01:no_draft` — draft falsy
4. `GUARD-02:no_citations` — citations liste vide
5. `GUARD-02:invalid_citations` — aucune citation dans passage_ids
6. GUARD-03 : `compute_confidence(passages, valid_citations)`

`src/agent/nodes/decide.py` :
- Smalltalk → `escalated` + `"SMALLTALK:no_kb_answer"`
- `confidence >= 0.85` → `auto_sent`
- Sinon → `escalated` + `reason`
- `sqlalchemy.update()` Core SQL + `session.flush()` (pas d'ORM get+commit)
- Log structuré JSON sans PII (T-04-06) : jamais `message` ni `draft`

**Commit:** 97b9bd7

## Deviations from Plan

### Auto-fixed Issues

**1. [Rule 1 - Bug] LiteLLM 1.88.1 utilise aiohttp async, invisible à pytest-httpx**
- **Found during:** Task 2 verify (test_classify)
- **Issue:** `litellm.acompletion` avec `api_base` utilise `aiohttp.ClientSession` en async, pas `httpx.AsyncHTTPTransport`. pytest-httpx ne patche que httpx — les mocks ne sont jamais interceptés. Le test timeout avec "Connection error".
- **Fix:** `litellm.disable_aiohttp_transport = True` dans fixture autouse session-scoped `litellm_use_httpx`. Force LiteLLM à utiliser son `AsyncHTTPHandler` httpx → intercepté par `HTTPXMock`.
- **Files modified:** `tests/agent/conftest.py`
- **Commit:** 14ce2e2

**2. [Rule 1 - Bug] asyncpg cross-loop entre seeded_conversation et db_session**
- **Found during:** Task 3 verify (test_escalade)
- **Issue:** `seeded_conversation` (async fixture) ouvrait des connexions asyncpg dans la boucle session (`asyncio_default_fixture_loop_scope=session`). Le test `test_escalade` s'exécute dans une boucle function-scope. Quand `decide_node` utilise `db_session` (qui a déjà une connexion asyncpg issue de seeded_conversation), Python lève `RuntimeError: Future attached to a different loop`.
- **Fix:** `seeded_conversation` rendue synchrone — crée sa propre boucle asyncio via `asyncio.new_event_loop()` et son propre engine SQLAlchemy NullPool. `db_session` du test reste vierge.
- **Files modified:** `tests/agent/conftest.py`
- **Commit:** 97b9bd7

**3. [Rule 1 - Bug] ORM session.get()+commit() échoue sur NullPool+asyncpg en intégration**
- **Found during:** Task 3 verify (test_escalade)
- **Issue:** `decide_node` appelait `session.get(conv_id)` puis `session.commit()` — cela causait `sqlalchemy.exc.InterfaceError: cannot perform operation: another operation is in progress` avec le driver asyncpg NullPool.
- **Fix:** Remplacement par `session.execute(update(...).values(...))` + `session.flush()`. Le Core SQL bypass l'identité ORM et évite les conflits greenlet asyncpg.
- **Files modified:** `src/agent/nodes/decide.py`
- **Commit:** 97b9bd7

## Known Stubs

Aucun stub. Les 5 nœuds sont entièrement fonctionnels. Wave 3 (04-03) connecte ces nœuds dans le graphe LangGraph et implémente `runner.py`.

## Threat Flags

Aucune nouvelle surface réseau ou auth introduite.

Mitigations T-04-04/T-04-05/T-04-06/T-04-07 confirmées :
- T-04-04 (injection classify) : `CLASSIFY_SYSTEM` est une constante, `state["message"]` → rôle `user` uniquement ✓
- T-04-05 (injection draft) : `DRAFT_SYSTEM.format(context_block=...)` contrôlé, jamais interpolé avec message ✓
- T-04-06 (PII logs) : `decide_node` log uniquement `intent/confidence/decision/conversation_id/citations` — pas de `message` ni `draft` ✓
- T-04-07 (hallucination) : `draft=None` si pas de passages + citations validées déterministiquement → confiance 0.0 → escalade ✓

## Self-Check: PASSED

Files verified present on disk:
- src/agent/state.py ✓
- src/agent/guardrails.py ✓
- src/agent/nodes/__init__.py ✓
- src/agent/nodes/classify.py ✓
- src/agent/nodes/retrieve.py ✓
- src/agent/nodes/draft.py ✓
- src/agent/nodes/guardrail.py ✓
- src/agent/nodes/decide.py ✓

Commits verified: 06b5cdf, 14ce2e2, 97b9bd7 (git log confirmed).
15 tests GREEN (test_guardrail.py x10 + test_classify.py x3 + test_decide.py x2).
98 tests passing total — 0 regressions.
