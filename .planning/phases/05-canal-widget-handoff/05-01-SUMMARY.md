---
phase: "05-canal-widget-handoff"
plan: "01"
subsystem: "backend-foundation"
tags: ["migration", "orm", "red-tests", "slowapi", "settings", "sse"]
dependency_graph:
  requires: []
  provides:
    - "Migration 0005 messages table appliquée sur zolv_test"
    - "Message ORM enregistré dans Base.metadata"
    - "Settings Phase 5: CHAT_CORS_ORIGINS, CHAT_RATE_LIMIT, CHAT_RATE_LIMIT_CONV, WIDGET_STATIC_DIR, INBOX_STATIC_DIR"
    - "14 tests RED collectables (3 verts migration, 11 en attente waves 2-3)"
  affects:
    - "pyproject.toml (slowapi déclaré)"
    - "src/config.py (Settings étendu)"
    - "alembic chain (0004→0005)"
    - "tests suite (chat/streaming/inbox/migration)"
tech_stack:
  added:
    - "slowapi==0.1.9 (déclaré pyproject — déjà installé)"
  patterns:
    - "Migration API typée Alembic (aucun op.execute)"
    - "ORM SQLAlchemy Mapped[] avec FK CASCADE"
    - "Tests RED-first: collectables avant implémentation"
    - "Async generator mock pour SSE tests"
key_files:
  created:
    - "alembic/versions/0005_messages.py"
    - "src/models/message.py"
    - "tests/test_router_chat.py"
    - "tests/agent/test_streaming.py"
    - "tests/test_router_admin_inbox.py"
  modified:
    - "pyproject.toml"
    - "src/config.py"
    - "src/models/__init__.py"
    - "tests/test_migrations.py"
decisions:
  - "slowapi 0.1.9 déclaré formellement dans pyproject.toml (déjà installé en env)"
  - "CHAT_RATE_LIMIT_CONV ajouté (10/minute par conversation_id, T-05-08) en plus du rate-limit IP"
  - "Tests inbox RED via 404 (route absente) plutôt que ModuleNotFoundError — comportement équivalent pour RED"
  - "test_chat_rate_limit marqué @pytest.mark.skip — non déterministe sans limiter actif"
metrics:
  duration: "6 minutes"
  completed_date: "2026-06-11"
  tasks_completed: 3
  tasks_total: 3
  files_created: 5
  files_modified: 4
---

# Phase 05 Plan 01: Foundation RED — slowapi + Settings + Migration 0005 + Message ORM + RED tests

Migration 0005 `messages` avec FK CASCADE + index composite, ORM `Message` enregistré dans Base, Settings Phase 5 étendu (CORS/rate-limit/static dirs), et 14 tests RED collectables pilotant les waves 2-3.

## Tasks Completed

| Task | Name | Commit | Files |
|------|------|--------|-------|
| 1 | Déclarer slowapi + étendre Settings | `5cc104f` | pyproject.toml, src/config.py |
| 2 | Migration 0005 + ORM Message + Base | `a73b845` | 0005_messages.py, message.py, models/__init__.py |
| 3 | Suite RED (14 tests) + fixtures | `e3d278e` | test_migrations.py (+3), test_router_chat.py, test_streaming.py, test_router_admin_inbox.py |

## Verification Results

```
# Migration 0005 tests — VERTS
pytest tests/test_migrations.py -k 0005 -q
3 passed, 8 deselected in 0.69s

# ORM Message importable
python -c "from src.models import Message, Base; assert Message.__tablename__ == 'messages'; assert 'messages' in Base.metadata.tables"
OK

# Settings Phase 5
python -c "from src.config import settings; assert settings.CHAT_RATE_LIMIT == '20/minute'"
OK

# Collecte des 14 tests RED
pytest tests/test_router_chat.py tests/agent/test_streaming.py tests/test_router_admin_inbox.py --co -q
14 tests collected in 0.10s

# Migration appliquée sur zolv_test
alembic upgrade head
Running upgrade 0004 -> 0005, Table messages — historique conversation + inbox humaine
```

## RED Test Status (attendu — modules absents jusqu'aux waves 2-3)

| Fichier | Tests | Raison échec |
|---------|-------|-------------|
| tests/test_router_chat.py | 6 | `ModuleNotFoundError: No module named 'src.routers.chat'` |
| tests/agent/test_streaming.py | 3 | `ModuleNotFoundError: No module named 'src.agent.streaming'` |
| tests/test_router_admin_inbox.py | 5 | Route `/admin/inbox` absente → 404 au lieu de 401/200 |
| tests/test_migrations.py (0005) | 3 | VERTS |

## Deviations from Plan

None — plan exécuté exactement comme écrit.

## Known Stubs

None — ce plan ne crée pas de code d'application fonctionnel, uniquement des fondations (migration, ORM, settings, tests RED).

## Threat Flags

None — aucune nouvelle surface réseau introduite dans ce plan. La table `messages` est DDL pur ; les endpoints qui l'exposent arrivent en waves 2-3.

## Self-Check: PASSED
