---
gsd_state_version: 1.0
milestone: v2.0
milestone_name: — Multi-canal, e-commerce, apprentissage & observabilité
status: shipped
stopped_at: v2.0 milestone shipped + archived (tag v2.0) — next via /gsd-new-milestone
last_updated: "2026-06-17T20:13:56.615Z"
last_activity: 2026-06-17
progress:
  total_phases: 6
  completed_phases: 6
  total_plans: 21
  completed_plans: 21
  percent: 100
---

# Project State

## Project Reference

See: .planning/PROJECT.md (updated 2026-06-17)

**Core value:** Agent résout les tickets de façon fiable et auditable — citation obligatoire, score confiance, éval au cœur. La confiance prime sur l'autonomie maximale.
**Current focus:** v2.0 shipped — planification du prochain milestone (`/gsd-new-milestone`)

## Current Position

Milestone: v2.0 SHIPPED (2026-06-17) — 6 phases, 21 plans, tag v2.0
Status: archived (milestones/v2.0-ROADMAP.md + v2.0-REQUIREMENTS.md)
Next: `/gsd-new-milestone`
Last activity: 2026-06-17

Progress: [██████████] 100% (v2.0)

## Performance Metrics

**Velocity (v1.0 reference):**

- Total plans completed: 49
- Average duration: ~20 min/plan
- Total execution time: ~7 jours

**v1.0 By Phase:**

| Phase | Plans | Total | Avg/Plan |
|-------|-------|-------|----------|
| 01 | 3 | - | - |
| 02 | 4 | - | - |
| 03 | 3 | - | - |
| 04 | 3 | - | - |
| 05 | 5 | - | - |
| 06 | 3 | - | - |
| 07 | 4 | - | - |
| 08 | 4 | - | - |
| 09 | 4 | - | - |
| 10 | 4 | - | - |
| 11 | 2 | - | - |

**v2.0 By Phase:**

| Phase | Plans | Total | Avg/Plan |
|-------|-------|-------|----------|
| 07 | TBD | - | - |
| 08 | TBD | - | - |
| 09 | TBD | - | - |
| 10 | TBD | - | - |
| 11 | TBD | - | - |
| 12 | TBD | - | - |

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
| Phase 07 P01 | 15 | 3 tasks | 7 files |
| Phase 07 P03 | 22 | 2 tasks | 7 files |
| Phase 07 P02 | 10 | 3 tasks | 5 files |
| Phase 07 P04 | 20 | 3 tasks | 2 files |
| Phase 08 P01 | 10 | 2 tasks | 7 files |
| Phase 08 P02 | 37 | 3 tasks | 3 files |
| Phase 08 P03 | 9 | 3 tasks | 6 files |
| Phase 08 P04 | 47 | 3 tasks | 6 files |
| Phase 09 P01 | 17 | 2 tasks | 5 files |
| Phase 09 P02 | 30 | 4 tasks | 9 files |
| Phase 09 P03 | 451 | 3 tasks | 4 files |
| Phase 09-email-telegram P04 | 4343 | 3 tasks | 3 files |
| Phase 10 P01 | 8 | 3 tasks | 5 files |
| Phase 10 P02 | 25 | 2 tasks | 4 files |
| Phase 10 P03 | 643 | 3 tasks | 8 files |
| Phase 10 P04 | 48 | 3 tasks | 5 files |
| Phase 11 P01 | 6 | 3 tasks | 4 files |
| Phase 12 P01 | 45 | 3 tasks | 11 files |
| Phase 12 P02 | 15 | 2 tasks | 5 files |
| Phase 12 P12-03 | 20 | 2 tasks | 5 files |

## Accumulated Context

### Decisions

Decisions are logged in PROJECT.md Key Decisions table.
Recent decisions affecting current work:

- Stack verrouillé : FastAPI + LangGraph + pgvector + NeMo Guardrails + Arq+Redis + LiteLLM + React
- Observabilité v2.0 : Langfuse SDK-only (pas Server) — export OTel dual sur TracerProvider existant, zéro services supplémentaires dans docker compose
- WhatsApp : Cloud API = défaut production ; WPPConnect = dev/demo uniquement derrière WHATSAPP_BACKEND env flag (ban 68% en 12 mois documenté)
- Shopify : enrichissement dans retrieve_node (pas tool-calling node) — tool-calling déféré v3
- Learning loop : flow staged obligatoire pending → gate DeepEval ≥0.85 → promote (jamais ré-indexation immédiate, OWASP LLM08:2025)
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
- [Phase 07]: WidgetAdapter pure DTO in Phase 7 — no async_session_factory import, no conftest NullPool extension needed
- [Phase 07]: ChannelRegistry: module-level dict (not class) — consistent with v1.0 singleton pattern (settings, limiter)
- [Phase 07]: Migration 0006 (not 0007) for channel_ids — sequential delivery order chains 0005→0006
- [Phase 07]: get_or_create_conversation in src/channels/_db.py — keeps base.py DB-free (Protocol+dataclass only)
- [Phase 07]: session.flush() before ChannelIdMapping insert — gets server-side gen_random_uuid() conv.id without committing
- [Phase 07]: verify_webhook() as plain async function (not FastAPI Depends) — per-channel header/prefix variation suits explicit call better than Depends factory
- [Phase 07]: Registry lookup before HMAC in channel_webhook (404 before 403) — unknown channel checked first, consistent with route spec
- [Phase 07]: _widget_adapter singleton at module level in chat.py — pure DTO WidgetAdapter, async_session_factory kept at module level for conftest NullPool patch (CHAN-04 Plan 07-04)
- [Phase 08]: _on_ending() dual hook (OTel SDK 1.40+) : PIIScrubSpanProcessor implémente _on_ending + on_end pour compatibilité SDK 1.34-1.42+ sans héritage module-level
- [Phase 08]: Zéro egress LOCAL-ONLY : OTLPSpanExporter attaché uniquement si OTEL_EXPORTER_OTLP_ENDPOINT non vide — prouvé par test_local_export.py
- [Phase 08]: Pas de langfuse v2.0 — LangfuseSpanProcessor différé v2.1 (OBS-05), LOCAL-ONLY décidé CONTEXT.md
- [Phase 08]: provider.get_tracer() direct dans tests OBS-01 — OTel interdit set_tracer_provider une seconde fois par process
- [Phase 08]: functools.partial remplacé par wrappers async instrumentés pour branches session is not None (retrieve, decide)
- [Phase 08]: DAGMetric scores discrets (pas G-Eval) + LiteLLMModel(temperature=0) : déterminisme CI gate OBS-03
- [Phase 08]: test_golden_is_precomputed sans skipif (BLOCKER 4) : garde non-skippable garantit que le gate ne peut jamais dégénérer en stub logic-only
- [Phase 08]: LiteLLMModel importé depuis deepeval.models.llms.litellm_model (set_litellm_model absent en 4.0.6) — fix API découvert à l'exécution
- [Phase 08]: Noop fixture patche src.routers.chat.maybe_enqueue_judge uniquement — les tests sampler appellent le module source directement, patcher la source les neutralise
- [Phase 08]: Pool Arq singleton _arq_pool_singleton global (Pitfall 5) — un pool par process, pas de create_pool par réponse
- [Phase 08]: await maybe_enqueue_judge directement (pas asyncio.create_task) — enqueue Redis < quelques ms post-stream, task orphelin dans SSE generator risque annulation à fermeture
- [Phase 09]: [Phase 09-01]: router delegates auth to adapter.verify_request() — no hardcoded verify_webhook() in router
- [Phase 09]: [Phase 09-01]: DroppedMessage sentinel in base.py — adapter raises from parse_message, router returns 200 (never 4xx prevents retry loop storms)
- [Phase 09]: [Phase 09-01]: noop_channels_run_agent autouse fixture in conftest patches src.routers.channels.run_agent — prevents checkpointer RuntimeError in channel tests
- [Phase 09]: Mailgun timestamp+token HMAC: verify_request implements its own HMAC-SHA256 over f'{timestamp}{token}' — verify_webhook() incompatible, NOT reused
- [Phase 09]: Thread anchor = In-Reply-To if present else Message-ID — single deterministic key for channel_ids, recipient store, and outbound threading headers (CHAN-07)
- [Phase 09]: DB-backed recipient store (EmailReplyRecipient table) instead of in-process dict — race-free under concurrent inbound emails (T-09-10)
- [Phase 09]: [Phase 09-03]: Lazy Bot construction (property) — import safe without TELEGRAM_BOT_TOKEN at module load
- [Phase 09]: [Phase 09-03]: Update.model_validate context={bot:self.bot} mandatory — aiogram v3 Pitfall 2, TypeError without it
- [Phase 09]: [Phase 09-03]: DroppedMessage on no message/edited_message or no text — non-text Telegram updates silently accepted, no retry storm
- [Phase 09]: [Phase 09-03]: aiogram==3.26.0 pinned in pyproject.toml (was installed but undeclared)
- [Phase 09-email-telegram]: register_defaults() uses local imports for EmailAdapter+TelegramAdapter — same pattern as WidgetAdapter to avoid circular import at module load
- [Phase 09-email-telegram]: [Phase 09-04]: setWebhook guarded by if tg_token and tg_url — email-only and test deployments boot without Telegram env vars (T-09-15); transient error logs warning, never crashes startup
- [Phase 10]: _build_async_adapter direct imports (not registry.get) — worker process registry always empty (Pitfall 7)
- [Phase 10]: ASYNC_CHANNELS frozenset in router — explicit name set, not duck-typed is_async attribute
- [Phase 10]: SlackChallenge exception raised by parse_message; router catches it before enqueue branch, returns {challenge} synchronously (Pitfall 2)
- [Phase 10]: external_id="{channel_id}:{thread_ts}" compound key — encodes both parts needed for in-thread reply via chat_postMessage
- [Phase 10]: X-Slack-Retry-Num → DroppedMessage before any parsing — cheap dedup without Redis (Pitfall 1)
- [Phase 10]: bot_id events dropped in parse_message — prevents bot self-loop (T-10-10)
- [Phase 10]: WhatsAppBackend Protocol + lazy-import factory — env-only backend switch, zero code change (CHAN-12)
- [Phase 10]: DB-backed recipient store (EmailReplyRecipient keyed by msg id) for WhatsApp send_reply — same race-free pattern as email.py
- [Phase 10]: wppconnect compose service gated by profiles:[wppconnect] — default stack never starts it; WARNING on WPPConnectBackend construction
- [Phase 10]: Non-fatal dispatch: commit human reply first, then try adapter.send_reply; failure logs channel_name only (no PII), never raises
- [Phase 10]: get_conversation_origin uses select().where(conversation_id==X).limit(1) — FK not part of composite PK so session.get() not usable
- [Phase 11]: Combined name+email GraphQL variable filter — anti-IDOR + anti-injection, no interpolation into query document
- [Phase 11]: score=3.0 logit for Shopify enrichment passage — sigmoid(3.0)=0.952 > RELEVANCE_FLOOR=0.30, beats guardrail floor
- [Phase 11]: Shopify enrichment as plain dict appended after RAG loop — skips UUID conversion path (Pitfall 5 RESEARCH)
- [Phase 11]: Enrichment passage PREPENDED not appended in retrieve_node — guardrail_node reads passages[0].score; append would put Shopify data below low-relevance RAG passages
- [Phase 11]: try/except in retrieve_node wraps full enrichment block (fetch + prepend) as defense-in-depth — SHOP-04
- [Phase 12]: is_correction: bool = False in ReplyRequest — opt-in non-breaking (LEARN-01, D-6)
- [Phase 12]: get_auto_send_threshold collocated in system_config.py, session=None fallback to settings (LEARN-04, Pitfall 1)
- [Phase 12]: confidence persisted only on auto_sent in decide_node UPDATE (LEARN-03 EWMA data source)
- [Phase 12]: litellm lazy-import in correction_gate patched at module object level (not dotted string) — correction_gate is a module not a package
- [Phase 12]: ScopedSession patched to NullPool factory in gate tests — avoids Windows asyncpg cross-loop RuntimeError (same conftest pattern)
- [Phase 12]: enqueue gate_correction_job AFTER session.commit() in admin_inbox — row visible to Arq worker
- [Phase 12]: compute_ewma raises ValueError on empty input — caller guards; ewma_to_threshold lazy-imports settings to avoid circular import; ScopedSession patched manually in integration test with finally-restore

### Pending Todos

- Initier Meta Business phone number submission + rédiger 2 WhatsApp Message Templates dès le début de Phase 9 (délai externe 1-7j)
- Confirmer private app vs public app Shopify pour SolidScale avant plan Phase 11
- Vérifier statut maintenance basic-shopify-api avant Phase 11 (fallback : httpx direct)

### Blockers/Concerns

None currently. External prerequisites tracked above in Pending Todos.

### Quick Tasks Completed

| # | Description | Date | Commit | Directory |
|---|-------------|------|--------|-----------|
| 260612-08m | Fix teardown errors test_pipeline rerank stub independant de .env | 2026-06-12 | 41f5361 | [260612-08m-fix-teardown-errors-test-pipeline-rerank](./quick/260612-08m-fix-teardown-errors-test-pipeline-rerank/) |
| fast | Documenter RERANK_ENABLED=false + GITHUB_MODELS_KEY dans .env.example | 2026-06-12 | ecbc216 | — |
| 260612-rn2 | Robustesse citations multi-LLM (strip préfixe id: recopié par llama/mistral) | 2026-06-12 | 58b15c1 | [260612-rn2-robustesse-citations-multi-llm-strip-pre](./quick/260612-rn2-robustesse-citations-multi-llm-strip-pre/) |

## Session Continuity

Last session: 2026-06-16T21:41:15.870Z
Stopped at: Completed 12-03-PLAN.md — EWMA recalibration + full learning loop closed (LEARN-03/04)
Resume file: None
