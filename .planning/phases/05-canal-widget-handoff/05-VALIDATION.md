---
phase: 05
slug: canal-widget-handoff
status: ready
nyquist_compliant: true
wave_0_complete: false
created: 2026-06-11
---

# Phase 05 — Validation Strategy

> Per-phase validation contract for feedback sampling during execution.
> Wave 1 (Plan 01) is RED-first: it writes the failing tests that drive Waves 2-3.

---

## Test Infrastructure

| Property | Value |
|----------|-------|
| **Framework** | pytest 8.x + pytest-asyncio 0.24 + pytest-httpx 0.35 (Python) ; build smoke (frontends, pas de tests JS en v0) |
| **Config file** | pyproject.toml [tool.pytest.ini_options] (asyncio_mode auto) |
| **Quick run command** | `python -m pytest tests/test_router_chat.py tests/agent/test_streaming.py tests/test_router_admin_inbox.py -x -q` |
| **Full suite command** | `python -m pytest --cov=src --cov-report=term-missing -q` |
| **Frontend smoke** | `cd frontend/widget && npm run build` · `cd frontend/inbox && npm run build` |
| **Estimated runtime** | ~30 seconds (Python) ; ~20s par build frontend |

---

## Sampling Rate

- **After every task commit:** Run the quick run command (Python) or the relevant build smoke (frontend tasks)
- **After every plan wave:** Run the full suite command
- **Before `/gsd-verify-work`:** Full suite must be green, coverage >= 80%, both frontends build
- **Max feedback latency:** ~30 seconds

---

## Per-Task Verification Map

| Task ID | Plan | Wave | Requirement | Threat Ref | Secure Behavior | Test Type | Automated Command | File Exists | Status |
|---------|------|------|-------------|------------|-----------------|-----------|-------------------|-------------|--------|
| 05-01-01 | 01 | 1 | CHAN-03 | — | Settings CORS/rate-limit charges | unit | `python -c "from src.config import settings; assert settings.CHAT_RATE_LIMIT=='20/minute'"` | ❌ W0 | ⬜ pending |
| 05-01-02 | 01 | 1 | HAND-02 | T-05-11 | Migration typee, FK CASCADE, pas d'op.execute | integration | `python -m pytest tests/test_migrations.py -k 0005 -x` | ❌ W0 | ⬜ pending |
| 05-01-03 | 01 | 1 | CHAN-02/03, HAND-01/02 | — | Tests RED collectes sans SyntaxError | unit | `python -m pytest tests/test_router_chat.py tests/agent/test_streaming.py tests/test_router_admin_inbox.py --co -q` | ❌ W0 | ⬜ pending |
| 05-02-01 | 02 | 2 | CHAN-02 | T-05-02/T-05-10 | Tokens streames, error event generique | unit | `python -m pytest tests/agent/test_streaming.py -x` | ❌ W0 | ⬜ pending |
| 05-02-02 | 02 | 2 | CHAN-03 | T-05-04/05/06/07 | conversation_id UUID4, bornes 422, URL citation filtree, pas de PII log | integration | `python -m pytest tests/test_router_chat.py -x` | ❌ W0 | ⬜ pending |
| 05-02-03 | 02 | 2 | CHAN-03 | T-05-01/09 | rate-limit + CORS allowlist actifs | integration | `python -m pytest tests/test_router_chat.py -x && python -c "from src.main import app; assert '/chat' in [r.path for r in app.routes]"` | ❌ W0 | ⬜ pending |
| 05-03-01 | 03 | 3 | HAND-01/02 | T-05-14/15/16/17 | auth X-Admin-Key, IDOR UUID4, bornes, pas de PII log | integration | `python -m pytest tests/test_router_admin_inbox.py -x` | ❌ W0 | ⬜ pending |
| 05-03-02 | 03 | 3 | HAND-01 | T-05-14 | /admin/inbox monte sous auth | integration | `python -c "from src.main import app; assert '/admin/inbox' in [r.path for r in app.routes]"` | ❌ W0 | ⬜ pending |
| 05-04-01 | 04 | 3 | CHAN-01 | T-05-19/20 | Shadow DOM, bundle IIFE self-contained | smoke | `cd frontend/widget && npm run build` | ❌ W0 | ⬜ pending |
| 05-04-02 | 04 | 3 | CHAN-02 | T-05-06 | SSE parse, pas de dangerouslySetInnerHTML | smoke | `cd frontend/widget && npm run build` (assert /chat + pas dangerouslySetInnerHTML) | ❌ W0 | ⬜ pending |
| 05-04-03 | 04 | 3 | CHAN-01 | T-05-18 | safeUrl + rel=noopener sur citations | smoke | `cd frontend/widget && npm run build` (assert noopener) | ❌ W0 | ⬜ pending |
| 05-05-01 | 05 | 4 | HAND-01/02 | T-05-21/22/23 | cle non persistee, JSX text, safeUrl | smoke | `cd frontend/inbox && npm run build` (assert /admin/inbox + pas dangerouslySetInnerHTML) | ❌ W0 | ⬜ pending |
| 05-05-02 | 05 | 4 | HAND-01 | T-05-24 | assets self-hosted (zero CDN) | unit | `python -c "from src.main import app" && python -c "src=open('Dockerfile',encoding='utf-8').read(); assert 'frontend-builder' in src"` | ✅ | ⬜ pending |
| 05-05-03 | 05 | 4 | CHAN-02/03, HAND-01/02 | all | suite complete verte, coverage >= 80% | integration | `python -m pytest --cov=src --cov-report=term-missing -q` | ❌ W0 | ⬜ pending |

*Status: ⬜ pending · ✅ green · ❌ red · ⚠️ flaky*

---

## Wave 0 Requirements

Wave 1 (Plan 05-01) EST le Wave 0 RED-first de cette phase. Il cree :

- [ ] `tests/test_migrations.py` — +3 tests migration 0005 (verts a la creation)
- [ ] `tests/test_router_chat.py` — 6 tests CHAN-02/CHAN-03 (RED jusqu'a Plan 02)
- [ ] `tests/agent/test_streaming.py` — 3 tests run_agent_stream (RED jusqu'a Plan 02) + `tests/agent/__init__.py`
- [ ] `tests/test_router_admin_inbox.py` — 5 tests HAND-01/HAND-02 (RED jusqu'a Plan 03)
- [ ] `tests/conftest.py` — fixture locale seed_escalated_conv (dans le fichier de test inbox)

---

## Manual-Only Verifications

| Behavior | Requirement | Why Manual | Test Instructions |
|----------|-------------|------------|-------------------|
| Streaming token-par-token visible | CHAN-02 | Perception visuelle de la progression des tokens (vs bloc) | Widget : taper une question KB, observer l'apparition progressive (checkpoint Plan 05 Task 4) |
| Isolation Shadow DOM sur page hote | CHAN-01 | Necessite une page hote tierce | Embarquer le script sur une page avec ses propres styles, verifier l'absence de clash (checkpoint Plan 05 Task 4) |
| Reprise localStorage apres reload | CHAN-01 | Interaction navigateur multi-chargement | Recharger la page, verifier la reprise de conversation (checkpoint Plan 05 Task 4) |
| Boucle handoff complete | HAND-01/02 | Flux multi-surface (widget -> inbox -> reponse) | Checkpoint Plan 05 Task 4 (how-to-verify detaille) |

---

## Validation Sign-Off

- [x] All tasks have `<automated>` verify or Wave 0 dependencies
- [x] Sampling continuity: no 3 consecutive tasks without automated verify
- [x] Wave 0 covers all MISSING references (Plan 01 cree tous les tests RED)
- [x] No watch-mode flags
- [x] Feedback latency < 30s (Python quick run) / build smoke frontends
- [x] `nyquist_compliant: true` set in frontmatter

**Requirements coverage:** CHAN-01 (Plan 04), CHAN-02 (Plans 02, 04), CHAN-03 (Plan 02),
HAND-01 (Plans 03, 05), HAND-02 (Plans 03, 05) — les 5 IDs mappes.

**Approval:** approved 2026-06-11
