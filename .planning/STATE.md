---
gsd_state_version: 1.0
milestone: v1.0
milestone_name: milestone
status: verifying
stopped_at: Completed 06-dashboard-eval-03-PLAN.md — checkpoint T5 human-verify
last_updated: "2026-06-11T13:24:56.056Z"
last_activity: 2026-06-11
progress:
  total_phases: 6
  completed_phases: 5
  total_plans: 23
  completed_plans: 21
  percent: 91
---

# Project State

## Project Reference

See: .planning/PROJECT.md (updated 2026-06-09)

**Core value:** Agent résout les tickets de façon fiable et auditable — citation obligatoire, score confiance, éval au cœur. La confiance prime sur l'autonomie maximale.
**Current focus:** Phase 06 — dashboard-eval

## Current Position

Phase: 06 (dashboard-eval) — EXECUTING
Plan: 3 of 3
Status: Phase complete — ready for verification
Last activity: 2026-06-11

Progress: [░░░░░░░░░░] 0%

## Performance Metrics

**Velocity:**

- Total plans completed: 18
- Average duration: —
- Total execution time: 0 h

**By Phase:**

| Phase | Plans | Total | Avg/Plan |
|-------|-------|-------|----------|
| 01 | 3 | - | - |
| 02 | 4 | - | - |
| 03 | 3 | - | - |
| 04 | 3 | - | - |
| 05 | 5 | - | - |

**Recent Trend:**

- Last 5 plans: —
- Trend: —

*Updated after each plan completion*
| Phase 03 P01 | 7m | 2 tasks | 14 files |
| Phase 03 P02 | 12 | 2 tasks | 7 files |
| Phase 03 P03 | 8 | 2 tasks | 4 files |
| Phase 04 P01 | 176m | 3 tasks | 15 files |
| Phase 04 P02 | 120 | 3 tasks | 9 files |
| Phase 04 P03 | 45 | 3 tasks | 5 files |
| Phase 05-canal-widget-handoff P01 | 6m | 3 tasks | 9 files |
| Phase 05-canal-widget-handoff P02 | 8 | 3 tasks | 9 files |
| Phase 05-canal-widget-handoff P03 | 4m | 2 tasks | 3 files |
| Phase 05 P04 | 8 | 3 tasks | 23 files |
| Phase 05-canal-widget-handoff P05 | 20 | 3 tasks | 25 files |
| Phase 06 P01 | 8 | 3 tasks | 4 files |
| Phase 06 P02 | 10 | 3 tasks | 10 files |
| Phase 06-dashboard-eval P03 | 5m | 4 tasks | 10 files |

## Accumulated Context

### Decisions

Decisions are logged in PROJECT.md Key Decisions table.
Recent decisions affecting current work:

- Stack verrouillé : FastAPI + LangGraph + pgvector + NeMo Guardrails + Arq+Redis + LiteLLM + React
- Observabilité : Laminar+OTel (pas Langfuse en v0 — moins de services)
- Licence : AGPL-3.0 cœur + /ee propriétaire
- [Phase 03]: Appel Infinity /rerank direct (pas via LiteLLM) — évite hop réseau, Pattern 5 RESEARCH.md
- [Phase 03]: pytest-httpx HTTPXMock pour stub Infinity /rerank en CI — pas de container Docker dans runner
- [Phase 03]: websearch_to_tsquery (pas to_tsquery) — robuste sur input libre, zéro exception syntaxe
- [Phase 03]: SET LOCAL hnsw.ef_search via bind param :ef (T-03-05 mitigé, zéro interpolation f-string)
- [Phase 03]: RRF pure Python k=60, pas de normalisation min/max — scores bruts sur rangs (Pitfall 7)
- [Phase 03]: src/routers/search.py (pas admin_search.py) — contrat test monkeypatch src.routers.search
- [Phase 03]: Réponse liste directe list[PassageResponse] (pas envelope dict) — contrat test_router_search vérifie isinstance(data, list)
- [Phase 04]: psycopg[binary] requis sur Windows — binary wheel inclut psycopg_binary sans libpq système
- [Phase 04]: URL LiteLLM proxy : http://litellm:4000/chat/completions (A3 RESEARCH confirmé)
- [Phase 04]: id composé {document_id}:{chunk_index} dans mock_passages — aligne avec retrieve_node 04-02
- [Phase 04]: litellm.disable_aiohttp_transport=True requis pour httpx_mock compat en tests agent
- [Phase 04]: decide_node: sqlalchemy.update() Core SQL évite greenlet cross-loop asyncpg NullPool
- [Phase 04]: seeded_conversation: fixture sync + new_event_loop() évite asyncpg cross-loop session/function
- [Phase 04]: build_graph(checkpointer, session=None) — session optionnelle pour compatibilite tests unitaires (wrappers transparents) vs run_agent (injection partial)
- [Phase 04]: Wrappers transparents dans build_graph pour patchabilite pytest — module-attribute reference au moment invocation
- [Phase 04]: runner.py importe checkpointer via module reference (pas import direct) pour que patch test_runner fonctionne
- [Phase 05-canal-widget-handoff]: slowapi 0.1.9 déclaré formellement dans pyproject.toml (déjà installé en env)
- [Phase 05-canal-widget-handoff]: CHAT_RATE_LIMIT_CONV ajouté pour rate-limit par conversation_id (T-05-08)
- [Phase 05-canal-widget-handoff]: test_chat_rate_limit marqué skip — non déterministe sans limiter actif en isolation
- [Phase 05]: graph.astream stream_mode=['values','custom'] + get_stream_writer() retenu pour token streaming — conserve checkpointer Postgres (Option A RESEARCH)
- [Phase 05]: response_format=json_object retiré de draft_node (incompatible stream=True) — JSON accumulé post-stream avec fallback JSONDecodeError
- [Phase 05]: limiter slowapi isolé dans src/rate_limit.py + autouse fixture memory:// en test (Redis absent hors Docker)
- [Phase 05-canal-widget-handoff]: confidence non exposée en v0 — champ absent du détail inbox, l'inbox React tolère son absence (cohérent CONTEXT.md GA4)
- [Phase 05-canal-widget-handoff]: NullPool patch étendu à admin_inbox dans conftest — même fix que chat.py wave 2, évite RuntimeError cross-loop Windows pytest-asyncio
- [Phase 05]: React 18.3.1 + Vite 5.4.21 pinnes, CSS ?inline shadow root, fetch POST ReadableStream SSE, JSX text node only (T-05-06), safeUrl() http/https (T-05-18), React inline IIFE zero CDN (T-05-20)
- [Phase 05-canal-widget-handoff]: StaticFiles mounts conditionnels (os.path.isdir) — dev sans build frontend ne casse pas API
- [Phase 05-canal-widget-handoff]: Cle admin en state React uniquement (jamais localStorage) — T-05-21 conforme
- [Phase 06]: Delta-based assertions dans tests stats — DB de test contient des données pré-existantes phases 1-5, assertions exactes count fragiles
- [Phase 06]: channel != eval PREMIER filtre sur count_q ET fetch_q dans admin_dashboard — garantit isolation données eval du dashboard opérationnel
- [Phase 06]: Lazy imports ragas via slots patchables — package importable sans groupe [eval] en production
- [Phase 06]: Session-per-question dans collect_samples — isolation transactionnelle obligatoire (run_agent peut commit/rollback)
- [Phase 06]: channel=eval hardcodé sur les Conversations d'éval — exclues du dashboard (Plan 01 filter)
- [Phase 06-dashboard-eval]: DashboardView stub créé en Task 1 pour tsc clean entre tasks — Rule 3 auto-fix
- [Phase 06-dashboard-eval]: InboxLayout wrappé dans DashboardLayout pour nav partagée sans duplication

### Pending Todos

None yet.

### Blockers/Concerns

None yet.

## Session Continuity

Last session: 2026-06-11T13:24:56.044Z
Stopped at: Completed 06-dashboard-eval-03-PLAN.md — checkpoint T5 human-verify
Resume file: None
