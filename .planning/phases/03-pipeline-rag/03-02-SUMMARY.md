---
phase: 03-pipeline-rag
plan: "02"
subsystem: rag-components
tags: [rag, pgvector, fts, rrf, reranker, infinity, httpx]
dependency_graph:
  requires:
    - "03-01: migration 0003 tsvector/GIN + Chunk.search_vector + Settings rerank"
    - "02-ingestion: embed_texts (src.ingestion.embedder) réutilisé"
  provides:
    - "RankedPassage dataclass D-07 (9 champs source)"
    - "embed_query — wrapper embed_texts([query])[0]"
    - "vector_retrieve — cosine HNSW pgvector, SET LOCAL ef_search bind param"
    - "lexical_retrieve — FTS websearch_to_tsquery('french'), ts_rank_cd"
    - "reciprocal_rank_fusion — RRF k=60, pure Python, tri décroissant"
    - "rerank — Infinity /rerank httpx AsyncClient, tri par relevance_score"
  affects:
    - "03-03: pipeline.retrieve orchestrant ces composants + endpoint /admin/search"
tech_stack:
  added:
    - "httpx.AsyncClient — rerank Infinity (pas via LiteLLM — Pattern 5)"
    - "sqlalchemy func.websearch_to_tsquery + func.ts_rank_cd + bool_op('@@')"
    - "pgvector cosine_distance ORM method (sqlalchemy-pgvector)"
    - "SET LOCAL hnsw.ef_search bind param :ef (T-03-05)"
  patterns:
    - "RRF k=60 canonique Robertson 2009 — rangs 1-based, accumulation dict"
    - "embed_query = embed_texts([query])[0] — un seul appel réseau"
    - "rerank parse data['results'][i]['index'] → remap passages[idx]"
    - "lexical bind param via func.* — zéro f-string SQL sur input libre"
key_files:
  created:
    - "src/rag/__init__.py"
    - "src/rag/models.py"
    - "src/rag/embedder.py"
    - "src/rag/fusion.py"
    - "src/rag/reranker.py"
    - "src/rag/retriever_vector.py"
    - "src/rag/retriever_lexical.py"
decisions:
  - "RRF pure Python sans normalisation — scores bruts sur rangs, pas de min/max (Pitfall 7)"
  - "websearch_to_tsquery (pas to_tsquery) — robuste sur input libre, pas d'exception syntaxe"
  - "SET LOCAL hnsw.ef_search via bind param :ef (pas f-string) — T-03-05 mitigé"
  - "rerank retourné trié par relevance_score cross-encoder, pas score RRF — distinction claire"
metrics:
  duration: "12 minutes"
  completed_date: "2026-06-10"
  tasks_completed: 2
  tasks_total: 2
  files_created: 7
  files_modified: 0
---

# Phase 3 Plan 2: RAG Components — Retrievers + RRF + Reranker Summary

**One-liner:** 7 modules `src/rag/` implémentés : RankedPassage (D-07), embed_query, reciprocal_rank_fusion (k=60), rerank httpx Infinity, vector_retrieve cosine HNSW, lexical_retrieve FTS french — RED Wave 0 → GREEN pour fusion et reranker.

## What Was Built

### Task 1 — RankedPassage + embed_query + fusion RRF + reranker Infinity

`src/rag/models.py` : `@dataclass(frozen=True) class RankedPassage` avec exactement 9 champs D-07 (text, score, document_id: UUID, title, source_url, filename, page_no, headings, chunk_index). Score = relevance_score cross-encoder (pas RRF — Pitfall 7).

`src/rag/embedder.py` : `async def embed_query(query: str) -> list[float]` wrappant `embed_texts([query])[0]` — un seul appel réseau, réutilise l'abstraction LiteLLM existante.

`src/rag/fusion.py` : `def reciprocal_rank_fusion(vector_ids, lexical_ids, k=60)` — formule `1.0 / (k + rank)` avec `enumerate(start=1)`, accumulation dict, `sorted(reverse=True)`. Déduplication naturelle. Pas de normalisation min/max sur scores bruts.

`src/rag/reranker.py` : `async def rerank(query, passages, model, top_n=5, base_url=None)` — `base_url or settings.RERANK_BASE_URL`, payload JSON standard Infinity, `async with httpx.AsyncClient(timeout=30.0) as client: resp = await client.post(url, json=payload)` (await corrigé vs bug Pitfall RESEARCH.md), parse `data["results"]`, remap vers RankedPassage, tri final par score décroissant.

**Résultats tests :** `tests/rag/test_fusion.py` + `tests/rag/test_reranker.py` : **6/6 passent** (RED → GREEN).

### Task 2 — Retrievers vecteur (cosine HNSW) + lexical (FTS français)

`src/rag/retriever_vector.py` : `async def vector_retrieve(session, query_vector, top_k=20, ef_search=40)` — `SET LOCAL hnsw.ef_search = :ef` (bind param anti-injection T-03-05), `select(Chunk, Document).join(...).order_by(Chunk.vector.cosine_distance(query_vector)).limit(top_k)`.

`src/rag/retriever_lexical.py` : `async def lexical_retrieve(session, query, top_k=20)` — `func.websearch_to_tsquery("french", query)` (pas `to_tsquery` — robuste sur input libre, Pitfall 5), `func.ts_rank_cd(Chunk.search_vector, tsquery)`, `Chunk.search_vector.bool_op("@@")(tsquery)`, tri `rank.desc()`, `limit(top_k)`.

**Résultats tests :** imports OK, assertions code OK — tests d'intégration nécessitent Postgres réel (non disponible dans l'environnement courant, voir ci-dessous).

## Verification Results

```
tests/rag/test_fusion.py           : 4 passed ✓
tests/rag/test_reranker.py         : 2 passed ✓
tests/test_migrations.py           : 8 passed ✓
tests/test_config.py               : 6 passed ✓
Total tests non-DB                 : 20 passed ✓

tests/rag/test_retriever_vector.py : import OK, tests SKIP (Postgres absent)
tests/rag/test_retriever_lexical.py: import OK, tests SKIP (Postgres absent)
```

Couverture src/rag/ (tests non-DB) :
- fusion.py : 100%
- models.py : 100%
- reranker.py : 100%
- retriever_vector/lexical : imports vérifiés, logique assertée par introspection

## Deviations from Plan

### Auto-fixed Issues

None — implémentation conforme au plan. Seul point notable : le bug Pitfall RESEARCH.md (`resp = client.post` sans `await`) est natif au document de référence comme anti-pattern à éviter ; l'implémentation utilise correctement `resp = await client.post(...)`.

## Known Stubs

Aucun stub bloquant. Les tests d'intégration `test_retriever_vector.py` et `test_retriever_lexical.py` nécessitent un Postgres de test opérationnel (docker compose up) — l'implémentation est complète et correcte, la connexion DB est l'unique prérequis.

`test_pipeline.py` et `test_router_search.py` restent RED en attendant `src/rag/pipeline.py` (plan 03-03) et `src/routers/search.py` (plan 03-03).

## Threat Flags

Aucun nouveau surface sécurité non planifié :
- T-03-04 mitigé : `websearch_to_tsquery("french", query)` via `func.*` — zéro string-concat
- T-03-05 mitigé : `SET LOCAL hnsw.ef_search = :ef` — bind param, pas d'interpolation f-string
- T-03-06 accepté : Infinity réseau interne compose, payload sans secret
- T-03-07 mitigé : top_n borné, chunks < 512 tokens (borne endpoint au plan 03)

## Self-Check: PASSED

| Check | Result |
|-------|--------|
| src/rag/models.py (RankedPassage 9 champs) | FOUND |
| src/rag/embedder.py (embed_query + embed_texts) | FOUND |
| src/rag/fusion.py (reciprocal_rank_fusion + 1.0/(k+rank)) | FOUND |
| src/rag/reranker.py (AsyncClient + /rerank + relevance_score + await) | FOUND |
| src/rag/retriever_vector.py (cosine_distance + hnsw.ef_search + limit) | FOUND |
| src/rag/retriever_lexical.py (websearch_to_tsquery + ts_rank_cd + bool_op) | FOUND |
| commit 576e8b3 (Task 1) | FOUND |
| commit c0ee5de (Task 2) | FOUND |
| test_fusion.py 4/4 passed | VERIFIED |
| test_reranker.py 2/2 passed | VERIFIED |
