---
phase: 09-email-telegram
plan: "01"
subsystem: channels-router
tags: [channels, adapter, dispatch, security, tdd]
dependency_graph:
  requires: [07-02, 07-04]
  provides: [09-02, 09-03]
  affects: [channels-router, channels-base, conftest]
tech_stack:
  added: []
  patterns:
    - adapter-driven auth dispatch (verify_request per channel)
    - DroppedMessage sentinel for loop prevention
    - module-level import for conftest NullPool patchability
key_files:
  created:
    - tests/test_channels/test_router_verify_request.py
  modified:
    - src/channels/base.py
    - src/routers/channels.py
    - tests/conftest.py
    - tests/test_channels/test_hmac.py
    - tests/test_channels/test_webhook_route.py
decisions:
  - "DroppedMessage sentinel in base.py keeps adapters single-import for loop prevention"
  - "run_agent imported at module level in channels.py — monkeypatch target for tests"
  - "async_session_factory at module level in channels.py — NullPool conftest patch applies"
  - "noop_channels_run_agent autouse fixture prevents RuntimeError checkpointer-not-initialized"
  - "test_hmac.py + test_webhook_route.py DummyAdapters updated to call verify_webhook in verify_request"
metrics:
  duration_min: 17
  completed_date: "2026-06-16"
  tasks_completed: 2
  files_changed: 5
---

# Phase 9 Plan 01: Adapter-Driven Dispatch Refactor Summary

Router refactored from hardcoded `verify_webhook()` to per-adapter `verify_request()` dispatch, with `DroppedMessage` sentinel and full `parse_message → run_agent → send_reply` chain.

## What Was Built

**`src/channels/base.py`** — Added `DroppedMessage` sentinel exception. Adapters raise it from `parse_message` to signal loop-prevention drops (CHAN-08). Router catches it and returns HTTP 200 (never 4xx — providers retry on non-200, causing loop storms).

**`src/routers/channels.py`** — Complete rewrite. Old skeleton hardcoded `verify_webhook()` and returned `{"status": "accepted"}` with no agent invocation. New router:
1. Registry lookup → 404 if unknown (unchanged ordering, CHAN-05 preserved)
2. `await adapter.verify_request(request)` — each adapter owns its auth scheme
3. `await adapter.parse_message(request)` with `DroppedMessage` catch → 200 dropped
4. `async with async_session_factory() as session: result = await run_agent(...)`
5. `await adapter.send_reply(...)` → 200 ok

**`tests/conftest.py`** — Extended `override_limiter_memory` with NullPool patch for `src.routers.channels.async_session_factory`. Added `noop_channels_run_agent` autouse fixture that replaces `run_agent` in channels router with a no-op (prevents `RuntimeError: Checkpointer not initialized` in all channel tests).

**`tests/test_channels/test_router_verify_request.py`** — New Wave 0 test file with 5 test cases covering: forged HMAC → 403, missing HMAC → 403, unknown channel → 404, valid dispatch → 200 ok (run_agent called, send_reply called), DroppedMessage → 200 dropped (run_agent not called).

**`tests/test_channels/test_hmac.py` + `test_webhook_route.py`** — Updated `_DummyAdapter.verify_request` to delegate to `verify_webhook()`. Before the refactor, the router itself called `verify_webhook()` so adapters could return `True`. After refactor, the adapter must call it. Also updated `test_webhook_route.py` expected status from `"accepted"` to `"ok"`.

## Deviations from Plan

### Auto-fixed Issues

**1. [Rule 1 - Bug] Updated existing DummyAdapters in test_hmac.py and test_webhook_route.py**
- **Found during:** Task 2 verification
- **Issue:** `_DummyAdapter.verify_request` returned `True` unconditionally. Before refactor, the router called `verify_webhook()` directly so forged signatures were caught. After refactor, router delegates to adapter — adapters returning `True` bypassed HMAC entirely.
- **Fix:** Updated `verify_request` in both adapters to call `await verify_webhook(request, channel=self._channel)`. Made `_DummyAdapter` in `test_hmac.py` accept a `channel` parameter for the multi-channel `nosecretchan` test.
- **Files modified:** `tests/test_channels/test_hmac.py`, `tests/test_channels/test_webhook_route.py`
- **Commit:** bb1bb45

**2. [Rule 2 - Missing critical functionality] Added noop_channels_run_agent autouse fixture to conftest**
- **Found during:** Task 2 verification
- **Issue:** All channel tests that proceeded past `verify_request` hit `run_agent` which called `get_checkpointer()` → `RuntimeError: Checkpointer not initialized`. LangGraph checkpointer requires a real Postgres connection unavailable outside Docker.
- **Fix:** Added `noop_channels_run_agent` autouse fixture that patches `src.routers.channels.run_agent` with a no-op returning `{"draft": "noop-draft", "citations": []}`. Mirrors the existing `noop_maybe_enqueue_judge` pattern.
- **Files modified:** `tests/conftest.py`
- **Commit:** bb1bb45

## Test Results

- **New tests:** 5 passing (test_router_verify_request.py)
- **Existing channels tests:** 24 passing (excluding 5 pre-existing Docker-dependent failures in test_threading.py and test_widget_refactor.py — confirmed identical failure before and after this plan)
- **CHAN-05 regression:** Preserved — forged/missing HMAC → 403 via `_HmacAdapter` calling `verify_webhook()`; unknown channel → 404 before auth

## Known Stubs

None — the full chain (parse_message → run_agent → send_reply) is wired. The `noop_channels_run_agent` fixture is test infrastructure only, not a production stub.

## Threat Surface Scan

No new network endpoints, auth paths, or schema changes introduced beyond those in the plan's `<threat_model>`. Existing `POST /channels/{name}/webhook` endpoint — same surface, refactored internals only.

## Self-Check

Files created/modified:
- `tests/test_channels/test_router_verify_request.py` — FOUND
- `src/channels/base.py` — FOUND (DroppedMessage added)
- `src/routers/channels.py` — FOUND (refactored)
- `tests/conftest.py` — FOUND (extended)
- `tests/test_channels/test_hmac.py` — FOUND (updated)
- `tests/test_channels/test_webhook_route.py` — FOUND (updated)

Commits:
- `baf73a2` — test(09-01): Wave 0 RED
- `bb1bb45` — feat(09-01): adapter-driven dispatch

## Self-Check: PASSED
