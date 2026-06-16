---
phase: 09-email-telegram
plan: "03"
subsystem: channels
tags: [telegram, aiogram, webhook, adapter, CHAN-09]
dependency_graph:
  requires: [09-01]
  provides: [CHAN-09]
  affects: [src/channels/telegram.py, src/channels/registry.py]
tech_stack:
  added: [aiogram==3.26.0]
  patterns: [hmac.compare_digest timing-safe token auth, aiogram Update.model_validate with bot context, lazy Bot construction, NullPool-patchable async_session_factory]
key_files:
  created:
    - src/channels/telegram.py
    - tests/test_channels/test_telegram_adapter.py
  modified:
    - pyproject.toml
    - .env.example
decisions:
  - "Lazy Bot construction (_bot=None, property creates on first use) — import safe without TELEGRAM_BOT_TOKEN at module load"
  - "hmac.compare_digest on header token (not body HMAC) — auth scheme distinct from email HMAC, validates adapter-driven auth pattern from 09-01"
  - "Update.model_validate with context={bot: self.bot} — aiogram v3 requirement (Pitfall 2), TypeError without it"
  - "DroppedMessage on no message/edited_message OR message with text=None — non-text updates silently accepted (HTTP 200, no retry storm)"
  - "aiogram==3.26.0 pinned formally in pyproject.toml — was installed but undeclared"
metrics:
  duration_seconds: 451
  completed_date: "2026-06-16"
  tasks_completed: 3
  files_modified: 4
---

# Phase 09 Plan 03: TelegramAdapter (CHAN-09) Summary

**One-liner:** Telegram webhook adapter with timing-safe header-token auth via hmac.compare_digest and aiogram v3 Update parsing, replying to same chat_id.

## What Was Built

`TelegramAdapter` — a concrete `ChannelAdapter` satisfying the Phase 7 Protocol structurally (no inheritance). Inbound Telegram updates hit `POST /channels/telegram/webhook` (Phase 9-01 router). Auth uses `hmac.compare_digest` of `X-Telegram-Bot-Api-Secret-Token` header vs `CHANNEL_TELEGRAM_SECRET` — a header-token scheme distinct from the email HMAC, validating that the adapter-driven `verify_request` pattern (09-01 decision) works for multiple auth styles.

The adapter:
- Verifies the secret token (3 cases: wrong, missing header, unset env → 403)
- Parses the aiogram `Update` via `Update.model_validate(..., context={"bot": bot})` — the `context` parameter is required by aiogram v3
- Raises `DroppedMessage` on non-text updates (no message, no text field)
- Resolves chat_id → conversation_id via `channel_ids` table (`get_or_create_conversation`)
- Replies via `Bot.send_message(chat_id=int(external_id), text=text)`

## Tasks Completed

| Task | Name | Commit | Files |
|------|------|--------|-------|
| 1 | RED tests TelegramAdapter | 1bb36eb | tests/test_channels/test_telegram_adapter.py |
| 2 | Implement TelegramAdapter | bd70b96 | src/channels/telegram.py, pyproject.toml, tests/test_channels/test_telegram_adapter.py |
| 3 | Document Telegram env vars | 990a9d0 | .env.example |

## Decisions Made

1. **Lazy Bot construction** — `self._bot: Bot | None = None`; `@property bot` constructs on first access. Allows module import and test instantiation without `TELEGRAM_BOT_TOKEN` set. Tests replace `adapter._bot` with a `MagicMock` after construction.

2. **hmac.compare_digest on string header** — Distinct from email HMAC (which signs timestamp+token body fields). Telegram uses a simple pre-shared secret compared timing-safely. Both prove the adapter-driven auth pattern supports different schemes.

3. **`context={"bot": self.bot}` mandatory** — aiogram v3 `Update.model_validate` raises `TypeError` without this context. Documented in RESEARCH Pitfall 2.

4. **`DroppedMessage` for non-text updates** — Channel posts, inline queries, stickers, photos etc. raise `DroppedMessage` → router returns 200. Prevents retry storms (providers retry non-200) per CHAN-08/DroppedMessage contract in base.py.

5. **aiogram==3.26.0 pinned** — Was installed but absent from `pyproject.toml`. Added cleanly after `aiosmtplib==5.1.1` (09-02 addition), no clobber.

## Deviations from Plan

### Auto-fixed Issues

**1. [Rule 1 - Bug] Fixed test_missing_secret_403 using wrong adapter instance**
- **Found during:** Task 2 (GREEN phase — test failed with AttributeError)
- **Issue:** Test created local `a = TelegramAdapter()` but called `await adapter.verify_request(req)` (fixture adapter, which still had SECRET set)
- **Fix:** Changed to `await a.verify_request(req)` — uses the local unpatched instance
- **Files modified:** tests/test_channels/test_telegram_adapter.py
- **Commit:** bd70b96

## Known Stubs

None — `TelegramAdapter` is fully wired. `send_reply` calls `Bot.send_message` directly; citations parameter is accepted per Protocol but unused in v0 plain-text Telegram (no rich formatting in scope). This is intentional and documented in the docstring.

## Threat Flags

None — all T-09-10/11/12/13 mitigations implemented as planned:
- T-09-10: `hmac.compare_digest` in `verify_request`, 3 403 cases tested
- T-09-11: `DroppedMessage` on no-text/no-message updates
- T-09-12: No PII in logs, `TELEGRAM_BOT_TOKEN` not in HTTPException detail
- T-09-13: `verify_request` called before `Update.model_validate`; aiogram Pydantic validates structure

## Self-Check: PASSED
