---
phase: 09-email-telegram
plan: "04"
subsystem: channels
tags: [email, telegram, registry, lifespan, setWebhook, CHAN-07, CHAN-09]
dependency_graph:
  requires: [09-02, 09-03]
  provides: [EmailAdapter registered, TelegramAdapter registered, setWebhook lifespan]
  affects: [src/channels/registry.py, src/main.py]
tech_stack:
  added: []
  patterns: [guarded lifespan init, lazy bot construction, try/finally session close]
key_files:
  created:
    - tests/test_channels/test_registry_phase9.py
  modified:
    - src/channels/registry.py
    - src/main.py
decisions:
  - "register_defaults() uses local imports (inside function body) for EmailAdapter + TelegramAdapter — same pattern as WidgetAdapter to avoid circular import at module load"
  - "setWebhook guarded by if tg_token and tg_url — email-only and test deployments boot without Telegram env vars (T-09-15)"
  - "transient Telegram API error in setWebhook wrapped in try/except logging warning; does not crash startup — bot session always closed in finally (T-09-14)"
  - "token and secret never logged — only a generic warning on failure (T-09-14)"
metrics:
  duration_seconds: 4343
  completed_date: "2026-06-16"
  tasks_completed: 3
  files_changed: 3
---

# Phase 9 Plan 04: Registry Wiring + Telegram setWebhook Summary

**One-liner:** EmailAdapter and TelegramAdapter registered in `register_defaults()` with Telegram `set_webhook()` called at lifespan startup, guarded by env presence so email-only and test deployments boot cleanly.

## Tasks Completed

| Task | Name | Commit | Files |
|------|------|--------|-------|
| 1 | Wave 0 RED test — adapter registration | 370def7 | tests/test_channels/test_registry_phase9.py |
| 2 | Extend register_defaults + lifespan setWebhook | f06aab1 | src/channels/registry.py, src/main.py |
| 3 | Full-suite regression gate | — (no new files) | verified 60+ channel tests, 17 eval tests, 10 obs tests |

## What Was Built

### `src/channels/registry.py` — `register_defaults()` extended

Added two local imports (inside function body, same circular-import pattern as WidgetAdapter):
```python
from src.channels.email import EmailAdapter
register("email", EmailAdapter())

from src.channels.telegram import TelegramAdapter
register("telegram", TelegramAdapter())
```
Widget registration preserved — no regression.

### `src/main.py` — lifespan Telegram setWebhook

After `register_defaults()`, a guarded block:
```python
tg_token = os.environ.get("TELEGRAM_BOT_TOKEN")
tg_url = os.environ.get("TELEGRAM_WEBHOOK_URL")
tg_secret = os.environ.get("CHANNEL_TELEGRAM_SECRET")
if tg_token and tg_url:
    from aiogram import Bot
    _tg_bot = Bot(token=tg_token)
    try:
        await _tg_bot.set_webhook(url=tg_url, secret_token=tg_secret)
    except Exception:
        logger.warning("Telegram setWebhook failed — bot will not receive updates until resolved")
    finally:
        await _tg_bot.session.close()
```
Guard ensures email-only installs, CI tests, and deployments without Telegram config boot without errors.

## Deviations from Plan

None — plan executed exactly as written.

## Regression Gate Results

All non-Docker tests green after Phase 9 changes:

| Suite | Passed | Failed | Notes |
|-------|--------|--------|-------|
| tests/test_channels/ (non-Docker) | 60 | 0 | All Phase 9 tests pass |
| tests/test_channels/test_webhook_route.py | 5 | 0 | CHAN-05 403/404 intact |
| tests/test_channels/test_hmac.py | 4 | 0 | HMAC auth intact |
| tests/test_channels/test_router_verify_request.py | 5 | 0 | adapter dispatch intact |
| tests/eval/ | 17 | 0 | golden gate (test_golden_is_precomputed) green |
| tests/test_observability/ | 10 | 0 | OBS-01/02/03/04 intact |
| tests/agent/ (non-Docker) | 26 | 0 | agent nodes intact |

**Pre-existing Docker-dependent failures (not caused by this plan):**
- `tests/test_channels/test_threading.py` (3 tests) — require Postgres port 5432
- `tests/test_channels/test_widget_refactor.py` (2 tests) — require Redis port 6379
- `tests/test_router_admin_dashboard.py` / `test_router_admin_inbox.py` — require Postgres
- `tests/agent/test_decide.py::test_escalade` — requires Postgres
- `tests/rag/` (7 tests) — require Postgres

No new `@pytest.mark.skip` introduced. `git diff --stat` shows zero skip additions.

## Threat Mitigations Applied

| Threat ID | Mitigation |
|-----------|-----------|
| T-09-14 | Token/secret read from env, passed to `set_webhook`, never logged; bot session closed in `finally` |
| T-09-15 | `set_webhook` guarded by env presence + wrapped in `try/except` → warning logged, startup continues |
| T-09-16 | `secret_token` registered at `setWebhook` == `CHANNEL_TELEGRAM_SECRET` checked by Plan 03 `verify_request` — spoofing loop closed |

## Known Stubs

None — all three adapters (widget, email, telegram) are fully wired end-to-end.

## Self-Check: PASSED

- `src/channels/registry.py` modified — confirmed
- `src/main.py` modified — confirmed
- `tests/test_channels/test_registry_phase9.py` created — confirmed
- Commit 370def7 exists — RED test
- Commit f06aab1 exists — GREEN implementation
- CHAN-05 403/404 tests: 14 passed, 0 failed
- eval golden gate: 17 passed
