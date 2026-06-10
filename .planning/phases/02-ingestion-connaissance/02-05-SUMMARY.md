---
phase: 02-ingestion-connaissance
plan: "05"
subsystem: ingestion
tags: [repos, pipeline, arq, worker, upsert, embed, chunks, pgvector]
dependency_graph:
  requires: [02-02, 02-03, 02-04]
  provides: [src/repos/document_repo.py, src/repos/chunk_repo.py, src/ingestion/pipeline.py, src/worker.py]
  affects: [02-06-api-admin]
tech_stack:
  added: [async_scoped_session, NullPool, contextvars.ContextVar]
  patterns: [upsert idempotent par identité source, scoped session par job Arq, module-import pour monkeypatch, flush-avant-refresh]
key_files:
  created:
    - src/repos/__init__.py
    - src/repos/document_repo.py
    - src/repos/chunk_repo.py
    - src/ingestion/pipeline.py
  modified:
    - src/worker.py
    - tests/conftest.py
    - pyproject.toml
decisions:
  - "import module (import src.ingestion.embedder as _embedder) plutôt que from-import pour que monkeypatch sur le module fonctionne en tests"
  - "session.flush() avant session.refresh() pour que les dirty objects soient persistés avant relecture depuis DB"
  - "uuid.uuid4() généré en Python (pas server_default) pour que doc.id soit disponible immédiatement après session.add()"
  - "DELETE SQL direct sur Chunk (pas existing.chunks = []) pour éviter MissingGreenlet avec AsyncSession lazy-load"
  - "NullPool + try/except session.close() dans conftest.py — workaround pytest-asyncio 0.24 Windows cross-loop bug"
  - "run_pipeline_upload catch Exception de ingest_document et retourne le doc — re-raise est le rôle du job Arq"
metrics:
  duration: "~3h"
  completed: "2026-06-10"
  tasks_completed: 2
  files_created: 4
  files_modified: 3
---

# Phase 02 Plan 05: Repos + Pipeline + Jobs Arq — Summary

**One-liner:** Repos upsert idempotent (D-10/D-11) + pipeline parse→chunk→embed→store (D-08/D-09) + jobs Arq scoped session avec cleanup tmp (D-07, T-2-13).

## Objectif atteint

Les 3 composants de persistance et d'orchestration sont implémentés, testés (6 passed) et committés :
- `document_repo` : upsert par source_url (crawl) ou filename (upload), skip si hash inchangé, cascade delete
- `chunk_repo` : replace_chunks — DELETE SQL + INSERT batch
- `pipeline` : orchestration complète avec statuts indexed/failed et échecs partiels crawl
- `worker` : 2 jobs Arq avec scoped session et cleanup tmp upload

## Tasks

| # | Nom | Commit | Fichiers |
|---|-----|--------|---------|
| 1 | repos document_repo + chunk_repo | 309b255 | src/repos/__init__.py, src/repos/document_repo.py, src/repos/chunk_repo.py, tests/conftest.py, pyproject.toml |
| 2 | pipeline.py + jobs Arq | a6cef81 | src/ingestion/pipeline.py, src/worker.py |

## Résultats tests

```
tests/test_document_repo.py   4 passed
tests/test_pipeline_ingest.py 2 passed
Total: 6 passed (exit 0)
Suite complète: 35 passed, 2 skipped (PDF/DOCX), 6 pre-existing failures test_admin_ingest.py (plan 06 non encore implémenté)
```

## Implémentation

### document_repo.py

- `upsert_document` : identité source_url (crawl) ou filename (upload). Skip si `content_hash` inchangé. Ré-ingestion (hash différent) : DELETE SQL chunks + reset status pending.
- `uuid.uuid4()` généré en Python avant `session.add()` — UUID disponible immédiatement sans attendre le flush du `server_default`.
- `session.flush()` après `session.add()` pour persister l'UUID en DB dans la transaction courante.
- `get_document` via `session.get()` (cherche identity map avant DB — trouve les objets non encore committés).
- `set_status` tronque `error_message` à 1000 chars (T-2-05, jamais de secret).

### chunk_repo.py

- `replace_chunks` : `DELETE` SQL direct (pas de lazy-load relation) + INSERT batch avec flush.

### pipeline.py

- `ingest_document` : set_status processing → _produce_chunks → embed_texts (batch) → replace_chunks → set_status indexed. try/except → set_status failed + re-raise.
- `run_pipeline_upload` : hash SHA-256 du fichier, upsert, ingest, flush + refresh chunks. Ne re-raise pas (le job Arq re-raise).
- `crawl_and_ingest` : `use_sitemap=True` (D-05), échecs partiels par page (D-09).
- Imports via module (`import src.ingestion.embedder as _embedder`) pour compatibilité monkeypatch pytest.

### worker.py

- `_job_id_var : ContextVar[str]` + `ScopedSession = async_scoped_session(async_session_factory, scopefunc=_job_id_var.get)` (Pattern 6).
- `on_job_start` / `on_job_end` : set ContextVar + ScopedSession.remove().
- `ingest_upload_job` : `try/finally: os.unlink(tmp_path)` si fichier existe (T-2-13, Pitfall 5).
- `WorkerSettings.functions = [ping, ingest_upload_job, ingest_crawl_job]` + `on_job_start` + `on_job_end`.

## Deviations from Plan

### Auto-fixed Issues

**1. [Rule 1 - Bug] MissingGreenlet sur lazy-load `existing.chunks = []`**
- **Found during:** Task 1 — test_upsert_replaces_chunks
- **Issue:** `AsyncSession` interdit les accès lazy aux relations. `existing.chunks = []` déclenche un IO async depuis un contexte sync.
- **Fix:** DELETE SQL direct `delete(Chunk).where(Chunk.document_id == existing.id)` + `session.refresh(existing, ["chunks"])`
- **Files modified:** src/repos/document_repo.py
- **Commit:** 309b255

**2. [Rule 1 - Bug] UUID None sur `session.get()` avant flush**
- **Found during:** Task 1 — test_cascade_deletes_chunks (delete_document retournait False)
- **Issue:** `server_default=func.gen_random_uuid()` génère l'UUID côté PostgreSQL lors du flush. Avant flush, `doc.id = None`.
- **Fix:** Générer `id=uuid.uuid4()` en Python + `await session.flush()` après `session.add(doc)`
- **Files modified:** src/repos/document_repo.py
- **Commit:** 309b255

**3. [Rule 1 - Bug] pytest-asyncio 0.24 Windows ProactorEventLoop cross-loop teardown**
- **Found during:** Task 1 — erreurs de teardown sur toutes les fixtures async
- **Issue:** pytest-asyncio 0.24 sur Windows ferme la loop de test avant les teardowns async. `asyncpg` tente d'appeler sur la loop fermée.
- **Fix:** `db_engine` fixture synchrone (scope="session") + NullPool + `try/except` sur `session.close()`
- **Files modified:** tests/conftest.py, pyproject.toml
- **Commit:** 309b255

**4. [Rule 1 - Bug] Monkeypatch `embed_texts` inopérant avec from-import**
- **Found during:** Task 2 — test_pipeline_upload_indexes_document timeout (appel réel LiteLLM)
- **Issue:** `from src.ingestion.embedder import embed_texts` crée une référence locale. `monkeypatch.setattr("src.ingestion.embedder.embed_texts", ...)` ne la remplace pas.
- **Fix:** `import src.ingestion.embedder as _embedder` + appels via `_embedder.embed_texts(...)`
- **Files modified:** src/ingestion/pipeline.py
- **Commit:** a6cef81

**5. [Rule 1 - Bug] `doc.status == "processing"` après session.refresh() pré-flush**
- **Found during:** Task 2 — test_pipeline_upload_indexes_document
- **Issue:** `session.refresh()` relit depuis la DB avant flush — voit "processing" au lieu de "indexed".
- **Fix:** `await db_session.flush()` avant `session.refresh(doc, ["chunks"])`
- **Files modified:** src/ingestion/pipeline.py
- **Commit:** a6cef81

**6. [Rule 2 - Missing critical] `run_pipeline_upload` ne catchait pas l'exception**
- **Found during:** Task 2 — test_pipeline_failure_sets_failed
- **Issue:** `ingest_document` re-raise l'exception. Le test attend un doc avec status "failed", pas une exception.
- **Fix:** `try/except Exception: pass` dans `run_pipeline_upload`
- **Files modified:** src/ingestion/pipeline.py
- **Commit:** a6cef81

## Known Stubs

Aucun stub. Tous les modules sont fonctionnels et testés.

## Threat Flags

Aucun nouveau vecteur d'attaque au-delà du registre STRIDE du plan.

## Self-Check: PASSED

- [x] src/repos/document_repo.py contient `async def upsert_document`, `async def delete_document`, `async def set_status`, `content_hash`
- [x] src/repos/chunk_repo.py contient `async def replace_chunks`
- [x] src/ingestion/pipeline.py contient `indexed`, `failed`, `embed_texts`, `[:1000]`
- [x] src/worker.py contient `async_scoped_session`, `ingest_upload_job`, `ingest_crawl_job`, `os.unlink`, `on_job_start`, `on_job_end`
- [x] Commit 309b255 : feat(02-05) repos — GREEN (4 passed)
- [x] Commit a6cef81 : feat(02-05) pipeline + worker — GREEN (2 passed)
- [x] 6 tests passent au total
