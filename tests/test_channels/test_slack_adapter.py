"""Tests CHAN-10 — SlackAdapter: HMAC auth, parse_message, send_reply.

RED phase: tests written BEFORE SlackAdapter implementation.
Auth = slack_sdk SignatureVerifier (v0 HMAC over v0:timestamp:body).
No live Slack token required — verifier is monkeypatched.
"""
from __future__ import annotations

import json
import uuid
from typing import Any
from unittest.mock import AsyncMock, MagicMock

import pytest
from fastapi import HTTPException

from src.channels.base import DroppedMessage, NormalizedMessage

# ---------------------------------------------------------------------------
# Constants
# ---------------------------------------------------------------------------

SIGNING_SECRET = "test-slack-signing-secret"
BOT_TOKEN = "xoxb-test-token"
CHANNEL_ID = "C1234567"
THREAD_TS = "1700000000.123456"
TS = "1700000001.000000"
USER_ID = "U1234567"
CONVERSATION_ID = uuid.UUID("aaaaaaaa-aaaa-aaaa-aaaa-aaaaaaaaaaaa")

# ---------------------------------------------------------------------------
# Minimal Slack Events API payloads
# ---------------------------------------------------------------------------

URL_VERIFICATION_PAYLOAD = {
    "type": "url_verification",
    "challenge": "abc",
    "token": "legacy-token",
}

EVENT_CALLBACK_WITH_THREAD = {
    "type": "event_callback",
    "event": {
        "type": "message",
        "channel": CHANNEL_ID,
        "ts": TS,
        "thread_ts": THREAD_TS,
        "user": USER_ID,
        "text": "hi",
    },
}

EVENT_CALLBACK_NO_THREAD = {
    "type": "event_callback",
    "event": {
        "type": "message",
        "channel": CHANNEL_ID,
        "ts": TS,
        # No thread_ts — top-level message, should use ts as thread anchor
        "user": USER_ID,
        "text": "hello top-level",
    },
}

EVENT_CALLBACK_NON_MESSAGE = {
    "type": "event_callback",
    "event": {
        "type": "reaction_added",
        "channel": CHANNEL_ID,
        "ts": TS,
        "user": USER_ID,
    },
}

EVENT_CALLBACK_BOT_MSG = {
    "type": "event_callback",
    "event": {
        "type": "message",
        "channel": CHANNEL_ID,
        "ts": TS,
        "bot_id": "B1234567",
        "text": "bot reply",
    },
}


# ---------------------------------------------------------------------------
# Fake request — mimics FastAPI Request interface used by SlackAdapter
# ---------------------------------------------------------------------------


class _FakeRequest:
    """Minimal Request-like object sufficient for SlackAdapter tests."""

    def __init__(self, body_bytes: bytes, headers: dict[str, str] | None = None) -> None:
        self._body_bytes = body_bytes
        self.headers = headers or {}

    async def body(self) -> bytes:
        return self._body_bytes


def _make_request(
    payload: dict,
    extra_headers: dict[str, str] | None = None,
) -> _FakeRequest:
    body = json.dumps(payload).encode()
    headers: dict[str, str] = {
        "x-slack-request-timestamp": "1700000000",
        "x-slack-signature": "v0=fakesig",
    }
    if extra_headers:
        headers.update(extra_headers)
    return _FakeRequest(body, headers)


# ---------------------------------------------------------------------------
# Fixture — monkeypatch env + adapter
# ---------------------------------------------------------------------------


@pytest.fixture()
def adapter(monkeypatch: pytest.MonkeyPatch):
    """Return a SlackAdapter with env vars set and _client replaced by AsyncMock."""
    monkeypatch.setenv("CHANNEL_SLACK_SECRET", SIGNING_SECRET)
    monkeypatch.setenv("SLACK_BOT_TOKEN", BOT_TOKEN)

    from src.channels.slack import SlackAdapter  # noqa: PLC0415

    a = SlackAdapter()
    # Replace the web client with an AsyncMock so no real Slack API call is made
    client_mock = MagicMock()
    client_mock.chat_postMessage = AsyncMock(return_value={"ok": True})
    a._client = client_mock
    return a


# ---------------------------------------------------------------------------
# Auth tests — verify_request
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_invalid_signature_403(adapter: Any) -> None:
    """Forged signature → SignatureVerifier returns False → HTTPException 403."""
    req = _make_request(EVENT_CALLBACK_WITH_THREAD)
    # Patch the verifier to return False (invalid signature)
    adapter._verifier.is_valid_request = MagicMock(return_value=False)

    with pytest.raises(HTTPException) as exc_info:
        await adapter.verify_request(req)
    assert exc_info.value.status_code == 403


@pytest.mark.asyncio
async def test_valid_signature_accepts(adapter: Any) -> None:
    """Valid signature → SignatureVerifier returns True → verify_request returns True."""
    req = _make_request(EVENT_CALLBACK_WITH_THREAD)
    adapter._verifier.is_valid_request = MagicMock(return_value=True)

    result = await adapter.verify_request(req)
    assert result is True


@pytest.mark.asyncio
async def test_missing_secret_403(monkeypatch: pytest.MonkeyPatch) -> None:
    """Unset CHANNEL_SLACK_SECRET → HTTPException 403 fail-closed before verifying."""
    monkeypatch.delenv("CHANNEL_SLACK_SECRET", raising=False)
    monkeypatch.setenv("SLACK_BOT_TOKEN", BOT_TOKEN)

    from src.channels.slack import SlackAdapter  # noqa: PLC0415

    a = SlackAdapter()
    req = _make_request(EVENT_CALLBACK_WITH_THREAD)

    with pytest.raises(HTTPException) as exc_info:
        await a.verify_request(req)
    assert exc_info.value.status_code == 403


# ---------------------------------------------------------------------------
# parse_message tests
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_url_verification_challenge(adapter: Any) -> None:
    """url_verification payload → SlackChallenge raised with challenge='abc'."""
    from src.channels.slack import SlackChallenge  # noqa: PLC0415

    req = _make_request(URL_VERIFICATION_PAYLOAD)

    with pytest.raises(SlackChallenge) as exc_info:
        await adapter.parse_message(req)
    assert exc_info.value.challenge == "abc"


@pytest.mark.asyncio
async def test_retry_header_dropped(adapter: Any) -> None:
    """X-Slack-Retry-Num header present → DroppedMessage raised (dedup Pitfall 1)."""
    req = _make_request(
        EVENT_CALLBACK_WITH_THREAD,
        extra_headers={"X-Slack-Retry-Num": "1"},
    )
    with pytest.raises(DroppedMessage):
        await adapter.parse_message(req)


@pytest.mark.asyncio
async def test_valid_message_parses(adapter: Any, monkeypatch: pytest.MonkeyPatch) -> None:
    """Valid event_callback message → NormalizedMessage with compound external_id."""
    async def mock_get_or_create(session: Any, channel: str, external_id: str) -> uuid.UUID:
        assert channel == "slack"
        assert external_id == f"{CHANNEL_ID}:{THREAD_TS}"
        return CONVERSATION_ID

    monkeypatch.setattr("src.channels.slack.get_or_create_conversation", mock_get_or_create)

    session_mock = AsyncMock()
    session_mock.__aenter__ = AsyncMock(return_value=session_mock)
    session_mock.__aexit__ = AsyncMock(return_value=False)
    factory_mock = MagicMock(return_value=session_mock)
    monkeypatch.setattr("src.channels.slack.async_session_factory", factory_mock)

    req = _make_request(EVENT_CALLBACK_WITH_THREAD)
    msg = await adapter.parse_message(req)

    assert isinstance(msg, NormalizedMessage)
    assert msg.channel == "slack"
    assert msg.external_id == f"{CHANNEL_ID}:{THREAD_TS}"
    assert msg.text == "hi"
    assert msg.sender_ref == USER_ID
    assert msg.conversation_id == CONVERSATION_ID


@pytest.mark.asyncio
async def test_top_level_message_uses_ts_as_thread(
    adapter: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    """No thread_ts → external_id uses ts as thread anchor (top-level message)."""
    async def mock_get_or_create(session: Any, channel: str, external_id: str) -> uuid.UUID:
        assert external_id == f"{CHANNEL_ID}:{TS}"
        return CONVERSATION_ID

    monkeypatch.setattr("src.channels.slack.get_or_create_conversation", mock_get_or_create)

    session_mock = AsyncMock()
    session_mock.__aenter__ = AsyncMock(return_value=session_mock)
    session_mock.__aexit__ = AsyncMock(return_value=False)
    factory_mock = MagicMock(return_value=session_mock)
    monkeypatch.setattr("src.channels.slack.async_session_factory", factory_mock)

    req = _make_request(EVENT_CALLBACK_NO_THREAD)
    msg = await adapter.parse_message(req)

    assert msg.external_id == f"{CHANNEL_ID}:{TS}"


@pytest.mark.asyncio
async def test_non_message_event_dropped(adapter: Any, monkeypatch: pytest.MonkeyPatch) -> None:
    """Non-message event (reaction_added) → DroppedMessage raised."""
    monkeypatch.setattr("src.channels.slack.async_session_factory", MagicMock())

    req = _make_request(EVENT_CALLBACK_NON_MESSAGE)
    with pytest.raises(DroppedMessage):
        await adapter.parse_message(req)


@pytest.mark.asyncio
async def test_bot_message_dropped(adapter: Any, monkeypatch: pytest.MonkeyPatch) -> None:
    """Bot message (bot_id present) → DroppedMessage (prevent self-loop T-10-10)."""
    monkeypatch.setattr("src.channels.slack.async_session_factory", MagicMock())

    req = _make_request(EVENT_CALLBACK_BOT_MSG)
    with pytest.raises(DroppedMessage):
        await adapter.parse_message(req)


# ---------------------------------------------------------------------------
# send_reply tests
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_send_reply_uses_thread_ts(adapter: Any) -> None:
    """send_reply('C1234567:169.5', ...) → chat_postMessage with channel and thread_ts."""
    external_id = f"{CHANNEL_ID}:{THREAD_TS}"
    await adapter.send_reply(external_id=external_id, text="reply text", citations=[])

    adapter._client.chat_postMessage.assert_awaited_once_with(
        channel=CHANNEL_ID,
        text="reply text",
        thread_ts=THREAD_TS,
    )
