---
phase: 03-pipeline-rag
plan: "01"
subsystem: rag-foundation
tags: [rag, tsvector, gin, rerank, infinity, tdd-red]
dependency_graph:
  requires:
    - "02-06: admin router + auth (require_admin_key réutilisé)"
    - "02-02: migration 0002 (down_revision pour 0003)"
  provides:
    - "migration 0003 tsvector/GIN (RAG-01 FTS)"
    - "Chunk.search_vector ORM mapping"
    - "Settings RERANK_MODEL + RERANK_BASE_URL"
    - "Infinity multi-model (embed + rerank)"
    - "Wave 0 test stubs RED (contrat src/rag/)"
  affects:
    - "03-02: implémente src/rag/ (ces stubs RED deviennent GREEN)"
    - "03-03: endpoint /admin/search (test_router_search.py)"
tech_stack:
  added:
    - "sqlalchemy.dialects.postgresql.TSVECTOR (colonne Computed STORED)"
    - "sa.Computed(persisted=True) — Alembic API typée migration"
    - "pytest-httpx (HTTPXMock — stub Infinity /rerank en CI)"
    - "INFINITY_MODEL_ID semicolon multi-model (bge-m3 + bge-reranker-v2-m3)"
  patterns:
    - "Alembic typed API (op.add_column + op.create_index) — pas de op.execute raw"
    - "COALESCE(array_to_string(headings,' '),'') — anti-NULL Computed tsvector"
    - "setweight poids B (headings) + D (text) config french"
    - "seeded_session fixture — Postgres réel, sin/cos vecteurs déterministes 1024"
    - "pytest-httpx HTTPXMock — stub HTTP sans container Infinity en CI"
key_files:
  created:
    - "alembic/versions/0003_chunks_tsvector.py"
    - "tests/rag/__init__.py"
    - "tests/rag/conftest.py"
    - "tests/rag/test_fusion.py"
    - "tests/rag/test_retriever_vector.py"
    - "tests/rag/test_retriever_lexical.py"
    - "tests/rag/test_reranker.py"
    - "tests/rag/test_pipeline.py"
    - "tests/test_router_search.py"
  modified:
    - "src/models/chunk.py"
    - "src/config.py"
    - "docker-compose.yml"
    - "litellm/config.yaml"
    - "tests/test_migrations.py"
decisions:
  - "Appel Infinity /rerank direct (pas via LiteLLM) — évite un hop réseau, Pattern 5 RESEARCH.md"
  - "pytest-httpx HTTPXMock pour stub Infinity en CI — pas de container Docker dans runner de test"
  - "seeded_session fixture scope function (pas session) — isolation par test, teardown DELETE"
  - "setweight headings=B, text=D config french — ajustable via migration sans impact structurel"
metrics:
  duration: "7 minutes"
  completed_date: "2026-06-10"
  tasks_completed: 2
  tasks_total: 2
  files_created: 9
  files_modified: 5
---

# Phase 3 Plan 1: RAG Foundation — Migration tsvector/GIN + Stubs RED Summary

**One-liner:** Migration 0003 (tsvector Computed STORED + index GIN) + Settings rerank + Infinity multi-model + 6 fichiers de tests RED Wave 0 définissant le contrat `src/rag/`.

## What Was Built

### Task 1 — Migration 0003 + ORM + Config rerank

`alembic/versions/0003_chunks_tsvector.py` : migration Alembic typée (API `op.add_column` + `op.create_index`, jamais `op.execute` raw). Ajoute la colonne `search_vector TSVECTOR GENERATED ALWAYS AS (...) STORED` avec expression pondérée FR (headings poids B, text poids D, COALESCE anti-NULL Pitfall 1) et l'index GIN `ix_chunks_search_vector_gin`.

`src/models/chunk.py` : colonne `search_vector` mappée en ORM (`TSVECTOR` + `sa.Computed(persisted=True)`) — permet à SQLAlchemy de construire les requêtes FTS via `Chunk.search_vector.bool_op("@@")`.

`src/config.py` : `RERANK_MODEL = "BAAI/bge-reranker-v2-m3"` et `RERANK_BASE_URL = "http://embeddings:7997"` ajoutés avec valeurs défaut surchargeable via `.env` (fail-fast conservé).

`tests/test_migrations.py` : `test_0003_tsvector_gin()` + `test_0003_revision_metadata()` — assertions sur `postgresql_using="gin"`, `to_tsvector('french'`, `persisted=True`, `COALESCE`, `down_revision=="0002"`, et absence de `op.execute(`.

### Task 2 — Infinity multi-model + Wave 0 stubs RED

`docker-compose.yml` : `INFINITY_MODEL_ID` passé de `"BAAI/bge-m3"` à `"BAAI/bge-m3;BAAI/bge-reranker-v2-m3"` (semicolon-separated Pattern 7) ; `start_period` healthcheck embeddings porté de `90s` à `180s` (2 modèles CPU Pitfall 4).

`litellm/config.yaml` : entrée `bge-reranker-v2-m3` ajoutée (provider `infinity/`, non sur chemin critique — pipeline appelle Infinity direct).

`tests/rag/conftest.py` : fixture `seeded_session(db_session)` — seed 3 Document (1 crawl + 2 upload) + 10 Chunk avec textes FR réalistes, vecteurs 1024 déterministes (sin/cos normalisés), Postgres réel. Teardown par DELETE cascade. `search_vector` peuplée automatiquement par Postgres.

**6 fichiers de tests RED (Wave 0) :**
- `test_fusion.py` : 4 tests unit `reciprocal_rank_fusion` (dédup, tri, listes vides)
- `test_retriever_vector.py` : 2 tests integration `vector_retrieve` (top-k, types)
- `test_retriever_lexical.py` : 3 tests integration `lexical_retrieve` (FTS french, terme absent, top-k)
- `test_reranker.py` : 2 tests `rerank` (HTTPXMock Infinity /rerank, tri score, top-n)
- `test_pipeline.py` : 2 tests `retrieve` pipeline (RankedPassage, champs D-07)
- `test_router_search.py` : 2 tests endpoint `/admin/search` (401 sans clé, 200 avec clé)

## Verification Results

```
tests/test_migrations.py tests/test_config.py : 14 passed ✓
tests/rag/ tests/test_router_search.py --co   : 2 collected (test_router_search.py) + 5 RED ImportError src.rag (attendu — src/rag/ créé en 03-02/03-03)
```

## Deviations from Plan

### Auto-fixed Issues

**1. [Rule 3 - Blocking] pytest-httpx non installé**
- **Found during:** Task 2 — collection check
- **Issue:** `pytest-httpx>=0.35` est dans `pyproject.toml` mais non installé dans l'env de test
- **Fix:** `pip install pytest-httpx` — déjà dans les deps déclarées, simple installation manquante
- **Files modified:** aucun (installation de package)
- **Commit:** 77016fa (inclus dans le commit task 2)

**2. [Rule 1 - Bug] Docstring migration contenait `op.execute(` littéralement**
- **Found during:** Task 1 — vérification `test_0003_tsvector_gin`
- **Issue:** Le commentaire docstring `PAS de op.execute(text(...)) raw` contenait `op.execute(` → assertion `"op.execute(" not in source` échouait
- **Fix:** Docstring reformulée en `PAS de raw SQL op.execute` — sémantique identique, assertion satisfaite
- **Files modified:** `alembic/versions/0003_chunks_tsvector.py`
- **Commit:** e5d42bd

## Known Stubs

Les fichiers `tests/rag/test_*.py` importent depuis `src.rag.*` qui n'existe pas encore — c'est intentionnel (Wave 0 RED). Ces stubs seront résolus dans :
- Plan 03-02 : implémente `src/rag/` (fusion, retriever_vector, retriever_lexical, reranker, pipeline)
- Plan 03-03 : implémente router `POST /admin/search`

`test_pipeline.py` et `test_router_search.py` utilisent `monkeypatch` sur des modules qui n'existent pas — ils passeront en GREEN une fois `src/rag/pipeline.py` et `src/routers/search.py` créés.

## Threat Flags

Aucun nouveau surface sécurité introduit :
- Migration 0003 : expression statique côté DB, pas d'input utilisateur (T-03-01 mitigé)
- RERANK_BASE_URL/MODEL : valeurs non secrètes, réseau interne compose (T-03-02 accepté)
- start_period 180s : évite container `healthy` avant chargement des 2 modèles (T-03-03 mitigé)

## Self-Check: PASSED

| Check | Result |
|-------|--------|
| alembic/versions/0003_chunks_tsvector.py | FOUND |
| src/models/chunk.py | FOUND |
| src/config.py | FOUND |
| tests/rag/conftest.py | FOUND |
| tests/test_router_search.py | FOUND |
| commit e5d42bd | FOUND |
| commit 77016fa | FOUND |
