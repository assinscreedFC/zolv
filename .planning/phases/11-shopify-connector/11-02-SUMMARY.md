---
phase: 11-shopify-connector
plan: 02
subsystem: api
tags: [shopify, rag, retrieve, enrichment, intent-routing, pii-minimization]

# Dependency graph
requires:
  - phase: 11-01
    provides: fetch_order_facts(message)->dict|None, build_enrichment_passage(facts)->dict, SHOPIFY_PASSAGE_ID

provides:
  - retrieve_node enriched with intent-branch Shopify hook (order_status/return → passages[0]=shopify:order score=3.0)
  - SHOP-04 fallback: fetch failure/None → RAG-only, no exception propagation
  - SHOP-03 guarantee: retrieve_node returns only {"passages":...}, no PII in AgentState
  - 7-test integration suite covering intent gating, prepend order, fallback, no-PII-in-return

affects: [agent-graph, draft-node, guardrail-node, decide-node, phase-12]

# Tech tracking
tech-stack:
  added: []
  patterns:
    - "Intent-gated enrichment: branch on state.get('intent') in ('order_status','return') after RAG loop, before return"
    - "Prepend enrichment passage as passages[0] to guarantee guardrail score (sigmoid(3.0)=0.952 > RELEVANCE_FLOOR)"
    - "try/except around enrichment call — SHOP-04 defense-in-depth even though fetch_order_facts never raises itself"

key-files:
  created:
    - tests/agent/test_retrieve_shopify.py
  modified:
    - src/agent/nodes/retrieve.py

key-decisions:
  - "Enrichment passage PREPENDED not appended — guardrail_node reads passages[0].score; append would put Shopify data below low-relevance RAG passages"
  - "Plain dict from build_enrichment_passage bypasses dataclasses.asdict + UUID conversion path (Pitfall 5) — already a compatible dict"
  - "try/except in retrieve_node wraps both fetch AND the if-facts check — defense-in-depth even though fetch_order_facts is SHOP-04 guaranteed non-raising"

patterns-established:
  - "Pattern: monkeypatch src.agent.nodes.retrieve.fetch_order_facts (not src.integrations.shopify.fetch_order_facts) for retrieve_node tests"
  - "Pattern: pass session=AsyncMock() for retrieve_node unit tests — rag_retrieve is also mocked so no real DB needed"

requirements-completed: [SHOP-01, SHOP-03, SHOP-04]

# Metrics
duration: 15min
completed: 2026-06-16
---

# Phase 11 Plan 02: Shopify Enrichment Hook in retrieve_node Summary

**Intent-gated Shopify enrichment in retrieve_node: order_status/return intents prepend a score=3.0 passage as passages[0]; all failures fall back to RAG-only with no exception propagation (SHOP-01/03/04)**

## Performance

- **Duration:** ~15 min
- **Started:** 2026-06-16T18:32:15Z
- **Completed:** 2026-06-16T18:47:00Z
- **Tasks:** 3 (TDD: RED + GREEN + regression gate)
- **Files modified:** 2

## Accomplishments

- Added `from src.integrations.shopify import build_enrichment_passage, fetch_order_facts` to retrieve_node
- Inserted intent-branch after the RAG `for p in passages_raw` loop: gates on `intent in ("order_status", "return")`, calls `fetch_order_facts(state["message"])`, prepends result via `[build_enrichment_passage(facts)] + passages_dicts`
- Wrapped the entire enrichment block in `try/except Exception` — any unexpected failure logs a warning with no PII and returns RAG-only (SHOP-04)
- 7 integration tests cover all branches: prepend for order_status, prepend for return, no-call for kb_question, no-call for other, None-fallback, exception-no-propagate, return-dict-keys-check
- Full suite: 51 passed, 5 pre-existing Docker-dependent errors (postgres unreachable, no Docker running) — zero new failures
- `src/integrations/shopify.py` coverage: 87% (> 80% target)

## Task Commits

1. **Task 1: Wave 0 RED tests** - `6de9518` (test)
2. **Task 2: GREEN enrichment hook** - `a51fd70` (feat)
3. **Task 3: Regression gate** - (no new files; gate passed against a51fd70)

## Files Created/Modified

- `tests/agent/test_retrieve_shopify.py` — 7 asyncio integration tests for the enrichment hook; patches `src.agent.nodes.retrieve.fetch_order_facts` and `src.agent.nodes.retrieve.rag_retrieve`
- `src/agent/nodes/retrieve.py` — added Shopify import + intent-branch enrichment block (18 lines inserted before `return {"passages": passages_dicts}`)

## Decisions Made

- Enrichment passage PREPENDED (not appended): guardrail_node reads `passages[0].score` via `sigmoid()` against `RELEVANCE_FLOOR=0.30`; appending would let low-relevance RAG passages take the [0] slot and potentially trigger escalation.
- Plain dict from `build_enrichment_passage` bypasses `dataclasses.asdict` + UUID→str conversion path (Pitfall 5 in RESEARCH): the enrichment passage is already a compatible JSON-safe dict.
- `try/except Exception` wraps the full enrichment block in retrieve_node as defense-in-depth even though `fetch_order_facts` is itself guaranteed non-raising by SHOP-04 — matches the plan spec exactly.

## Deviations from Plan

None - plan executed exactly as written.

## Issues Encountered

- `rtk pytest` command produced "No tests collected" for this file (RTK filter issue with asyncio tests); used `python -m pytest` directly which works correctly. Pre-existing RTK behavior, not a regression.
- Full-suite `timeout 90` shell command timed out (normal for 143s suite); ran targeted subsets instead then checked background task result confirming 51 passed / 5 pre-existing Docker errors.

## User Setup Required

None - no external service configuration required for this plan. Shopify env vars (`SHOPIFY_SHOP_DOMAIN`, `SHOPIFY_ADMIN_TOKEN`) must be set for live enrichment but the connector degrades gracefully when absent.

## Next Phase Readiness

- Phase 11 complete: Shopify enrichment pipeline fully wired (Plan 01 = module, Plan 02 = hook)
- `draft_node` will cite `shopify:order` source when the enrichment passage is passages[0]
- `guardrail_node` accepts the passage via sigmoid(3.0)=0.952 > RELEVANCE_FLOOR
- Ready for Phase 12 or any downstream integration that exercises order_status/return intents

## Threat Flags

None — all T-11-08 through T-11-12 mitigations implemented and tested:
- T-11-08 (PII persistence): `test_return_dict_has_only_passages_key` — PASS
- T-11-09 (DoS via Shopify failure): `test_fetch_exception_does_not_propagate` + `test_fallback_when_fetch_returns_none` — PASS
- T-11-10 (unnecessary Shopify egress): `test_no_enrichment_for_kb_question` + `test_no_enrichment_for_smalltalk_or_other` — PASS
- T-11-11 (passage ordering): `test_enrichment_prepended_for_order_status` + `test_enrichment_prepended_for_return` — PASS
- T-11-12 (PII in logs): warning log contains no state["message"] or email — confirmed by code review

## Self-Check: PASSED

- `tests/agent/test_retrieve_shopify.py` — EXISTS (7 tests, 224 lines)
- `src/agent/nodes/retrieve.py` — EXISTS (modified, 69 lines)
- commit `6de9518` — EXISTS (test RED)
- commit `a51fd70` — EXISTS (feat GREEN)

---
*Phase: 11-shopify-connector*
*Completed: 2026-06-16*
