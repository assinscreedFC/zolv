---
phase: 03-pipeline-rag
plan: "03"
subsystem: rag-pipeline-endpoint
tags: [rag, pipeline, fastapi, hybrid-retrieval, rrf, reranker, admin-search]
dependency_graph:
  requires:
    - "03-01: migration 0003 tsvector/GIN + Settings rerank"
    - "03-02: embed_query, vector_retrieve, lexical_retrieve, fusion, reranker, models"
  provides:
    - "retrieve() — orchestration complète D-04 (embed→vector+lexical→RRF→rerank)"
    - "POST /admin/search — endpoint D-08 auth X-Admin-Key, passages sourcés JSON"
  affects:
    - "Phase 04: agent LangGraph consomme retrieve() comme outil RAG"
tech_stack:
  added: []
  patterns:
    - "pipeline séquentiel sur la même session SQLAlchemy (asyncio.gather non sûr sur session partagée)"
    - "cas dégénéré passages vides → retour [] immédiat sans appel reranker"
    - "router search.py importable comme src.routers.search (contrat test monkeypatch)"
    - "SearchRequest Field(ge=1, le=100) top_k / Field(ge=1, le=20) top_n — bornes DoS"
key_files:
  created:
    - "src/rag/pipeline.py"
    - "src/routers/search.py"
  modified:
    - "src/rag/__init__.py"
    - "src/main.py"
decisions:
  - "src/routers/search.py (pas admin_search.py) — contrat test monkeypatch src.routers.search"
  - "appel séquentiel vector_retrieve + lexical_retrieve sur même session (asyncio.gather non sûr)"
  - "retour liste directe (pas envelope {passages:[...]}) — contrat test_router_search vérifie isinstance(data, list)"
metrics:
  duration: "8 minutes"
  completed_date: "2026-06-10"
  tasks_completed: 2
  tasks_total: 2
  files_created: 2
  files_modified: 2
---

# Phase 3 Plan 3: Pipeline RAG + Endpoint /admin/search Summary

**One-liner:** pipeline.retrieve() orchestrant embed→vector+lexical→RRF→rerank exposé via POST /admin/search (auth X-Admin-Key, bornes DoS, passages sourcés D-07).

## What Was Built

### Task 1 — Pipeline RAG d'orchestration (D-04)

`src/rag/pipeline.py` : `async def retrieve(session, query, top_k=20, top_n=5, ef_search=40, rrf_k=60) -> list[RankedPassage]` — orchestration des 5 étapes :
1. `embed_query(query)` — vecteur 1024 dims.
2. `vector_retrieve(session, query_vector, top_k, ef_search)` — cosine HNSW.
3. `lexical_retrieve(session, query, top_k)` — FTS french.
4. `reciprocal_rank_fusion(vec_ids, lex_ids, k=rrf_k)` — fusion dédupliquée.
5. `rerank(query, passages, model=settings.RERANK_MODEL, top_n=top_n)` — cross-encoder Infinity.

Cas dégénéré : `passages == []` → retour `[]` immédiat, reranker non appelé.

`src/rag/__init__.py` : export public `from src.rag.pipeline import retrieve` + `__all__ = ["retrieve", "RankedPassage"]`.

**Résultats tests :** `test_pipeline.py` collecté (2 tests) — nécessitent Postgres (seeded_session), skip en CI sans container.

### Task 2 — Endpoint POST /admin/search (D-08)

`src/routers/search.py` : router `prefix="/admin"` + `Depends(require_admin_key)` global.
- `SearchRequest` : `query` (min_length=1), `top_k` (ge=1, le=100), `top_n` (ge=1, le=20) — bornes anti-DoS T-03-08.
- `PassageResponse` : 9 champs D-07 sérialisés (document_id → str).
- `POST /search` : appel direct `await retrieve(session, body.query, top_k, top_n)` — pas de logique métier dans le router (D-08).
- Réponse : liste directe `list[PassageResponse]` (contrat test vérifie `isinstance(data, list)`).

`src/main.py` : `from src.routers import search as admin_search` + `app.include_router(admin_search.router)`.

**Résultats tests :** `tests/test_router_search.py` 2/2 passent.
- `test_search_requires_admin_key` : 401 sans X-Admin-Key.
- `test_search_returns_passages` : 200 + liste de 2 passages avec champs D-07.

## Verification Results

```
tests/rag/test_fusion.py       : 4 passed ✓
tests/rag/test_reranker.py     : 2 passed ✓
tests/test_router_search.py    : 2 passed ✓
tests/test_config.py           : 6 passed ✓
tests/test_migrations.py       : 8 passed ✓
Total non-DB                   : 22 passed ✓

tests/rag/test_pipeline.py     : collectés, SKIP (Postgres absent)
```

Couverture src/rag/ (tests non-DB) :
- `__init__.py`  : 100%
- `models.py`    : 100%
- `fusion.py`    : 100%
- `reranker.py`  : 100%
- `pipeline.py`  : 33% (logique DB non exécutable sans Postgres)
- `embedder.py`  : 60%
- `retriever_*`  : ~55-60%

## Deviations from Plan

### Auto-fixed Issues

**1. [Rule 1 - Contrat test] src/routers/search.py au lieu de admin_search.py**
- **Found during:** Task 2 — analyse de `tests/test_router_search.py`
- **Issue:** Le plan frontmatter spécifiait `src/routers/admin_search.py` mais le test line 79 fait `import src.routers.search as search_module` pour monkeypatche `retrieve`. Créer `admin_search.py` aurait cassé le test.
- **Fix:** Créé `src/routers/search.py` (module importable comme `src.routers.search`). Dans `src/main.py` : `from src.routers import search as admin_search` pour garder l'alias sémantique.
- **Files modified:** src/routers/search.py (créé), src/main.py (import alias)
- **Commit:** 95bbef4

**2. [Rule 1 - Contrat test] Réponse liste directe (pas envelope {passages:[...]})**
- **Found during:** Task 2 — lecture de `test_search_returns_passages` line 93
- **Issue:** Le plan décrivait `retourner {"passages": [...]}` (dict), mais le test vérifie `assert isinstance(data, list)`.
- **Fix:** Endpoint retourne `list[PassageResponse]` directement.
- **Files modified:** src/routers/search.py
- **Commit:** 95bbef4

## Known Stubs

Aucun stub bloquant. Tous les champs D-07 sont correctement propagés depuis les modèles DB vers `PassageResponse`.

## Threat Flags

Aucune surface sécurité nouvelle non planifiée :
- T-03-08 mitigé : `Field(ge=1, le=100)` top_k + `Field(ge=1, le=20)` top_n — fail-fast 422.
- T-03-09 mitigé : `Depends(require_admin_key)` au niveau router — 401 sans clé (vérifié par test).
- T-03-10 mitigé : endpoint admin-only, pattern admin_ingest respecté.
- T-03-11 mitigé : query transmise telle quelle à pipeline (websearch_to_tsquery bind param plan 02), min_length=1.

## Self-Check: PASSED

| Check | Result |
|-------|--------|
| src/rag/pipeline.py (async def retrieve) | FOUND |
| src/rag/pipeline.py (cas passages vide → []) | FOUND |
| src/rag/__init__.py (from src.rag.pipeline import retrieve) | FOUND |
| src/routers/search.py (prefix="/admin" + require_admin_key) | FOUND |
| src/routers/search.py (le=100 top_k + le=20 top_n) | FOUND |
| src/routers/search.py (await retrieve() appel direct) | FOUND |
| src/main.py (admin_search + include_router) | FOUND |
| commit e0bed23 (Task 1 pipeline) | FOUND |
| commit 95bbef4 (Task 2 router + main) | FOUND |
| test_router_search.py 2/2 passed | VERIFIED |
| test_fusion.py 4/4 + test_reranker.py 2/2 | VERIFIED |
