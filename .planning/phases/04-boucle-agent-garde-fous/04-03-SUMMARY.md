---
phase: "04"
plan: "03"
subsystem: agent-loop
tags: [langgraph, stategraph, checkpointer, fastapi-lifespan, run-agent, routing-conditionnel, smalltalk-short-circuit, agent-03, agent-04]
dependency_graph:
  requires: [04-01, 04-02]
  provides: [build_graph, run_agent, POST /admin/agent, lifespan-checkpointer]
  affects: [05-inbox-humain]
tech_stack:
  added: []
  patterns:
    - StateGraph 5 noeuds avec add_conditional_edges (routing smalltalk court-circuit)
    - functools.partial pour injection session dans retrieve_node/decide_node
    - Wrappers transparents pour patchabilite pytest (module-attribute reference au moment invocation)
    - FastAPI lifespan asynccontextmanager init/close checkpointer psycopg
    - run_agent() pointe sur module-attribute get_checkpointer (patchable par tests)
key_files:
  created:
    - src/agent/graph.py
    - src/agent/runner.py
    - src/routers/admin_agent.py
  modified:
    - src/agent/__init__.py
    - src/main.py
decisions:
  - "build_graph(checkpointer, session=None) — session optionnelle : None pour tests unitaires graph (wrappers transparents), fournie dans run_agent (injection via partial)"
  - "Wrappers transparents dans build_graph au lieu de references directes — les patches pytest sur src.agent.nodes.*.node_fn sont respectes car le wrapper appelle le module-attribute au moment de l invocation, pas a la compilation du graphe"
  - "runner.py importe checkpointer via module (import src.agent.checkpointer as _mod) — patch(src.agent.checkpointer.get_checkpointer) dans test_runner fonctionne"
  - "admin_agent.py : session ouverte via async_session_factory pour la creation/recuperation conversation ET pour run_agent — meme session transitee a run_agent puis a build_graph"
metrics:
  duration: "45m"
  completed_date: "2026-06-11"
  tasks_completed: 3
  files_changed: 5
---

# Phase 04 Plan 03: Assemblage boucle agent + endpoint Summary

Assemblage complet de la boucle agent LangGraph : graphe 5 noeuds avec routing conditionnel smalltalk, `run_agent()` point d'entree reusable, `POST /admin/agent` (auth + borne DoS), lifespan FastAPI init/close checkpointer. AGENT-02/03/04 fermes — 7 nouveaux tests GREEN, couverture `src/agent/` a 88%.

## What Was Built

### Task 1 — Graphe LangGraph + run_agent (AGENT-02)

`src/agent/graph.py` : `build_graph(checkpointer, session=None) -> CompiledStateGraph`.

Architecture :
- `START → classify → (route_after_classify) → retrieve|decide`
- `retrieve → draft → guardrail → decide → END`
- Court-circuit smalltalk : `intent == "smalltalk"` → saute retrieve/draft/guardrail, va directement a decide

Injection session : via `functools.partial(node, session=session)` pour retrieve et decide quand session fournie. Quand session=None (tests unitaires), wrappers asynchrones transparents qui delegent au module-attribute — respectent les patches pytest.

`src/agent/runner.py` : `run_agent(message, conversation_id, session) -> dict`.
- Recupere checkpointer via `_checkpointer_mod.get_checkpointer()` (module reference, patchable)
- Construit le graphe avec session bindee
- Invoke avec `thread_id = str(conversation_id)` (AGENT-04)
- Retourne `{decision, draft, confidence, citations, intent}`

`src/agent/__init__.py` : ajout export `run_agent`.

**Commit:** 7041ea1

### Task 2 — POST /admin/agent + lifespan (AGENT-03/04)

`src/routers/admin_agent.py` :
- `AgentRequest(BaseModel)` : `message: str = Field(..., min_length=1, max_length=2000)` (T-04-08 DoS)
- `POST /admin/agent` avec `dependencies=[Depends(require_admin_key)]` (T-04-09)
- Cree/recupere Conversation via `session.get(Conversation, conv_id)`
- Delegue a `run_agent()` — thin wrapper
- Retourne `{**result, "conversation_id": str(conv_id)}`
- Aucun log de `body.message` (T-04-10 anti-PII)

`src/main.py` : lifespan FastAPI avec `init_checkpointer()` / `close_checkpointer()`. Montage `admin_agent.router` en plus des routers existants.

**Commit:** 7cc13a6

### Task 3 — Validation AGENT-04 + suite complète

`tests/agent/test_checkpoint.py::test_checkpoint_persists_across_graph_restart` GREEN :
- Cree checkpoint via graph1.ainvoke avec thread_id
- Recreee graph2 avec le meme checkpointer
- `graph2.aget_state(config)` retourne un state non-None avec values — AGENT-04 prouve

Suite complete : 105 tests passes, 0 echecs, 0 regressions.
Couverture `src/agent/` : **88%** (objectif 80% atteint).

## Deviations from Plan

### Auto-fixed Issues

**1. [Rule 1 - Bug] References directes aux fonctions dans build_graph rendaient les patches pytest inoperants**
- **Found during:** Task 1 verify (test_graph.py)
- **Issue:** `functools.partial(retrieve_node, session=session)` capture la reference a l objet fonction au moment de la compilation du graphe. Les patches `patch("src.agent.nodes.retrieve.retrieve_node")` modifient l attribut du module APRES la capture — le partial continue d appeler la fonction originale.
- **Fix:** Wrappers transparents `async def _retrieve_wrapper(state)` qui font `await _retrieve_mod.retrieve_node(state)` — appellent le module-attribute au moment de l invocation, donc respectent les patches. Pour le cas avec session, `functools.partial` sur le wrapper (qui lui-meme delegue via module ref).
- **Files modified:** `src/agent/graph.py`
- **Commit:** 7041ea1

**2. [Rule 1 - Bug] `from src.agent.checkpointer import get_checkpointer` dans runner.py rendait le patch du test inoperant**
- **Found during:** Task 1 verify (test_runner.py)
- **Issue:** `test_runner.py` patche `src.agent.checkpointer.get_checkpointer` mais `runner.py` avait une reference locale `from ... import get_checkpointer` — la reference locale n est pas affectee par le patch du module.
- **Fix:** `import src.agent.checkpointer as _checkpointer_mod` + `await _checkpointer_mod.get_checkpointer()` — appelle le module-attribute au moment de l invocation.
- **Files modified:** `src/agent/runner.py`
- **Commit:** 7041ea1

## Known Stubs

Aucun stub. Tous les composants sont entierement fonctionnels et cables. Phase 5 utilisera `run_agent()` directement.

## Threat Flags

Mitigations confirmees pour cette wave :

| Mitigation | Fichier | Status |
|------------|---------|--------|
| T-04-08 DoS message | src/routers/admin_agent.py | Field(max_length=2000) |
| T-04-09 Auth | src/routers/admin_agent.py | dependencies=[Depends(require_admin_key)] |
| T-04-10 PII logs | src/routers/admin_agent.py | body.message jamais logue |

Aucune nouvelle surface reseau en dehors de POST /admin/agent (deja dans le threat model).

## Self-Check: PASSED

Files verified present:
- src/agent/graph.py (grep build_graph: OK, grep add_conditional_edges: OK, grep functools.partial: OK)
- src/agent/runner.py (grep run_agent: OK, grep thread_id: OK, grep ainvoke: OK)
- src/routers/admin_agent.py (grep /agent: OK, grep max_length=2000: OK, grep require_admin_key: OK)
- src/main.py (grep lifespan: OK, grep init_checkpointer: OK, grep admin_agent: OK)

Commits verified: 7041ea1, 7cc13a6

Tests: 7/7 passes (test_graph x2, test_checkpoint x1, test_runner x1, test_router_agent x3)
Suite globale: 105 passed, 0 failed, 0 regressions
Couverture src/agent/: 88% >= 80%
