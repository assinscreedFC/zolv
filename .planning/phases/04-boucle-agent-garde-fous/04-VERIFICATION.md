---
phase: 04-boucle-agent-garde-fous
verified: 2026-06-11T00:00:00Z
status: passed
score: 5/5 must-haves verified
re_verification: null
gaps: []
deferred: []
human_verification: []
---

# Phase 4: Boucle agent + garde-fous — Verification Report

**Phase Goal:** L'agent résout une question client de bout en bout — de la classification à la décision auto-send (confiance >= 0,85) ou escalade — avec des garde-fous anti-hallucination actifs, état LangGraph persisté Postgres
**Verified:** 2026-06-11
**Status:** passed
**Re-verification:** No — initial verification

---

## Goal Achievement

### Observable Truths (from ROADMAP.md Success Criteria)

| # | Truth | Status | Evidence |
|---|-------|--------|----------|
| 1 | L'agent classifie l'intention d'un message entrant et sélectionne la stratégie de retrieval appropriée | VERIFIED | `classify_node` (AGENT-01) + `route_after_classify` (smalltalk → decide, other → retrieve) in `src/agent/graph.py` L31-40 |
| 2 | La réponse rédigée est contrainte au contexte récupéré (pas de génération libre hors contexte) | VERIFIED | `draft_node` returns `{draft: None, citations: []}` if no passages (GUARD-01); `DRAFT_SYSTEM` built with `.format(context_block=...)` from controlled passages only — message goes in user role |
| 3 | Chaque réponse inclut une citation vers sa source et un score de confiance numérique | VERIFIED | `guardrail_node` enforces GUARD-02 (citation required, validates IDs) and GUARD-03 (`compute_confidence = mean(sigmoid(score))` on cited passages); `confidence` field in AgentState |
| 4 | L'agent auto-envoie si confiance >= 0,85 et escalade sinon — le comportement est observable via les logs | VERIFIED | `decide_node` L46: `elif confidence >= settings.CONFIDENCE_THRESHOLD`; `CONFIDENCE_THRESHOLD = 0.85` in `src/config.py`; structured JSON log at L65 with event/decision/confidence/intent (no PII) |
| 5 | L'état du graphe LangGraph persiste en Postgres : une conversation escaladée survit à un redémarrage de l'API | VERIFIED | `AsyncPostgresSaver` in `src/agent/checkpointer.py` with dedicated psycopg pool; `test_checkpoint_persists_across_graph_restart` proves state via `graph2.aget_state(config)` on real Postgres; lifespan in `src/main.py` init/close at startup |

**Score:** 5/5 truths verified

---

### Requirements Coverage

| Requirement | Plan(s) | Description | Status | Evidence |
|-------------|---------|-------------|--------|----------|
| AGENT-01 | 04-01, 04-02 | L'agent classifie l'intention du message entrant | SATISFIED | `src/agent/nodes/classify.py` — `classify_node` with LiteLLM JSON, fallback to "other"; taxonomie 5 classes; tests `test_classify_kb_question` + `test_classify_fallback` GREEN |
| AGENT-02 | 04-01, 04-03 | Boucle LangGraph classify→retrieve→draft→guardrail→decide | SATISFIED | `src/agent/graph.py` — `StateGraph` 5 nodes, `add_conditional_edges` for smalltalk short-circuit; `test_smalltalk_routing` (retrieve not called) + `test_full_pipeline_routing` GREEN |
| AGENT-03 | 04-01, 04-02, 04-03 | Auto-envoie si confiance ≥ 0,85, escalade sinon | SATISFIED | `settings.CONFIDENCE_THRESHOLD = 0.85`; `decide_node` uses this threshold; `test_auto_sent` + `test_escalade` + `test_post_admin_agent_happy_path` GREEN |
| AGENT-04 | 04-01, 04-03 | État du graphe persiste en Postgres | SATISFIED | `AsyncPostgresSaver` with psycopg pool; `test_checkpoint_persists_across_graph_restart` (integration, real Postgres) GREEN; lifespan wired in `src/main.py` |
| GUARD-01 | 04-01, 04-02 | Répond uniquement depuis le contexte récupéré | SATISFIED | `guardrail_node` checks: no_passages → escalate, low_relevance (sigmoid < RELEVANCE_FLOOR) → escalate, no_draft → escalate; `draft_node` returns null draft if no passages |
| GUARD-02 | 04-01, 04-02 | Chaque réponse inclut une citation vers sa source | SATISFIED | `guardrail_node` checks: no_citations → escalate; invalid citations (ids not in passage set) → escalate; valid citations required for confidence calculation |
| GUARD-03 | 04-01, 04-02 | Chaque réponse porte un score de confiance | SATISFIED | `compute_confidence = mean(sigmoid(score))` on cited passages; 0.0 if any guard fails; `test_guard03_confidence_formula` GREEN |

All 7 requirement IDs from PLAN frontmatter accounted for. REQUIREMENTS.md Traceability table marks all 7 as `Complete`.

---

### Required Artifacts

| Artifact | Expected | Status | Details |
|----------|----------|--------|---------|
| `src/agent/graph.py` | build_graph(checkpointer, session) + add_conditional_edges | VERIFIED | 119 lines; `StateGraph`, `add_conditional_edges`, `functools.partial`, `route_after_classify`; session=None supported for unit tests via transparent wrappers |
| `src/agent/runner.py` | run_agent(message, conversation_id, session) | VERIFIED | Uses module-reference `_checkpointer_mod.get_checkpointer()` (patchable); calls `build_graph(checkpointer, session)`; `thread_id=str(conversation_id)` in config |
| `src/agent/state.py` | AgentState TypedDict | VERIFIED | 9 fields: message, conversation_id, intent, passages, draft, citations, confidence, decision, escalation_reason; INTENTS constant |
| `src/agent/guardrails.py` | sigmoid + compute_confidence (GUARD-03) | VERIFIED | `sigmoid` uses `math.exp`; `compute_confidence` = mean(sigmoid(score)) on cited passages; RELEVANCE_FLOOR imported from settings (not hardcoded) |
| `src/agent/nodes/classify.py` | classify_node LiteLLM JSON (AGENT-01) | VERIFIED | `acompletion` with `response_format={"type": "json_object"}`; `CLASSIFY_SYSTEM` is a static constant; fallback to "other" on exception or out-of-taxonomy |
| `src/agent/nodes/retrieve.py` | retrieve_node calling RAG pipeline | VERIFIED | `rag_retrieve(session, query, top_k=20, top_n=5)`; `dataclasses.asdict`; `d["id"] = f"{document_id}:{chunk_index}"`; score preserved |
| `src/agent/nodes/draft.py` | draft_node with context constraint | VERIFIED | Returns `{draft: None, citations: []}` if no passages (GUARD-01); `DRAFT_SYSTEM.format(context_block=...)` controlled; message in user role only |
| `src/agent/nodes/guardrail.py` | guardrail_node GUARD-01/02/03 in order | VERIFIED | 6 checks in Pattern 6 order: no_passages, low_relevance, no_draft, no_citations, invalid_citations, then compute_confidence |
| `src/agent/nodes/decide.py` | decide_node threshold + DB update | VERIFIED | `settings.CONFIDENCE_THRESHOLD`; smalltalk → escalated; auto_sent or escalated; `sqlalchemy.update()` Core SQL + `flush()`; structured JSON log without PII |
| `src/agent/checkpointer.py` | AsyncPostgresSaver with psycopg pool | VERIFIED | `replace("postgresql+asyncpg://", "postgresql://")` (Pitfall 1); `max_size=5`; `autocommit=True`; `setup()` idempotent; no `pipeline=True` |
| `src/routers/admin_agent.py` | POST /admin/agent auth + bounds | VERIFIED | `Field(min_length=1, max_length=2000)`; `dependencies=[Depends(require_admin_key)]`; `body.message` never logged; thin wrapper on `run_agent` |
| `src/main.py` | lifespan + router mounted | VERIFIED | `@asynccontextmanager async def lifespan`; `init_checkpointer()` / `close_checkpointer()`; `admin_agent.router` included; existing routers preserved |
| `src/models/conversation.py` | Conversation ORM (table conversations) | VERIFIED | id (UUID PK), status (String 20), channel (String 20), draft (Text nullable), created_at, updated_at |
| `src/config.py` | CONFIDENCE_THRESHOLD + agent settings | VERIFIED | `CONFIDENCE_THRESHOLD = 0.85`, `RELEVANCE_FLOOR = 0.30`, `CLASSIFY_MODEL = "gpt-4o-mini"`, `DRAFT_MODEL = "gpt-4o-mini"` |
| `alembic/versions/0004_conversations.py` | Migration table conversations | VERIFIED | `down_revision="0003"`; typed API; no `op.execute` raw SQL |
| `tests/agent/conftest.py` | mock_passages, seeded_conversation, agent_checkpointer | VERIFIED | `mock_passages` with composite `{doc_id}:{chunk_index}` id format and raw `score` logits; `seeded_conversation` sync with dedicated loop; `agent_checkpointer` with psycopg pool |

---

### Key Link Verification

| From | To | Via | Status | Details |
|------|----|-----|--------|---------|
| `src/agent/graph.py` | smalltalk short-circuit | `add_conditional_edges` + `route_after_classify` | WIRED | L108-112: `add_conditional_edges("classify", route_after_classify, {"retrieve": "retrieve", "decide": "decide"})`; `route_after_classify` returns "decide" if intent=="smalltalk" |
| `src/agent/runner.py` | `graph.ainvoke` with thread_id | `config = {"configurable": {"thread_id": str(conversation_id)}}` | WIRED | L34: `config = {"configurable": {"thread_id": str(conversation_id)}}`; passed to `graph.ainvoke` |
| `src/main.py` | `init_checkpointer` / `close_checkpointer` | FastAPI `lifespan` asynccontextmanager | WIRED | L11-15: lifespan calls `init_checkpointer()` before yield, `close_checkpointer()` after |
| `src/agent/nodes/guardrails.py` | sigmoid on rerank scores | `math.exp` | WIRED | `sigmoid(x) = 1.0 / (1.0 + math.exp(-x))` — normalises raw logits to [0,1] |
| `src/agent/nodes/retrieve.py` | `src.rag.pipeline.retrieve` | `dataclasses.asdict` + id construction | WIRED | L33-47: `await rag_retrieve(session, query, top_k=20, top_n=5)`; asdict + `d["id"] = f"{document_id}:{chunk_index}"` |
| `src/config.py` | `settings.CONFIDENCE_THRESHOLD` | pydantic-settings field | WIRED | `CONFIDENCE_THRESHOLD: float = 0.85` in Settings class; used in `decide_node` via `settings.CONFIDENCE_THRESHOLD` |

---

### Data-Flow Trace (Level 4)

| Artifact | Data Variable | Source | Produces Real Data | Status |
|----------|---------------|--------|--------------------|--------|
| `guardrail_node` | `confidence` | `compute_confidence(passages, valid_citations)` which calls `sigmoid(p["score"])` on rerank logits from RAG pipeline | Yes — raw rerank scores from cross-encoder flow through sigmoid to confidence | FLOWING |
| `decide_node` | `decision` | `confidence >= settings.CONFIDENCE_THRESHOLD` | Yes — real confidence from guardrail; threshold from settings (not hardcoded) | FLOWING |
| `run_agent` | `result` dict | `graph.ainvoke` → full 5-node pipeline on real Postgres checkpointer | Yes — end-to-end with real LiteLLM (mocked in tests) and real Postgres | FLOWING |
| `POST /admin/agent` response | `decision`, `confidence`, `citations`, `intent` | `run_agent(body.message, conv_id, session)` | Yes — thin wrapper, no hardcoded data returned | FLOWING |

---

### Behavioral Spot-Checks

Step 7b: SKIPPED for live API invocation (requires running server + LiteLLM proxy). Test suite results serve as behavioral proof instead.

| Behavior | Evidence | Status |
|----------|----------|--------|
| 105 tests pass, 0 failed, 2 skipped | From test run with real Postgres reported in 04-03-SUMMARY.md | PASS |
| `src/agent/` coverage 88% | Exceeds 80% target (CLAUDE.md rule) | PASS |
| POST /admin/agent 401 without key | `test_post_admin_agent_requires_key` GREEN | PASS |
| POST /admin/agent 422 message > 2000 chars | `test_post_admin_agent_message_too_long` GREEN | PASS |
| AGENT-04 checkpoint persists across graph restart | `test_checkpoint_persists_across_graph_restart` GREEN (integration, real Postgres) | PASS |

---

### NeMo Guardrails Absence — CONTEXT Decision Honored

The CONTEXT.md (GA3) explicitly defers NeMo Guardrails to post-v0: "garde-fous in-graph déterministes en v0 — NeMo Guardrails DIFFÉRÉ". No files in `src/` import `nemoguardrails` or `nemo_guardrails`. The deferred decision is correctly implemented with deterministic in-graph guards (GUARD-01/02/03) instead. This is an accepted architectural deviation documented in the context.

---

### Anti-Patterns Found

| File | Pattern | Severity | Assessment |
|------|---------|----------|------------|
| `src/agent/checkpointer.py` | `max_size=5` without `min_size` | INFO | psycopg-pool 3.3.1 default min_size=4 — functional in production context. Test fixture correctly uses `min_size=1, max_size=2`. Not a stub — production pool with explicit max_size=5 operates correctly (min_size defaults below max_size). |
| `src/agent/graph.py` | `return {"draft": None, "citations": []}` in draft_node | INFO | Not a stub — this is intentional GUARD-01 logic: returns null draft when no passages available. Code comment confirms purpose. |

No blockers or warnings found. All `return None` / `return {}` patterns found are intentional guard logic, not stubs.

---

### Human Verification Required

None. All phase behaviors have automated verification per the VALIDATION.md sign-off. The 105-test suite on real Postgres covers all observable behaviors including integration paths.

---

## Gaps Summary

No gaps. All 5 ROADMAP success criteria verified as implemented and wired. All 7 requirement IDs (AGENT-01..04, GUARD-01..03) satisfied with test evidence. Key architectural decisions honored: NeMo Guardrails correctly absent (deferred per CONTEXT GA3), confidence threshold 0.85 from settings (not hardcoded), RELEVANCE_FLOOR from settings (not hardcoded), no PII in logs, no `pipeline=True`, no `op.execute` raw SQL in migration.

---

_Verified: 2026-06-11_
_Verifier: Claude (gsd-verifier)_
