---
phase: 11-shopify-connector
plan: "01"
subsystem: integrations
tags: [shopify, rag, pii, security, graphql, httpx]
dependency_graph:
  requires: [src/config.py, src/agent/state.py]
  provides: [src/integrations/shopify.py]
  affects: [src/agent/nodes/retrieve.py]
tech_stack:
  added: []
  patterns: [httpx-graphql-post, pydantic-secretstr, pytest-httpx-mock, tdd-red-green]
key_files:
  created:
    - tests/test_shopify.py
    - src/integrations/__init__.py
    - src/integrations/shopify.py
  modified:
    - src/config.py
decisions:
  - "Raw httpx GraphQL (not shopify_python_api) — library unnecessary for read-only single-integration; httpx already in project"
  - "Combined name+email GraphQL variable filter (not query interpolation) — anti-IDOR + anti-injection in one pattern"
  - "score=3.0 (logit) for enrichment passage — sigmoid(3.0)=0.952 > RELEVANCE_FLOOR=0.30, passage always passes guardrail"
  - "Enrichment passage appended as plain dict after RAG loop — skips UUID conversion path (Pitfall 5 RESEARCH)"
  - "SecretStr for SHOPIFY_ADMIN_TOKEN — never in repr/logs; accessed only via .get_secret_value() in header"
metrics:
  duration_minutes: 6
  completed_date: "2026-06-16"
  tasks_completed: 3
  files_changed: 4
---

# Phase 11 Plan 01: Shopify Connector — Summary

**One-liner:** Read-only Shopify connector via httpx GraphQL with combined name+email anti-IDOR filter, PII-safe fact extraction, and RAG-compatible enrichment passage (score=3.0).

## What Was Built

`src/integrations/shopify.py` — self-contained Shopify connector module delivering SHOP-01..04:

- `extract_order_identifiers(message)` — regex extraction of order# (digits-only) and email from customer message before any API call
- `fetch_order_facts(message)` — async GraphQL call via httpx with combined `name:#XXXX email:YYY` filter in `$query_str` variable (anti-IDOR, anti-injection), returns PII-free facts dict or None on any failure, never raises
- `_extract_pii_safe_facts(node)` — reads ONLY the allowlisted safe fields from the Shopify response node; never reads `email`, `customer`, `billingAddress`, `shippingAddress`, or `phone`
- `_compute_return_eligible(processed_at, window, refundable)` — computes eligibility from `processedAt` + `SHOPIFY_RETURN_WINDOW_DAYS` + `refundable`
- `build_enrichment_passage(facts)` — builds 10-key RAG-compatible passage dict with `score=3.0`, `document_id="shopify"`, `id="shopify:order"`
- `ORDERS_QUERY` — GraphQL document requesting zero PII fields

`src/config.py` — five new optional SHOPIFY_* settings (disabled by default, no startup failure when absent).

`tests/test_shopify.py` — 14 HTTPXMock unit tests covering all SHOP-01..04 requirements.

## Commits

| Task | Commit | Description |
|------|--------|-------------|
| 1 (RED) | 8a9e927 | test(11-01): Wave 0 RED — 14 failing tests for Shopify connector |
| 2 | c021815 | feat(11-01): add SHOPIFY_* settings to config.py |
| 3 (GREEN) | a79756a | feat(11-01): implement Shopify connector |

## Test Results

```
14 passed in tests/test_shopify.py
6 passed in tests/test_config.py
20 passed total
```

## Deviations from Plan

None — plan executed exactly as written.

The 14 tests (2 more than the plan's "12+" minimum) cover all named tests from the plan's acceptance criteria plus both IDOR variants (test_orders_query_uses_combined_name_email_filter and test_email_mismatch_returns_none).

## Security Verification

| Threat | Status |
|--------|--------|
| T-11-01 IDOR | Mitigated — combined name+email filter in $query_str variable; test_email_mismatch_returns_none passes |
| T-11-02 PII persistence | Mitigated — AST-verified no PII reads in _extract_pii_safe_facts; test_no_pii_in_facts_dict + test_no_pii_in_passage_text pass |
| T-11-03 PII in logs | Mitigated — SecretStr for token; only order_number in log args (email never logged) |
| T-11-04 PII in OTel spans | Mitigated — module sets zero span attributes |
| T-11-05 GraphQL injection | Mitigated — order# is digits-only (regex); email regex-validated; both in GraphQL variables, not document |
| T-11-06 DoS/timeout | Mitigated — 5s timeout; all exceptions caught → None; test_timeout/http_error/graphql_error pass |

## Known Stubs

None — all functions fully implemented and wired. Plan 02 will add the retrieve_node enrichment hook.

## Threat Flags

None — no new network endpoints or auth paths introduced beyond the planned Shopify egress.

## Self-Check: PASSED
