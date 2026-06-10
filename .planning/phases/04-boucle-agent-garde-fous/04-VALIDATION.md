---
phase: 04
slug: boucle-agent-garde-fous
status: approved
nyquist_compliant: true
wave_0_complete: false
created: 2026-06-11
---

# Phase 04 — Validation Strategy

> Per-phase validation contract for feedback sampling during execution.

---

## Test Infrastructure

| Property | Value |
|----------|-------|
| **Framework** | pytest 8.x + pytest-asyncio 0.24 |
| **Config file** | pyproject.toml `[tool.pytest.ini_options]` |
| **Quick run command** | `DATABASE_URL=postgresql+asyncpg://zolv:testpass@localhost:5432/zolv_test python -m pytest tests/agent/ -x -q` |
| **Full suite command** | `DATABASE_URL=postgresql+asyncpg://zolv:testpass@localhost:5432/zolv_test python -m pytest --cov=src --cov-report=term-missing -q` |
| **Estimated runtime** | ~30 seconds (quick), ~90 seconds (full + integration Postgres) |

> Tests intégration (checkpoint, decide escalade) tournent sur le vrai Postgres de test (`zolv_test`) — pas de mock DB (règle CLAUDE.md). Appels LiteLLM mockés via `pytest_httpx`.

---

## Sampling Rate

- **After every task commit:** Run quick command — `DATABASE_URL=postgresql+asyncpg://zolv:testpass@localhost:5432/zolv_test python -m pytest tests/agent/ -x -q`
- **After every plan wave:** Run full command — `DATABASE_URL=postgresql+asyncpg://zolv:testpass@localhost:5432/zolv_test python -m pytest --cov=src --cov-report=term-missing -q`
- **Before `/gsd-verify-work`:** Full suite must be green, `src/agent/` coverage >= 80%
- **Max feedback latency:** ~30 seconds (quick)

---

## Per-Task Verification Map

> Automated command = exactement le contenu du bloc `<verify><automated>` de chaque tâche. Préfixer par `DATABASE_URL=postgresql+asyncpg://zolv:testpass@localhost:5432/zolv_test` lorsque la tâche touche la DB.

| Task ID | Plan | Wave | Requirement | Threat Ref | Secure Behavior | Test Type | Automated Command | File Exists | Status |
|---------|------|------|-------------|------------|-----------------|-----------|-------------------|-------------|--------|
| 04-01-01 | 01 | 1 | AGENT-03 / AGENT-04 (settings, deps) | T-04-01 | Deps pinnées importables, settings seuil 0.85 + floor + aliases chargés | unit (smoke import) | `python -c "import langgraph, langgraph.checkpoint.postgres.aio, psycopg, psycopg_pool, litellm; from src.config import settings; assert settings.CONFIDENCE_THRESHOLD == 0.85; assert settings.RELEVANCE_FLOOR == 0.30; assert settings.CLASSIFY_MODEL and settings.DRAFT_MODEL; print('OK')"` | ✅ | ⬜ pending |
| 04-01-02 | 01 | 1 | AGENT-04 | T-04-01 / T-04-02 / T-04-03 | URL DB jamais loggée, migration 0004 sans `op.execute`, pool psycopg `max_size=5` borné, table `checkpoint_migrations` créée par `setup()` | integration (real Postgres) | `DATABASE_URL=postgresql+asyncpg://zolv:testpass@localhost:5432/zolv_test alembic upgrade head && DATABASE_URL=… python -c "<init_checkpointer→get_checkpointer→assert checkpoint_migrations exists→close_checkpointer; prints CHECKPOINTER_INTEGRATION_OK>"` | ✅ | ⬜ pending |
| 04-01-03 | 01 | 1 | AGENT-01..04 + GUARD-01..03 (RED contracts) | — | Suite RED collectable, mock_passages id composé `{document_id}:{chunk_index}`, no PII fixtures | unit + integration (collect/RED) | `python -m pytest tests/agent/ tests/test_router_agent.py --collect-only -q; python -m pytest tests/agent/ tests/test_router_agent.py -q` | ✅ | ⬜ pending |
| 04-02-01 | 02 | 2 | GUARD-03 | T-04-07 | `compute_confidence = mean(sigmoid(score))` sur passages cités, 0.0 si aucune citation valide | unit | `python -m pytest tests/agent/test_guardrail.py -x -q` | ✅ | ⬜ pending |
| 04-02-02 | 02 | 2 | AGENT-01, GUARD-01 | T-04-04 / T-04-05 | classify fallback `other`, draft null si pas de passage, prompt non construit en f-string avec message client | unit | `python -m pytest tests/agent/test_classify.py -x -q` | ✅ | ⬜ pending |
| 04-02-03 | 02 | 2 | AGENT-03, GUARD-01, GUARD-02, GUARD-03 | T-04-05 / T-04-06 / T-04-07 | guardrail ordre GUARD-01/02/03, decide seuil 0.85, log structuré sans PII (ni message ni draft) | unit + integration (real Postgres) | `python -m pytest tests/agent/test_guardrail.py tests/agent/test_decide.py -x -q` | ✅ | ⬜ pending |
| 04-03-01 | 03 | 3 | AGENT-02 | T-04-11 | Graphe 5 nœuds, court-circuit smalltalk, `build_graph(checkpointer, session)` two-arg, thread_id propagé | unit + integration | `python -m pytest tests/agent/test_graph.py tests/agent/test_runner.py -x -q` | ✅ | ⬜ pending |
| 04-03-02 | 03 | 3 | AGENT-03, AGENT-04 | T-04-08 / T-04-09 / T-04-10 | `min_length=1` + `max_length=2000` (DoS), `require_admin_key` (401), message jamais loggé (PII), lifespan checkpointer | integration (FastAPI + Postgres) | `python -m pytest tests/test_router_agent.py -x -q` | ✅ | ⬜ pending |
| 04-03-03 | 03 | 3 | AGENT-04 | T-04-01 | State LangGraph survit à la recréation du graphe (persistance Postgres), couverture src/agent >= 80% | integration (real Postgres) | `python -m pytest tests/agent/test_checkpoint.py -x -q -m integration; python -m pytest tests/agent/ tests/test_router_agent.py --cov=src/agent --cov-report=term-missing -q` | ✅ | ⬜ pending |

*Status: ⬜ pending · ✅ green · ❌ red · ⚠️ flaky*

> Sampling continuity: 9 tasks, chaque tâche porte un `<automated>` — aucune séquence de 3 tâches sans verify automatisé.

---

## Requirement → Validating Test(s)

> Les 7 requirement IDs de la phase, chacun mappé à son/ses test(s) validant(s).

| Req ID | Validating Test(s) | Plan/Task | Type |
|--------|--------------------|-----------|------|
| AGENT-01 | `tests/agent/test_classify.py::test_classify_kb_question`, `::test_classify_fallback` | 04-02-02 (GREEN), RED écrit 04-01-03 | unit |
| AGENT-02 | `tests/agent/test_graph.py::test_smalltalk_routing`, `::test_full_pipeline_routing` | 04-03-01 (GREEN), RED écrit 04-01-03 | unit |
| AGENT-03 | `tests/agent/test_decide.py::test_auto_sent`, `::test_escalade` ; `tests/test_router_agent.py::test_post_admin_agent_happy_path` | 04-02-03 + 04-03-02 (GREEN), RED écrit 04-01-03 | unit + integration |
| AGENT-04 | `tests/agent/test_checkpoint.py::test_checkpoint_persists_across_graph_restart` ; checkpointer integration verify 04-01-02 | 04-03-03 (GREEN), infra 04-01-02 | integration |
| GUARD-01 | `tests/agent/test_guardrail.py::test_guard01_no_passages`, `::test_guard01_low_relevance` | 04-02-01 + 04-02-03 (GREEN), RED écrit 04-01-03 | unit |
| GUARD-02 | `tests/agent/test_guardrail.py::test_guard02_no_citations`, `::test_guard02_invalid_citations` | 04-02-03 (GREEN), RED écrit 04-01-03 | unit |
| GUARD-03 | `tests/agent/test_guardrail.py::test_guard03_confidence_formula` | 04-02-01 (GREEN), RED écrit 04-01-03 | unit |

---

## Wave Requirements

> RED-first foundation : tous les tests sont écrits en Wave 1 (plan 04-01 Task 3), passent GREEN en Wave 2 (04-02) et Wave 3 (04-03).

| Wave | Plan(s) | Requirements (validés à la fin de la wave) | Tests passés au GREEN dans cette wave |
|------|---------|--------------------------------------------|----------------------------------------|
| 1 (RED-first foundation) | 04-01 | Infra AGENT-04 (deps, migration 0004, checkpointer) ; tous les contrats RED écrits pour AGENT-01..04 + GUARD-01..03 | Aucun test métier GREEN — suite agent intentionnellement RED (modules d'implémentation absents). Seul l'import des deps + intégration checkpointer (04-01-02) est vert. |
| 2 | 04-02 | AGENT-01, GUARD-01, GUARD-02, GUARD-03 | `test_guardrail.py` (5 tests), `test_classify.py` (2 tests), `test_decide.py::test_auto_sent` + `::test_escalade` |
| 3 | 04-03 | AGENT-02, AGENT-03, AGENT-04 | `test_graph.py`, `test_runner.py`, `test_router_agent.py`, `test_checkpoint.py` |

> Files encore RED à l'entrée de Wave 3 : `test_graph.py`, `test_checkpoint.py`, `test_runner.py`, `test_router_agent.py` (cf. 04-03 Task 3). Tout autre rouge = régression.

---

## Wave 0 / RED-first Requirements

> Cette phase suit le pattern RED-first : les fichiers de test sont créés en Wave 1 (plan 04-01 Task 3), pas dans une "Wave 0" séparée. `wave_0_complete` reste `false` jusqu'à exécution réelle de 04-01.

- [ ] `tests/agent/__init__.py`
- [ ] `tests/agent/conftest.py` — fixtures `mock_passages` (id composé `{document_id}:{chunk_index}`), `seeded_conversation`, `agent_checkpointer`
- [ ] `tests/agent/test_classify.py` — AGENT-01 + capture URL LiteLLM réelle (A3)
- [ ] `tests/agent/test_graph.py` — AGENT-02 (routing smalltalk + full pipeline)
- [ ] `tests/agent/test_guardrail.py` — GUARD-01/02/03 (5 tests)
- [ ] `tests/agent/test_decide.py` — AGENT-03 (auto_sent + escalade integration)
- [ ] `tests/agent/test_checkpoint.py` — AGENT-04 (integration vrai Postgres)
- [ ] `tests/agent/test_runner.py` — run_agent end-to-end (httpx_mock LiteLLM)
- [ ] `tests/test_router_agent.py` — POST /admin/agent (401, 422 too long, happy path)
- [ ] Framework : pytest 8.x + pytest-asyncio déjà installés (phases 1-3) — aucune install framework requise.

---

## Manual-Only Verifications

| Behavior | Requirement | Why Manual | Test Instructions |
|----------|-------------|------------|-------------------|

*None — all phase behaviors have automated verification. L'URL réelle du proxy LiteLLM (A3) est capturée automatiquement via `httpx_mock.get_requests()` dans `test_classify.py`, pas une étape manuelle.*

---

## Validation Sign-Off

- [x] All tasks have `<automated>` verify or Wave 0/RED dependencies (9/9 tasks)
- [x] Sampling continuity: no 3 consecutive tasks without automated verify
- [x] Wave 0 / RED-first covers all MISSING references (9 fichiers de test mappés)
- [x] No watch-mode flags
- [x] Feedback latency < 30s (quick command)
- [x] `nyquist_compliant: true` set in frontmatter
- [x] All 7 requirement IDs (AGENT-01..04, GUARD-01..03) mapped to validating test(s)

**Approval:** approved 2026-06-11
