"""Tests CHAN-09 — TelegramAdapter: token auth, parse_message, send_reply.

RED phase: tests written BEFORE TelegramAdapter implementation.
Auth = timing-safe compare of X-Telegram-Bot-Api-Secret-Token header vs
CHANNEL_TELEGRAM_SECRET. No live Telegram token required.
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

SECRET = "test-telegram-bot-secret"
DUMMY_BOT_TOKEN = "123456:TEST-dummy-token"
CHAT_ID = 555

# ---------------------------------------------------------------------------
# Minimal Telegram update payloads
# ---------------------------------------------------------------------------

TEXT_UPDATE = {
    "update_id": 1,
    "message": {
        "message_id": 1,
        "date": 0,
        "chat": {"id": CHAT_ID, "type": "private"},
        "from": {"id": CHAT_ID, "is_bot": False, "first_name": "X"},
        "text": "hello",
    },
}

NO_TEXT_UPDATE = {
    "update_id": 2,
    "message": {
        "message_id": 2,
        "date": 0,
        "chat": {"id": CHAT_ID, "type": "private"},
        "from": {"id": CHAT_ID, "is_bot": False, "first_name": "X"},
        # no "text" field → should raise DroppedMessage
    },
}

NO_MESSAGE_UPDATE = {
    "update_id": 3,
    # channel_post without message → should raise DroppedMessage
    "channel_post": {
        "message_id": 3,
        "date": 0,
        "chat": {"id": -100, "type": "channel"},
        "text": "announcement",
    },
}


# ---------------------------------------------------------------------------
# Fake request — mimics FastAPI Request interface used by TelegramAdapter
# ---------------------------------------------------------------------------


class _FakeRequest:
    """Minimal Request-like object sufficient for TelegramAdapter tests."""

    def __init__(self, body_bytes: bytes, headers: dict[str, str] | None = None) -> None:
        self._body_bytes = body_bytes
        self.headers = headers or {}

    async def body(self) -> bytes:
        return self._body_bytes


def _make_request(
    payload: dict,
    secret_header: str | None = SECRET,
) -> _FakeRequest:
    body = json.dumps(payload).encode()
    headers: dict[str, str] = {}
    if secret_header is not None:
        headers["X-Telegram-Bot-Api-Secret-Token"] = secret_header
    return _FakeRequest(body, headers)


# ---------------------------------------------------------------------------
# Fixture — monkeypatch env + lazy bot construction
# ---------------------------------------------------------------------------


@pytest.fixture()
def adapter(monkeypatch: pytest.MonkeyPatch):
    """Return a TelegramAdapter with env vars set and _bot replaced by a MagicMock."""
    monkeypatch.setenv("TELEGRAM_BOT_TOKEN", DUMMY_BOT_TOKEN)
    monkeypatch.setenv("CHANNEL_TELEGRAM_SECRET", SECRET)

    from src.channels.telegram import TelegramAdapter  # noqa: PLC0415

    a = TelegramAdapter()
    # Replace _bot with a mock so no network call is made
    bot_mock = MagicMock()
    bot_mock.send_message = AsyncMock(return_value=None)
    a._bot = bot_mock
    return a


# ---------------------------------------------------------------------------
# Auth tests — verify_request
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_valid_token_accepts(adapter: Any) -> None:
    """Header matching CHANNEL_TELEGRAM_SECRET → verify_request returns True."""
    req = _make_request(TEXT_UPDATE, secret_header=SECRET)
    result = await adapter.verify_request(req)
    assert result is True


@pytest.mark.asyncio
async def test_invalid_token_403(adapter: Any) -> None:
    """Wrong token → HTTPException 403."""
    req = _make_request(TEXT_UPDATE, secret_header="wrong-token")
    with pytest.raises(HTTPException) as exc_info:
        await adapter.verify_request(req)
    assert exc_info.value.status_code == 403


@pytest.mark.asyncio
async def test_missing_token_403(adapter: Any) -> None:
    """Missing X-Telegram-Bot-Api-Secret-Token header → HTTPException 403."""
    req = _make_request(TEXT_UPDATE, secret_header=None)
    with pytest.raises(HTTPException) as exc_info:
        await adapter.verify_request(req)
    assert exc_info.value.status_code == 403


@pytest.mark.asyncio
async def test_missing_secret_403(monkeypatch: pytest.MonkeyPatch) -> None:
    """Unset CHANNEL_TELEGRAM_SECRET → HTTPException 403 before compare."""
    monkeypatch.setenv("TELEGRAM_BOT_TOKEN", DUMMY_BOT_TOKEN)
    monkeypatch.delenv("CHANNEL_TELEGRAM_SECRET", raising=False)

    from src.channels.telegram import TelegramAdapter  # noqa: PLC0415

    a = TelegramAdapter()
    req = _make_request(TEXT_UPDATE, secret_header=SECRET)
    with pytest.raises(HTTPException) as exc_info:
        await adapter.verify_request(req)
    assert exc_info.value.status_code == 403


# ---------------------------------------------------------------------------
# parse_message tests
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_parse_message(adapter: Any, monkeypatch: pytest.MonkeyPatch) -> None:
    """Valid text update → NormalizedMessage(channel='telegram', external_id=str(chat_id))."""
    fixed_conv_id = uuid.UUID("aaaaaaaa-aaaa-aaaa-aaaa-aaaaaaaaaaaa")

    # Patch get_or_create_conversation so no DB is needed
    async def mock_get_or_create(session, channel: str, external_id: str) -> uuid.UUID:
        assert channel == "telegram"
        assert external_id == str(CHAT_ID)
        return fixed_conv_id

    monkeypatch.setattr(
        "src.channels.telegram.get_or_create_conversation",
        mock_get_or_create,
    )
    # Patch async_session_factory so no real DB connection is attempted
    session_mock = AsyncMock()
    session_mock.__aenter__ = AsyncMock(return_value=session_mock)
    session_mock.__aexit__ = AsyncMock(return_value=False)
    factory_mock = MagicMock(return_value=session_mock)
    monkeypatch.setattr("src.channels.telegram.async_session_factory", factory_mock)

    req = _make_request(TEXT_UPDATE)
    msg = await adapter.parse_message(req)

    assert isinstance(msg, NormalizedMessage)
    assert msg.channel == "telegram"
    assert msg.external_id == str(CHAT_ID)
    assert msg.text == "hello"
    assert msg.conversation_id == fixed_conv_id


@pytest.mark.asyncio
async def test_parse_message_no_text_drops(adapter: Any, monkeypatch: pytest.MonkeyPatch) -> None:
    """Update with message but no text → DroppedMessage raised (nothing to answer)."""
    monkeypatch.setattr(
        "src.channels.telegram.async_session_factory",
        MagicMock(),
    )
    req = _make_request(NO_TEXT_UPDATE)
    with pytest.raises(DroppedMessage):
        await adapter.parse_message(req)


@pytest.mark.asyncio
async def test_parse_message_no_message_drops(adapter: Any, monkeypatch: pytest.MonkeyPatch) -> None:
    """Update without message/edited_message → DroppedMessage raised."""
    monkeypatch.setattr(
        "src.channels.telegram.async_session_factory",
        MagicMock(),
    )
    req = _make_request(NO_MESSAGE_UPDATE)
    with pytest.raises(DroppedMessage):
        await adapter.parse_message(req)


# ---------------------------------------------------------------------------
# send_reply tests
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_send_reply_dispatches(adapter: Any) -> None:
    """send_reply calls bot.send_message(chat_id=int(external_id), text=...) exactly."""
    await adapter.send_reply(
        external_id=str(CHAT_ID),
        text="Reply text",
        citations=[],
    )
    adapter._bot.send_message.assert_awaited_once_with(
        chat_id=CHAT_ID,
        text="Reply text",
    )
