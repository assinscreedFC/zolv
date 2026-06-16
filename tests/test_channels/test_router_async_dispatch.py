"""Tests CHAN-10/11 — Router async-dispatch branch + GET challenge route.

Wave 0 RED: tests written BEFORE implementation.

Guards:
  - Async channels (slack, whatsapp) enqueue to Arq and return 200 {"status": "accepted"}
    WITHOUT running run_agent inline.
  - Sync channels (email, telegram) still run inline and return {"status": "ok"}.
  - GET /channels/{name}/webhook delegates to adapter.verify_challenge() or 404s.
"""
from __future__ import annotations

import uuid
from typing import Any
from unittest.mock import AsyncMock, MagicMock

import pytest

import src.routers.channels as channels_mod
from src.channels import registry as _registry
from src.channels.base import NormalizedMessage
from src.channels.slack import SlackChallenge


# ---------------------------------------------------------------------------
# Fake adapters
# ---------------------------------------------------------------------------


class _FakeAsyncAdapter:
    """Fake adapter for async channels (slack / whatsapp)."""

    async def verify_request(self, request: Any) -> bool:
        return True

    async def parse_message(self, request: Any) -> NormalizedMessage:
        return NormalizedMessage(
            conversation_id=uuid.uuid4(),
            external_id="C1234567:1700000000.123456",
            channel="slack",
            text="hi",
            sender_ref="U1",
        )

    async def send_reply(self, external_id: str, text: str, citations: list[dict]) -> None:
        return None


class _FakeSyncAdapter:
    """Fake adapter for sync channels (email / telegram). No enqueue."""

    async def verify_request(self, request: Any) -> bool:
        return True

    async def parse_message(self, request: Any) -> NormalizedMessage:
        return NormalizedMessage(
            conversation_id=uuid.uuid4(),
            external_id="msg-001",
            channel="email",
            text="hello from email",
            sender_ref="user@example.com",
        )

    async def send_reply(self, external_id: str, text: str, citations: list[dict]) -> None:
        return None


class _FakeChallengeAdapter:
    """Fake adapter that implements verify_challenge (WhatsApp-style)."""

    async def verify_request(self, request: Any) -> bool:
        return True

    async def parse_message(self, request: Any) -> NormalizedMessage:
        raise NotImplementedError

    async def send_reply(self, external_id: str, text: str, citations: list[dict]) -> None:
        return None

    async def verify_challenge(self, request: Any) -> str:
        return "CHAL123"


# ---------------------------------------------------------------------------
# Test 1: async channel enqueues and returns "accepted"
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_slack_webhook_enqueues_and_returns_accepted(
    async_client,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """POST /channels/slack/webhook → enqueues channel_agent_job, returns 200 'accepted'.

    Assert that:
    - Response status is 200.
    - Response body is {"status": "accepted"}.
    - pool.enqueue_job was awaited with "channel_agent_job" as first positional arg.
    - run_agent was NOT awaited inline (noop_channels_run_agent fixture guards this,
      but we also assert the pool was used instead).
    """
    # Register fake slack adapter
    monkeypatch.setitem(_registry._registry, "slack", _FakeAsyncAdapter())

    # Mock the Arq pool
    mock_pool = MagicMock()
    mock_pool.enqueue_job = AsyncMock(return_value=None)
    monkeypatch.setattr(channels_mod, "_get_or_create_pool", AsyncMock(return_value=mock_pool))

    resp = await async_client.post(
        "/channels/slack/webhook",
        content=b'{"type":"event_callback","event":{"type":"message","text":"hi"}}',
        headers={"Content-Type": "application/json"},
    )

    assert resp.status_code == 200
    assert resp.json().get("status") == "accepted"

    # pool.enqueue_job must have been called with "channel_agent_job"
    mock_pool.enqueue_job.assert_awaited_once()
    call_args = mock_pool.enqueue_job.call_args
    assert call_args.args[0] == "channel_agent_job" or call_args.kwargs.get("function") == "channel_agent_job", (
        f"enqueue_job was not called with 'channel_agent_job' as first arg. "
        f"Got: args={call_args.args}, kwargs={call_args.kwargs}"
    )


# ---------------------------------------------------------------------------
# Test 2: sync channel still runs inline
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_email_webhook_still_runs_inline(
    async_client,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """POST /channels/email/webhook → runs inline, returns 200 {"status": "ok"}.

    Phase 9 regression guard: email and telegram must NOT be affected by the
    async-dispatch branch introduced for slack/whatsapp.
    """
    # Register fake email adapter (sync channel)
    monkeypatch.setitem(_registry._registry, "email", _FakeSyncAdapter())

    resp = await async_client.post(
        "/channels/email/webhook",
        content=b'{"text": "hello from email"}',
        headers={"Content-Type": "application/json"},
    )

    assert resp.status_code == 200
    assert resp.json().get("status") == "ok", (
        f"Email (sync channel) should return 'ok' inline. Got: {resp.json()}"
    )


# ---------------------------------------------------------------------------
# Test 3: GET challenge route delegates to verify_challenge
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_get_challenge_route_delegates_to_adapter(
    async_client,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """GET /channels/whatsapp/webhook → delegates to adapter.verify_challenge() → 200 plain text."""
    monkeypatch.setitem(_registry._registry, "whatsapp", _FakeChallengeAdapter())

    resp = await async_client.get(
        "/channels/whatsapp/webhook",
        params={
            "hub.mode": "subscribe",
            "hub.verify_token": "test-token",
            "hub.challenge": "CHAL123",
        },
    )

    assert resp.status_code == 200
    assert resp.text == "CHAL123", (
        f"Expected plain text 'CHAL123', got: {resp.text!r}"
    )


# ---------------------------------------------------------------------------
# Test 4: GET challenge route 404 when adapter lacks verify_challenge
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_get_challenge_route_404_when_adapter_lacks_verify_challenge(
    async_client,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """GET /channels/slack/webhook → 404 when adapter has no verify_challenge method."""
    # Register an adapter WITHOUT verify_challenge (slack doesn't need it)
    monkeypatch.setitem(_registry._registry, "slack", _FakeAsyncAdapter())

    resp = await async_client.get("/channels/slack/webhook")

    assert resp.status_code == 404, (
        f"Expected 404 for channel without verify_challenge, got: {resp.status_code}"
    )


# ---------------------------------------------------------------------------
# Test 5: url_verification short-circuit — SlackChallenge never enqueued
# ---------------------------------------------------------------------------


class _FakeSlackAdapterWithChallenge:
    """Fake Slack adapter whose parse_message raises SlackChallenge."""

    async def verify_request(self, request: Any) -> bool:
        return True

    async def parse_message(self, request: Any) -> NormalizedMessage:
        raise SlackChallenge("xyz-challenge-token")

    async def send_reply(self, external_id: str, text: str, citations: list[dict]) -> None:
        return None


@pytest.mark.asyncio
async def test_slack_url_verification_returns_challenge_synchronously(
    async_client,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """POST /channels/slack/webhook with url_verification → {"challenge": ...} synchronously.

    The router must catch SlackChallenge BEFORE the async-enqueue branch and return
    {"challenge": exc.challenge} immediately. The Arq pool must NOT be called.
    """
    monkeypatch.setitem(_registry._registry, "slack", _FakeSlackAdapterWithChallenge())

    # Pool must NOT be called for url_verification
    mock_pool = MagicMock()
    mock_pool.enqueue_job = AsyncMock(return_value=None)
    monkeypatch.setattr(channels_mod, "_get_or_create_pool", AsyncMock(return_value=mock_pool))

    resp = await async_client.post(
        "/channels/slack/webhook",
        content=b'{"type":"url_verification","challenge":"xyz-challenge-token"}',
        headers={"Content-Type": "application/json"},
    )

    assert resp.status_code == 200
    assert resp.json() == {"challenge": "xyz-challenge-token"}, (
        f"Expected challenge response, got: {resp.json()}"
    )
    # Pool enqueue must NOT have been called — url_verification is synchronous only
    mock_pool.enqueue_job.assert_not_awaited()
