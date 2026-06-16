---
phase: 10-slack-whatsapp
plan: "04"
subsystem: channels
tags: [escalation, routing, registry, inbox, non-fatal, chan-13]
dependency_graph:
  requires: [10-01, 10-02, 10-03]
  provides: [escalation-reply-routing, registry-slack-whatsapp, get-conversation-origin]
  affects: [admin-inbox, channel-registry, channels-db]
tech_stack:
  added: []
  patterns:
    - "get_conversation_origin reverse lookup via SQLAlchemy select().where().limit(1)"
    - "Non-fatal dispatch pattern: try/except around send_reply; commit before dispatch"
    - "Local imports in register_defaults() for slack/whatsapp (circular-import avoidance)"
key_files:
  created:
    - tests/test_channels/test_escalation_dispatch.py
    - tests/test_channels/test_registry_phase10.py
  modified:
    - src/channels/_db.py
    - src/channels/registry.py
    - src/routers/admin_inbox.py
decisions:
  - "Non-fatal dispatch: commit human reply first, then try adapter.send_reply; failure only logs channel name (no PII), never raises — T-10-18"
  - "Reverse lookup uses select().where(conversation_id==X).limit(1) (not session.get PK) — FK not part of composite PK"
  - "Dispatch uses a second async_session_factory() context for the lookup — separate from the persisting session (already committed)"
  - "adapter=None from registry.get() is silently skipped (unknown/unregistered channel)"
metrics:
  duration: 48m
  completed: "2026-06-16T14:07:51Z"
  tasks_completed: 3
  files_modified: 5
---

# Phase 10 Plan 04: Escalation Reply Routing + Registry Wiring Summary

Closed the escalation loop (CHAN-13): `get_conversation_origin` reverse lookup on `channel_ids`, non-fatal inbox dispatch to origin adapter, slack + whatsapp registered in `register_defaults()`.

## Tasks Completed

| # | Name | Commit | Files |
|---|------|--------|-------|
| 1 | Wave 0 RED — escalation dispatch + registry tests | 8d00b8f | tests/test_channels/test_escalation_dispatch.py, tests/test_channels/test_registry_phase10.py |
| 2 | get_conversation_origin + register_defaults slack/whatsapp + inbox dispatch (GREEN) | ad7a596 | src/channels/_db.py, src/channels/registry.py, src/routers/admin_inbox.py |
| 3 | Full-suite regression gate | — | tests/ (no new files) |

## What Was Built

### `get_conversation_origin` (src/channels/_db.py)
Reverse lookup: `(session, conversation_id) → (channel, external_id) | None`. Uses `select(ChannelIdMapping).where(conversation_id == X).limit(1)` — no migration needed (FK column already exists). Returns `None` for widget/admin conversations with no mapping row.

### Non-fatal inbox dispatch (src/routers/admin_inbox.py)
After `await session.commit()` (reply durably persisted), opens a new session to call `get_conversation_origin`, fetches the adapter from the registry, and calls `adapter.send_reply(ext_id, body.content, [])` inside a `try/except Exception`. On failure: logs `channel_name` only (no PII), never raises. On no-origin: logs info and skips silently. Returns `{"status": "resolved"}` in all cases (T-10-18).

### Registry wiring (src/channels/registry.py)
`register_defaults()` now registers `SlackAdapter` and `WhatsAppAdapter` via local imports (same pattern as email/telegram, avoids circular imports at module load).

## Verification Results

- `test_escalation_dispatch.py`: 6 tests GREEN (reverse lookup, dispatch calls adapter, no-origin skip, RuntimeError non-fatal, unknown-channel skip)
- `test_registry_phase10.py`: 4 tests GREEN (slack registered, whatsapp registered, both together, existing adapters preserved)
- `test_registry_phase9.py`: 3 tests GREEN (no regression)
- Channel test suite (excluding pre-existing Docker failures): 97 passed

## Deviations from Plan

None — plan executed exactly as written. The `test_register_defaults_does_not_break_existing_adapters` test passed even in RED (widget/email/telegram were already registered), which is correct and expected.

## Known Stubs

None. All dispatch paths are fully wired.

## Threat Flags

None new — all mitigations from the plan's threat model were applied:
- T-10-17: conversation_id UUID lookup (IDOR-resistant)
- T-10-18: try/except non-fatal dispatch
- T-10-19: body.content and ext_id never logged
- T-10-20: require_admin_key on /admin router (existing)
- T-10-21: SQLAlchemy select() with bound parameter (no string interpolation)

## Self-Check: PASSED

- src/channels/_db.py: FOUND
- src/channels/registry.py: FOUND
- src/routers/admin_inbox.py: FOUND
- tests/test_channels/test_escalation_dispatch.py: FOUND
- tests/test_channels/test_registry_phase10.py: FOUND
- commit 8d00b8f (RED tests): FOUND
- commit ad7a596 (GREEN implementation): FOUND
