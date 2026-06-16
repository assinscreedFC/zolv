---
phase: 09-email-telegram
plan: "02"
subsystem: channels/email
tags: [email, mailgun, smtp, aiosmtplib, loop-prevention, threading, CHAN-07, CHAN-08]
dependency_graph:
  requires:
    - 09-01 (adapter-driven dispatch, DroppedMessage sentinel, ChannelAdapter Protocol)
    - 07-02 (channel_ids table, get_or_create_conversation)
    - 07-03 (_db.py helpers, ChannelIdMapping model)
  provides:
    - EmailAdapter (verify_request Mailgun HMAC, parse_message + loop drop + persist sender, send_reply threading + recipient lookup)
    - email_reply_recipients table (Alembic migration 0007)
    - set_reply_recipient / get_reply_recipient DB helpers
  affects:
    - src/channels/_db.py (new helpers added)
    - src/models/__init__.py (EmailReplyRecipient registered)
    - alembic head (0006 → 0007)
tech_stack:
  added:
    - aiosmtplib==5.1.1 (async SMTP send)
  patterns:
    - Mailgun timestamp+token HMAC-SHA256 (NOT raw-body HMAC)
    - Thread anchor = In-Reply-To if present else Message-ID (single key for channel_ids + recipient store + outbound headers)
    - DB-backed recipient store (EmailReplyRecipient, race-free, last-write-wins per anchor)
    - DroppedMessage sentinel → router HTTP 200 (CHAN-08 loop prevention)
key_files:
  created:
    - src/channels/email.py
    - src/models/email_recipient.py
    - alembic/versions/0007_email_reply_recipients.py
    - tests/test_channels/test_email_adapter.py
    - tests/test_channels/test_email_loop_prevention.py
  modified:
    - src/channels/_db.py (added set_reply_recipient, get_reply_recipient)
    - src/models/__init__.py (registered EmailReplyRecipient)
    - pyproject.toml (aiosmtplib==5.1.1)
    - .env.example (email env vars section)
decisions:
  - "Mailgun timestamp+token HMAC: verify_request implements its own HMAC-SHA256 over f'{timestamp}{token}' — verify_webhook() (raw-body HMAC) is incompatible and NOT reused"
  - "Thread anchor = In-Reply-To if present else Message-ID — single deterministic key for channel_ids threading, recipient store, and In-Reply-To/References outbound headers"
  - "DB-backed recipient store (EmailReplyRecipient table, anchor PK) instead of in-process dict — race-free under concurrent inbound emails, survives process restarts"
  - "external_id == anchor on both parse_message and send_reply — round-trip key match guaranteed even on follow-up replies where anchor != current Message-ID"
  - "send_reply raises RuntimeError (never sends to empty To) if no recipient persisted — fail-closed"
metrics:
  duration: ~30 min
  completed_date: "2026-06-16"
  tasks_completed: 4
  files_created: 5
  files_modified: 4
---

# Phase 9 Plan 02: Email Adapter (CHAN-07 + CHAN-08) Summary

**One-liner:** Mailgun inbound EmailAdapter with timestamp+token HMAC auth, 6-condition loop prevention (DroppedMessage pre-agent), thread-anchor-keyed DB recipient store (EmailReplyRecipient migration 0007), and aiosmtplib send_reply with In-Reply-To + References threading.

## Tasks Completed

| Task | Name | Commit | Key Files |
|------|------|--------|-----------|
| 1 | RED tests — loop prevention, Mailgun auth, anchor round-trip | 96b1833 | test_email_adapter.py, test_email_loop_prevention.py |
| 2a | EmailAdapter verify_request + parse_message + DB store + model + migration | ab28466 | email.py, _db.py, email_recipient.py, 0007_email_reply_recipients.py |
| 2b | send_reply — recipient lookup + aiosmtplib threading (included in 2a commit) | ab28466 | src/channels/email.py |
| 3 | Document email env vars in .env.example | 91854e3 | .env.example |

## What Was Built

### EmailAdapter (`src/channels/email.py`)

**`verify_request`**: Mailgun inbound HMAC-SHA256 over `timestamp+token` (NOT raw body). Secret from `CHANNEL_EMAIL_SECRET` env var. Missing secret or bad digest → `HTTPException(403)`. Uses `hmac.compare_digest` for timing safety (T-09-05).

**`parse_message`**: Drops loops before any DB/agent call via `_should_drop()` (CHAN-08, 6 conditions: Auto-Submitted, Precedence, X-Auto-Response-Suppress, noreply/bounce pattern, empty Return-Path, multipart/report). Resolves thread anchor (`_resolve_anchor`: In-Reply-To if set, else Message-ID). Sets `external_id = anchor`. Persists inbound sender via `set_reply_recipient(anchor, from_addr)` in the same session as `get_or_create_conversation` — atomic, race-free.

**`send_reply`**: Looks up `get_reply_recipient(external_id)` where `external_id == anchor` — round-trips correctly even on follow-up replies. Builds `EmailMessage` with `In-Reply-To = external_id`, `References = external_id`, `To = recipient`. Sends via `aiosmtplib.send` with `use_tls=(port==465)` / `start_tls=(port==587)`.

### DB Recipient Store (`src/channels/_db.py`)

`set_reply_recipient(session, anchor, address)` — upsert by anchor PK, `session.flush()` within caller's transaction.
`get_reply_recipient(session, anchor)` — `session.get(EmailReplyRecipient, anchor)`, returns `str | None`.

### EmailReplyRecipient Model + Migration 0007

`src/models/email_recipient.py`: `anchor` (TEXT PK), `recipient` (TEXT NOT NULL), `created_at` (timestamptz). Registered in `src/models/__init__.py`.

`alembic/versions/0007_email_reply_recipients.py`: `down_revision='0006'`, 100% typed API (no `op.execute`), `upgrade()`/`downgrade()` pair.

## Verification

- 25 email tests pass (15 loop prevention + 10 adapter)
- All pre-existing channel tests pass (5 failures are Docker-dependent: Postgres threading tests + Redis widget tests — pre-existing, unrelated)
- Migration metadata checks pass
- All acceptance criteria verified via grep

## Deviations from Plan

### Auto-fix Issues

None — plan executed as written.

### Notes

- Task 2b (send_reply) was implemented in the same file/commit as Task 2a — the plan described it as a separate task but the implementation was complete in one pass. Commit ab28466 covers both.
- The conftest `override_limiter_memory` fixture does not patch `src.channels.email.async_session_factory` — unnecessary because all email tests mock `get_or_create_conversation`, `set_reply_recipient`, and `get_reply_recipient` directly via monkeypatch, so the session factory is never invoked in tests. (Rule 2: not missing critical functionality — the mocking approach is correct for unit tests.)

## Known Stubs

None — EmailAdapter is fully wired: verify_request → parse_message → DB recipient persist → send_reply → DB recipient lookup → aiosmtplib.send. No placeholder data flows to the UI.

## Threat Flags

None — no new network endpoints or auth paths beyond what is specified in the plan's threat model (T-09-05 through T-09-10). The `POST /channels/email/webhook` route was registered in Plan 09-01 (channels router). All STRIDE mitigations implemented as specified.

## Self-Check: PASSED

Files exist:
- src/channels/email.py — FOUND
- src/models/email_recipient.py — FOUND
- alembic/versions/0007_email_reply_recipients.py — FOUND
- tests/test_channels/test_email_adapter.py — FOUND
- tests/test_channels/test_email_loop_prevention.py — FOUND

Commits exist:
- 96b1833 — FOUND (RED tests)
- ab28466 — FOUND (EmailAdapter + migration)
- 91854e3 — FOUND (.env.example)
