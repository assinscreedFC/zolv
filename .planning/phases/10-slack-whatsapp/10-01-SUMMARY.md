---
phase: 10-slack-whatsapp
plan: "01"
subsystem: channels
tags: [arq, async-dispatch, slack, whatsapp, webhook, channels]
dependency_graph:
  requires: [09-04-SUMMARY.md]
  provides: [channel_agent_job, ASYNC_CHANNELS, GET-challenge-route, _build_async_adapter]
  affects: [src/worker.py, src/routers/channels.py]
tech_stack:
  added: [slack_sdk==3.42.0]
  patterns: [Arq pool singleton, async-channel enqueue branch, duck-typed GET challenge route]
key_files:
  created:
    - tests/test_worker_channel_job.py
    - tests/test_channels/test_router_async_dispatch.py
  modified:
    - pyproject.toml
    - src/worker.py
    - src/routers/channels.py
decisions:
  - "_build_async_adapter uses direct imports (not registry.get) — worker process never runs FastAPI lifespan so registry is always empty there (Pitfall 7)"
  - "ASYNC_CHANNELS frozenset in router — explicit channel name set is simpler and more auditable than duck-typing is_async attribute on adapters"
  - "_get_or_create_pool singleton in channels.py mirrors llm_judge.py pattern — one pool per process, not per request"
  - "channel_agent_job import run_agent locally inside job — consistent with other jobs (ingest_upload_job, ingest_crawl_job)"
  - "GET /{name}/webhook duck-typed via hasattr(adapter, 'verify_challenge') — extensible without hardcoding channel names"
metrics:
  duration_minutes: 8
  completed_date: "2026-06-16"
  tasks_completed: 3
  files_changed: 5
---

# Phase 10 Plan 01: Async-Dispatch Foundation Summary

Async-dispatch foundation for Slack and WhatsApp: `slack_sdk==3.42.0` declared, `channel_agent_job` Arq job with direct adapter construction (`_build_async_adapter`), router async-dispatch branch (enqueue + 200 "accepted" for slack/whatsapp, inline path preserved for email/telegram), GET challenge route for WhatsApp hub.challenge.

## Tasks Completed

| Task | Name | Commit | Key Files |
|------|------|--------|-----------|
| 1 | Wave 0 RED — worker job + router async-dispatch tests | `52a7772` | tests/test_worker_channel_job.py, tests/test_channels/test_router_async_dispatch.py |
| 2 | Declare slack_sdk + add channel_agent_job to worker | `83f00c8` | pyproject.toml, src/worker.py |
| 3 | Router async-dispatch branch + GET challenge route + pool singleton | `35d3840` | src/routers/channels.py |

## What Was Built

**`src/worker.py`**
- `_build_async_adapter(channel: str)` — constructs SlackAdapter or WhatsAppAdapter directly via local imports (never via registry — Pitfall 7 guard)
- `channel_agent_job(ctx, channel, external_id, conversation_id, text)` — Arq job that runs the agent with a scoped DB session and posts the reply via `_build_async_adapter`
- `channel_agent_job` registered in `WorkerSettings.functions` (Pitfall 6 guard)

**`src/routers/channels.py`**
- `ASYNC_CHANNELS: frozenset[str] = frozenset({"slack", "whatsapp"})` — explicit async channel set
- `_arq_pool_singleton` + `_get_or_create_pool()` — lazy Arq pool singleton (mirrors `llm_judge.py`)
- POST handler async branch: if `name in ASYNC_CHANNELS` → enqueue `channel_agent_job` → return `{"status": "accepted"}` (never runs agent inline)
- POST handler sync path unchanged for email/telegram (Phase 9 regression guard)
- `GET /{name}/webhook` — delegates to `adapter.verify_challenge(request)` or raises 404 if adapter lacks the method

**`pyproject.toml`**
- `slack_sdk==3.42.0` added to `[project.dependencies]`

## Decisions Made

1. **`_build_async_adapter` direct imports** — the Arq worker process starts via `arq src.worker.WorkerSettings`, not via `main.py`. The FastAPI lifespan (`register_defaults()`) never executes in the worker process, so `registry.get()` always returns `None`. Direct imports in `_build_async_adapter` are the correct pattern (Pitfall 7, 10-RESEARCH.md).

2. **`ASYNC_CHANNELS` frozenset** — explicit name-based set is more auditable and harder to misuse than an `is_async` adapter attribute. Adding a new async channel requires one-line change in one place.

3. **Pool singleton in router** — mirrors `src/eval/llm_judge.py`'s `_arq_pool_singleton` pattern exactly. Creating a pool per request is expensive and violates Pitfall 5.

4. **`run_agent` imported locally in job** — consistent with `ingest_upload_job` and `ingest_crawl_job` in the same file, avoids module-level import side effects.

5. **GET route duck-typed via `hasattr`** — no Protocol change needed; only adapters with `verify_challenge` answer. Returns 404 otherwise (correct semantics: the route does not exist for those channels).

## Deviations from Plan

None — plan executed exactly as written.

## Known Stubs

- `_build_async_adapter` returns `None` for unknown channels (non-slack/non-whatsapp). This is intentional — the function will only be called for channels in `ASYNC_CHANNELS`, which is currently `{"slack", "whatsapp"}`. No stub risk.
- `SlackAdapter` and `WhatsAppAdapter` imports in `_build_async_adapter` will raise `ImportError` until Plans 02 and 03 create those modules. This is expected — the worker job is not invoked until those adapters exist.

## Threat Flags

None — all surfaces were in the plan's threat model (T-10-01 through T-10-05).

## Self-Check: PASSED

- `tests/test_worker_channel_job.py` — exists, 2 tests pass GREEN
- `tests/test_channels/test_router_async_dispatch.py` — exists, 4 tests pass GREEN (3 new + 1 that was already green)
- `pyproject.toml` contains `slack_sdk==3.42.0`
- `src/worker.py` contains `channel_agent_job` in `WorkerSettings.functions`
- `src/routers/channels.py` contains `ASYNC_CHANNELS`, `channel_agent_job` enqueue, GET route
- Commits `52a7772`, `83f00c8`, `35d3840` verified in git log
- CHAN-05 403 regression: all 10 tests in `test_webhook_route.py` + `test_router_verify_request.py` still GREEN
- Pre-existing Docker-dependent failures (`test_threading.py`, `test_registry_phase9.py`, `test_widget_refactor.py`) are NOT caused by this plan
