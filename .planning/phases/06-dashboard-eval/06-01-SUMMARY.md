---
phase: 06-dashboard-eval
plan: 01
subsystem: backend-api
tags: [dashboard, stats, conversations, admin, fastapi, sqlalchemy, tdd]
dependency_graph:
  requires: [05-canal-widget-handoff]
  provides: [DASH-01, DASH-02]
  affects: [src/routers/admin_dashboard.py, src/main.py]
tech_stack:
  added: []
  patterns: [SQLAlchemy async aggregation func.count+case, pagination offset, N+1 preview v0]
key_files:
  created:
    - src/routers/admin_dashboard.py
    - tests/test_router_admin_dashboard.py
  modified:
    - src/main.py
    - tests/conftest.py
decisions:
  - "Delta-based assertions in stats tests (baseline before seed + check delta) — DB has pre-existing data from phases 1-5, exact count assertions would fail"
  - "channel != eval PREMIER filtre sur count_q ET fetch_q — garantit que total n'est pas gonflé par les conversations eval"
  - "N+1 pour preview acceptable en v0 (page_size <= 20) — JOIN en v1 si volumes justifient"
metrics:
  duration: 8m
  completed: 2026-06-11
  tasks_completed: 3
  files_created: 2
  files_modified: 2
requirements: [DASH-01, DASH-02]
---

# Phase 06 Plan 01: Admin Dashboard API Summary

**One-liner:** GET /admin/stats (SQL agg resolution_rate+escalades) + GET /admin/conversations (liste paginée, filtre statut, preview), X-Admin-Key, channel=eval exclu sur count ET fetch.

## What Was Built

Deux endpoints admin de pilotage exposés via `src/routers/admin_dashboard.py` :

- `GET /admin/stats?period=7d|30d|all` — agrégation SQL (func.count + case) retournant `{total, resolution_rate, escalated_count, period}`. Formule : `(auto_sent + resolved) / total * 100`.
- `GET /admin/conversations?status=&page=&page_size=` — liste paginée de toutes les conversations (hors eval), triée `created_at DESC`, avec preview du premier message user (100 chars).

Les deux endpoints réutilisent le pattern X-Admin-Key de Phase 5 (`require_admin_key`).

## Tasks Completed

| Task | Name | Commit | Files |
|------|------|--------|-------|
| 1 | RED — tests dashboard (18 tests) | 27664a2 | tests/test_router_admin_dashboard.py, tests/conftest.py |
| 2+3 | GREEN — router + montage + couverture ≥80% | 0b312e4 | src/routers/admin_dashboard.py, src/main.py |

## Decisions Made

1. **Delta-based assertions pour stats** — La DB de test contient des données pré-existantes (phases 1-5). Les tests capturent le baseline avant seed (`GET /admin/stats` avant insertion) puis vérifient que le total augmente du nombre exact de seeds. Évite les assertions fragiles `total == N` qui échoueraient si la DB n'est pas vide.

2. **channel != eval PREMIER filtre** — Appliqué avant tout autre filtre (status, cutoff date) sur `count_q` ET sur `fetch_q` dans `list_conversations`. Garanti par `test_conversations_count_excludes_eval` qui seed 2 widget + 3 eval et vérifie `total == base + 2` (pas `base + 5`).

3. **N+1 preview acceptable v0** — Pour `page_size <= 20`, N+1 requêtes pour le preview du premier message est acceptable. Un JOIN ou subquery serait prématuré pour les volumes v0.

## Deviations from Plan

### Auto-fixed Issues

**1. [Rule 1 - Bug] Assertions stats adaptées pour DB avec données pré-existantes**
- **Found during:** Task 1 RED → Task 2 GREEN (premier run : `assert 140 == 4`)
- **Issue:** La DB de test contient ~140 conversations des phases 1-5. Les assertions exactes `total == 4` du plan échouent immédiatement.
- **Fix:** Réécriture des tests stats avec approche delta (capture baseline avant seed, vérifie `total == baseline + N`). Les tests `list_conversations` utilisent des vérifications par ID plutôt que par position absolue dans les pages.
- **Files modified:** tests/test_router_admin_dashboard.py (réécriture complète)
- **Commit:** 0b312e4 (inclus dans le commit GREEN)

## Verification Results

```
tests/test_router_admin_dashboard.py: 18 passed
src/routers/admin_dashboard.py coverage: 81% (> 80% requis)
Full suite: 143 passed, 3 skipped, 0 failures
Overall coverage: 87%
```

Grep checks:
- `Conversation.channel` présent dans admin_dashboard.py sur count_q ET fetch_q ✓
- `include_router(admin_dashboard` présent dans main.py ✓

## Threat Mitigations Applied

| Threat | Mitigation | Test |
|--------|-----------|------|
| T-06-01 Spoofing | `dependencies=[Depends(require_admin_key)]` | test_stats_requires_key, test_conversations_requires_key |
| T-06-02 DoS page_size | `Query(20, ge=1, le=100)` + `min(page_size, PAGE_SIZE_MAX)` | test_page_size_capped |
| T-06-03 Tampering period | `Query(pattern="^(7d\|30d\|all)$")` | test_stats_invalid_period |
| T-06-04 Tampering status | `Query(pattern="^(open\|auto_sent\|escalated\|resolved)$")` | test_conversations_filter_by_status |
| T-06-05 Info Disclosure stats | Seuls compteurs agrégés — zéro contenu message | by design |
| T-06-06 Info Disclosure preview | Derrière auth admin, jamais loggé | accepté |
| T-06-07 Eval data isolation | `WHERE channel != 'eval'` PREMIER filtre count_q ET fetch_q | test_conversations_count_excludes_eval, test_stats_excludes_eval_channel |

## Known Stubs

None — les deux endpoints retournent des données réelles depuis Postgres.

## Threat Flags

None — pas de nouvelle surface au-delà de ce que le plan prévoyait.

## Self-Check: PASSED

- `src/routers/admin_dashboard.py` ✓ exists
- `tests/test_router_admin_dashboard.py` ✓ exists (18 tests)
- Commit 27664a2 ✓ (RED)
- Commit 0b312e4 ✓ (GREEN)
- Coverage 81% ≥ 80% ✓
- Full suite 143 passed ✓
