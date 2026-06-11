---
phase: "05-canal-widget-handoff"
plan: "03"
subsystem: "backend-inbox-handoff"
tags: ["inbox", "handoff", "admin", "x-admin-key", "fastapi", "sqlalchemy"]
dependency_graph:
  requires:
    - "Migration 0005 messages (05-01)"
    - "Message ORM (05-01)"
    - "Conversation model with status escalated/resolved (05-01)"
    - "require_admin_key timing-safe (Phase 4)"
  provides:
    - "GET /admin/inbox — liste conversations escaladées"
    - "GET /admin/inbox/{id} — historique complet + draft + status"
    - "POST /admin/inbox/{id}/reply — persiste Message role=human + status=resolved"
  affects:
    - "src/main.py (admin_inbox router monté)"
    - "tests/conftest.py (NullPool patch admin_inbox)"
tech_stack:
  added:
    - "src/routers/admin_inbox.py — router inbox humaine X-Admin-Key"
  patterns:
    - "APIRouter dependencies=[Depends(require_admin_key)] — auth tout le router"
    - "sqlalchemy.update(Conversation).values(status='resolved') — pattern decide_node"
    - "ReplyRequest Field(max_length=5000) — borne DoS T-05-16"
    - "NullPool conftest patch — fix Windows pytest-asyncio cross-loop"
key_files:
  created:
    - "src/routers/admin_inbox.py"
  modified:
    - "src/main.py"
    - "tests/conftest.py"
decisions:
  - "confidence non exposée en v0 — champ absent du détail, l'inbox React tolère son absence (cohérent avec CONTEXT.md GA4)"
  - "NullPool patch étendu à admin_inbox dans conftest — même fix que chat.py wave 2, évite RuntimeError cross-loop Windows"
metrics:
  duration: "4 minutes"
  completed_date: "2026-06-11"
  tasks_completed: 2
  tasks_total: 2
  files_created: 1
  files_modified: 2
---

# Phase 05 Plan 03: /admin/inbox router — list + detail + reply Summary

Router `/admin/inbox` avec auth X-Admin-Key, liste des conversations escaladées, historique complet + brouillon, et réponse humaine qui clôt la conversation (`status=resolved` + `Message role=human`).

## Tasks Completed

| Task | Name | Commit | Files |
|------|------|--------|-------|
| 1 | Router admin_inbox (liste + détail + reply) | `d84aaff` | src/routers/admin_inbox.py |
| 2 | Montage admin_inbox dans main.py | `3a745d5` | src/main.py, tests/conftest.py |

## Verification Results

```
# Wave 3 RED → GREEN
pytest tests/test_router_admin_inbox.py -x -q
5 passed in 10.10s

# Route montée
python -c "from src.main import app; paths=[r.path for r in app.routes]; assert '/admin/inbox' in paths"
OK /admin/inbox mounted

# Non-régression (8 failures pré-existantes, non introduites par ce plan)
pytest tests/ -q --tb=no
8 failed, 113 passed, 3 skipped in 61.76s
# Les 8 failures (test_classify, test_guardrail) existaient avant ce plan (confirmé git stash)
```

## Deviations from Plan

### Auto-fixed Issues

**1. [Rule 3 - Blocking] Windows pytest-asyncio cross-loop — NullPool patch manquant pour admin_inbox**
- **Found during:** Task 1 (test_get_detail échoue avec RuntimeError cross-loop)
- **Issue:** `async_session_factory` de `admin_inbox.py` utilise le pool par défaut. Quand le test précédent ferme sa loop, asyncpg tente de nettoyer des connexions sur une loop fermée — même bug que chat.py en wave 2.
- **Fix:** Extension du fixture `override_limiter_memory` dans `tests/conftest.py` pour patcher aussi `admin_inbox.async_session_factory` avec un factory NullPool.
- **Files modified:** `tests/conftest.py`
- **Commit:** `3a745d5`

## Known Stubs

None — les 3 endpoints sont fonctionnels. `confidence` est intentionnellement absent (non persisté en v0, documenté dans CONTEXT.md GA4).

## Threat Flags

None — toutes les mitigations STRIDE T-05-14..T-05-17 appliquées inline (`require_admin_key`, UUID4, `max_length=5000`, PII non loggé).

## Self-Check: PASSED
