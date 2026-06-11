---
phase: "05-canal-widget-handoff"
plan: "02"
subsystem: "backend-streaming-public"
tags: ["sse", "streaming", "langgraph", "slowapi", "cors", "rate-limit", "public-endpoint"]
dependency_graph:
  requires:
    - "Migration 0005 messages (05-01)"
    - "Message ORM (05-01)"
    - "Settings CHAT_CORS_ORIGINS / CHAT_RATE_LIMIT (05-01)"
  provides:
    - "run_agent_stream() async generator — tokens + status + terminal events"
    - "POST /chat public SSE endpoint avec rate-limit + CORS"
    - "Token streaming via get_stream_writer() dans draft_node"
    - "Status events (classify/retrieve/guardrail) dans le flux SSE"
    - "Persistance messages user + assistant après chaque tour"
    - "safe_citation_url() — filtre http/https (T-05-06)"
  affects:
    - "src/main.py (CORS + slowapi + chat router)"
    - "src/agent/nodes/draft.py (stream=True, get_stream_writer)"
    - "src/agent/nodes/classify.py (status event)"
    - "src/agent/nodes/retrieve.py (status event)"
    - "src/agent/nodes/guardrail.py (status event)"
    - "tests/conftest.py (limiter memory override + NullPool session)"
tech_stack:
  added:
    - "src/rate_limit.py — Limiter slowapi Redis/memory"
    - "src/agent/streaming.py — run_agent_stream async generator"
    - "src/routers/chat.py — POST /chat StreamingResponse"
  patterns:
    - "graph.astream(stream_mode=['values','custom']) + get_stream_writer()"
    - "StreamingResponse event_generator avec session async dans générateur (Pitfall 6)"
    - "safe_citation_url() urlparse scheme whitelist"
    - "limiter memory:// override en test (Redis absent hors Docker)"
    - "NullPool engine patch dans conftest (Windows pytest-asyncio cross-loop)"
key_files:
  created:
    - "src/agent/streaming.py"
    - "src/routers/chat.py"
    - "src/rate_limit.py"
  modified:
    - "src/agent/nodes/draft.py"
    - "src/agent/nodes/classify.py"
    - "src/agent/nodes/retrieve.py"
    - "src/agent/nodes/guardrail.py"
    - "src/main.py"
    - "tests/conftest.py"
decisions:
  - "graph.astream(stream_mode=['values','custom']) + get_stream_writer() retenu (Option A RESEARCH) — conserve checkpointer Postgres, pas de duplication de code, get_stream_writer no-op hors graph (Pitfall 3)"
  - "response_format=json_object retiré de draft_node (Pitfall 1) — incompatible stream=True; JSON accumulé post-stream avec fallback JSONDecodeError"
  - "limiter isolé dans src/rate_limit.py (pas dans main.py) pour permettre override en test sans import circulaire"
  - "autouse fixture conftest override limiter memory:// + NullPool session — Redis absent hors Docker Compose, Windows pytest-asyncio cross-loop bug"
  - "event terminal done émis par run_agent_stream (pas par les nœuds) — seul l'état final decide_node peut déterminer auto_sent vs escalated"
metrics:
  duration: "8 minutes"
  completed_date: "2026-06-11"
  tasks_completed: 3
  tasks_total: 3
  files_created: 3
  files_modified: 6
---

# Phase 05 Plan 02: POST /chat SSE public — run_agent_stream + token streaming + CORS/rate-limit Summary

Token streaming LangGraph via `get_stream_writer()` dans `draft_node`, `run_agent_stream` async generator, endpoint public `POST /chat` SSE avec rate-limit slowapi, CORS, persistance messages et `conversation_id` server-issued.

## Tasks Completed

| Task | Name | Commit | Files |
|------|------|--------|-------|
| 1 | Streaming nœuds + run_agent_stream | `0213ca3` | streaming.py, draft.py, classify.py, retrieve.py, guardrail.py |
| 2 | Endpoint public POST /chat SSE | `be72ab1` | chat.py, rate_limit.py |
| 3 | Câblage main.py CORS + slowapi + /chat | `be72ab1` | main.py, conftest.py |

## Verification Results

```
# Wave 2 RED → GREEN
pytest tests/test_router_chat.py tests/agent/test_streaming.py -q
11 passed, 1 skipped in 2.32s

# Non-régression Phase 4
pytest tests/test_router_agent.py -q
3 passed in 2.41s

# /chat monté
python -c "from src.main import app; paths=[r.path for r in app.routes]; assert '/chat' in paths"
OK
```

## Deviations from Plan

### Auto-fixed Issues

**1. [Rule 3 - Blocking] Redis absent hors Docker — slowapi ConnectionRefused**
- **Found during:** Task 2 (premier run tests/test_router_chat.py)
- **Issue:** slowapi Limiter avec `storage_uri=redis://localhost:6379/0` tente une connexion Redis synchrone au premier hit. Redis n'est disponible qu'en Docker Compose, pas en `pytest` local.
- **Fix:** Autouse fixture `override_limiter_memory` dans `tests/conftest.py` qui substitue un `Limiter(storage_uri="memory://")` pour la durée de chaque test. Le limiter Redis est restauré après le test.
- **Files modified:** `tests/conftest.py`
- **Commit:** `be72ab1`

**2. [Rule 3 - Blocking] Windows pytest-asyncio cross-loop — event loop fermée avant cleanup asyncpg pool**
- **Found during:** Task 2 (`test_chat_creates_conversation` échoue quand exécuté après d'autres tests)
- **Issue:** `async_session_factory` utilise un pool asyncpg. Quand le test précédent ferme sa loop (fonction-scope), le pool tente de fermer des connexions sur une loop fermée → `RuntimeError: Event loop is closed`. Bug connu pytest-asyncio 0.24 + Windows documenté dans le conftest existant.
- **Fix:** La même autouse fixture patche aussi `src.routers.chat.async_session_factory` avec un factory `NullPool` — pas de pool à nettoyer, le teardown cross-loop est no-op.
- **Files modified:** `tests/conftest.py`
- **Commit:** `be72ab1`

## Known Stubs

None — tous les chemins (token streaming, done, escalated, error) sont fonctionnels. Le stateless v0 (pas d'historique au LLM) est documenté dans 05-RESEARCH.md comme décision explicite.

## Threat Flags

| Flag | File | Description |
|------|------|-------------|
| threat_flag: public-endpoint | src/routers/chat.py | Premier endpoint public — toutes les mitigations STRIDE T-05-01..T-05-10 appliquées (rate-limit, bornes, UUID4, safe_citation_url, no-PII-log, CORS) |

## Self-Check: PASSED
