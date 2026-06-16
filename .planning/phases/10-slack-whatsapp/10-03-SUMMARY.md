---
phase: 10-slack-whatsapp
plan: "03"
subsystem: channels/whatsapp
tags: [whatsapp, cloudapi, wppconnect, hmac, factory, tdd]
dependency_graph:
  requires: [10-01, 07-01, 09-01]
  provides: [CHAN-11, CHAN-12]
  affects: [src/channels/whatsapp, docker-compose.yml, .env.example]
tech_stack:
  added: []
  patterns: [Protocol-factory, DB-backed-recipient-store, lazy-import-factory, compose-profiles]
key_files:
  created:
    - src/channels/whatsapp/__init__.py
    - src/channels/whatsapp/_backend.py
    - src/channels/whatsapp/cloudapi.py
    - src/channels/whatsapp/wppconnect.py
    - tests/test_channels/test_whatsapp_backends.py
    - tests/test_channels/test_whatsapp_adapter.py
  modified:
    - docker-compose.yml
    - .env.example
decisions:
  - "WhatsAppBackend as Protocol (not ABC) — consistent with codebase convention (base.py, _db.py)"
  - "make_backend() uses lazy imports inside factory — avoids ImportError when backend not configured at module load"
  - "Recipient phone stored via EmailReplyRecipient table (set_reply_recipient keyed by msg['id']) — same race-free DB-backed pattern as email.py"
  - "WPPConnectBackend logs WARNING on construction — operationally visible when operator opts in, no noise in default cloudapi mode"
  - "wppconnect compose service gated by profiles: [wppconnect] — default docker compose up never starts it"
  - "[Rule 3] slack-sdk==3.42.0 installed — declared in pyproject.toml since Plan 10-02 but not installed in env; pre-existing blocker fixed"
metrics:
  duration_seconds: 643
  completed_date: "2026-06-16"
  tasks_completed: 3
  files_changed: 8
---

# Phase 10 Plan 03: WhatsAppAdapter + Dual-Backend Factory Summary

**One-liner:** WhatsApp channel with env-driven CloudApi/WPPConnect factory (Protocol pattern), X-Hub-Signature-256 HMAC + hub.challenge verify, DB-backed recipient store for send_reply, wppconnect gated behind Docker Compose profile.

## What Was Built

### src/channels/whatsapp/ package

- **_backend.py** — `WhatsAppBackend` Protocol with `send_text(to, text)` — structural, no inheritance.
- **cloudapi.py** — `CloudApiBackend`: sends via Meta Graph API v19.0; reads `WHATSAPP_PHONE_NUMBER_ID` + `WHATSAPP_ACCESS_TOKEN` from env at init; `raise_for_status()` for loud failures.
- **wppconnect.py** — `WPPConnectBackend`: dev/demo only; `WARNING` on construction; reads `WPPCONNECT_BASE_URL/SESSION/TOKEN`; sends to `/api/{session}/send-message` endpoint (Assumption A3 from RESEARCH).
- **__init__.py** — `make_backend()` factory (lazy imports, cloudapi default) + `WhatsAppAdapter` (verify_challenge, verify_request, parse_message, send_reply).

### WhatsAppAdapter methods

| Method | Behavior |
|--------|----------|
| `verify_challenge` | GET hub.challenge: `hmac.compare_digest(token, WHATSAPP_VERIFY_TOKEN)` → returns challenge or 403 |
| `verify_request` | POST: delegates to `verify_webhook(request, channel="whatsapp")` → X-Hub-Signature-256 HMAC, 403 fail-closed |
| `parse_message` | Cloud API parse; `messages==[]` → DroppedMessage; `type!='text'` → DroppedMessage; stores phone via `set_reply_recipient` keyed by `msg['id']` |
| `send_reply` | Looks up phone via `get_reply_recipient(msg_id)` → `backend.send_text(to, text)` |

### docker-compose.yml

Added `wppconnect` service under `profiles: [wppconnect]` — starts only with `docker compose --profile wppconnect up`. Default stack unchanged.

### .env.example

Added Slack section (`CHANNEL_SLACK_SECRET`, `SLACK_BOT_TOKEN`) and WhatsApp section (`CHANNEL_WHATSAPP_SECRET`, `WHATSAPP_VERIFY_TOKEN`, `WHATSAPP_PHONE_NUMBER_ID`, `WHATSAPP_ACCESS_TOKEN`, `WHATSAPP_BACKEND=cloudapi` with comment, `WPPCONNECT_*` vars).

## Tests

| File | Tests | Status |
|------|-------|--------|
| test_whatsapp_backends.py | 4 | GREEN |
| test_whatsapp_adapter.py | 8 | GREEN |
| test_protocol.py | 6 | GREEN (no regression) |
| Full channels suite (excl. Docker-dependent) | 87 | GREEN |

## Deviations from Plan

### Auto-fixed Issues

**1. [Rule 3 - Blocking] slack-sdk not installed**
- **Found during:** Task 3 (running full channels test suite)
- **Issue:** `ModuleNotFoundError: No module named 'slack_sdk'` — declared in pyproject.toml since Plan 10-02 but not installed in the active Python environment
- **Fix:** `pip install slack-sdk==3.42.0`
- **Files modified:** none (pyproject.toml was already correct)
- **Impact:** Pre-existing blocker from Plan 10-02; tests that import `src.main` or `src.routers.channels` were ERRORing

**2. [Rule 2 - Missing] WhatsAppAdapter implemented in __init__.py during Task 2**
- **Found during:** Task 2 implementation
- **Rationale:** The `__init__.py` factory + adapter were planned as two separate tasks but implementing both together was the clean approach — the adapter depends on the factory and Protocol, which were being created in the same file. No behavior was skipped; all Task 3 criteria were verified and all tests passed.

## Known Stubs

None — all implemented paths are wired. WPPConnect endpoint (Assumption A3) is documented inline with a comment to verify against live swagger; this is an integration concern, not a stub that blocks the plan goal.

## Threat Flags

None beyond the plan's threat model — no new network endpoints, auth paths, or schema changes beyond what was planned.

## Self-Check

Files created:
- src/channels/whatsapp/__init__.py: EXISTS
- src/channels/whatsapp/_backend.py: EXISTS
- src/channels/whatsapp/cloudapi.py: EXISTS
- src/channels/whatsapp/wppconnect.py: EXISTS
- tests/test_channels/test_whatsapp_backends.py: EXISTS
- tests/test_channels/test_whatsapp_adapter.py: EXISTS

Commits:
- 878d9a5: test(10-03): Wave 0 RED
- 28faed4: feat(10-03): backends + factory
- a649121: feat(10-03): adapter + compose + .env.example

## Self-Check: PASSED
