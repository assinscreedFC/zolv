"""Tests CHAN-11 — WhatsAppAdapter: hub.challenge, HMAC verify, parse, send_reply.

RED phase: tests written BEFORE WhatsAppAdapter implementation.
No live Meta credentials required — HMAC is exercised directly (real crypto, no mocking).
"""
from __future__ import annotations

import hashlib
import hmac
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

WA_SECRET = "test-whatsapp-app-secret"
VERIFY_TOKEN = "test-verify-token"
PHONE_NUMBER_ID = "111222333"
FROM_PHONE = "33612345678"  # PII — never log
MSG_ID = "wamid.abcdef123"
CONVERSATION_ID = uuid.UUID("bbbbbbbb-bbbb-bbbb-bbbb-bbbbbbbbbbbb")

# ---------------------------------------------------------------------------
# Minimal WhatsApp Cloud API inbound payloads
# ---------------------------------------------------------------------------

TEXT_PAYLOAD = {
    "entry": [
        {
            "changes": [
                {
                    "value": {
                        "metadata": {"phone_number_id": PHONE_NUMBER_ID},
                        "messages": [
                            {
                                "id": MSG_ID,
                                "from": FROM_PHONE,
                                "type": "text",
                                "text": {"body": "Hello from WhatsApp"},
                            }
                        ],
                    }
                }
            ]
        }
    ]
}

STATUS_PAYLOAD = {
    "entry": [
        {
            "changes": [
                {
                    "value": {
                        "metadata": {"phone_number_id": PHONE_NUMBER_ID},
                        # messages == [] → status update / read receipt
                        "statuses": [{"id": MSG_ID, "status": "delivered"}],
                    }
                }
            ]
        }
    ]
}

IMAGE_PAYLOAD = {
    "entry": [
        {
            "changes": [
                {
                    "value": {
                        "metadata": {"phone_number_id": PHONE_NUMBER_ID},
                        "messages": [
                            {
                                "id": MSG_ID,
                                "from": FROM_PHONE,
                                "type": "image",
                                "image": {"id": "img-id", "mime_type": "image/jpeg"},
                            }
                        ],
                    }
                }
            ]
        }
    ]
}


# ---------------------------------------------------------------------------
# Fake request objects
# ---------------------------------------------------------------------------


class _FakePostRequest:
    """Mimics FastAPI Request for POST inbound payloads."""

    def __init__(self, body_bytes: bytes, headers: dict[str, str] | None = None) -> None:
        self._body_bytes = body_bytes
        self.headers = headers or {}

    async def body(self) -> bytes:
        return self._body_bytes


class _FakeGetRequest:
    """Mimics FastAPI Request for GET challenge verification."""

    def __init__(self, query_params: dict[str, str]) -> None:
        self.query_params = query_params
        self.headers = {}

    async def body(self) -> bytes:
        return b""


def _make_post_request(
    payload: dict,
    secret: str = WA_SECRET,
    tamper: bool = False,
) -> _FakePostRequest:
    """Build a POST request with correct or tampered X-Hub-Signature-256."""
    raw = json.dumps(payload).encode()
    expected_hex = hmac.new(secret.encode(), raw, hashlib.sha256).hexdigest()
    if tamper:
        sig = "sha256=deadbeef"
    else:
        sig = f"sha256={expected_hex}"
    return _FakePostRequest(raw, {"X-Hub-Signature-256": sig})


def _make_get_request(
    mode: str = "subscribe",
    token: str = VERIFY_TOKEN,
    challenge: str = "C9",
) -> _FakeGetRequest:
    return _FakeGetRequest(
        {"hub.mode": mode, "hub.verify_token": token, "hub.challenge": challenge}
    )


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------


@pytest.fixture()
def adapter(monkeypatch: pytest.MonkeyPatch):
    """Return a WhatsAppAdapter with env vars set and a mock backend."""
    monkeypatch.setenv("CHANNEL_WHATSAPP_SECRET", WA_SECRET)
    monkeypatch.setenv("WHATSAPP_VERIFY_TOKEN", VERIFY_TOKEN)
    monkeypatch.setenv("WHATSAPP_PHONE_NUMBER_ID", PHONE_NUMBER_ID)
    monkeypatch.setenv("WHATSAPP_ACCESS_TOKEN", "test-access-token")
    monkeypatch.delenv("WHATSAPP_BACKEND", raising=False)

    from src.channels.whatsapp import WhatsAppAdapter  # noqa: PLC0415

    a = WhatsAppAdapter()
    # Replace backend with a mock — no real HTTP calls
    backend_mock = MagicMock()
    backend_mock.send_text = AsyncMock(return_value=None)
    a._backend = backend_mock
    return a


# ---------------------------------------------------------------------------
# GET hub.challenge tests — CHAN-11a, CHAN-11b
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_hub_challenge_valid(adapter: Any) -> None:
    """Correct hub.verify_token == WHATSAPP_VERIFY_TOKEN → verify_challenge returns challenge."""
    req = _make_get_request(mode="subscribe", token=VERIFY_TOKEN, challenge="C9")
    result = await adapter.verify_challenge(req)
    assert result == "C9"


@pytest.mark.asyncio
async def test_hub_challenge_invalid(adapter: Any) -> None:
    """Wrong hub.verify_token → HTTPException 403."""
    req = _make_get_request(mode="subscribe", token="wrong-token", challenge="C9")
    with pytest.raises(HTTPException) as exc_info:
        await adapter.verify_challenge(req)
    assert exc_info.value.status_code == 403


# ---------------------------------------------------------------------------
# HMAC verify tests — CHAN-11c
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_hmac_invalid_403(adapter: Any, monkeypatch: pytest.MonkeyPatch) -> None:
    """Tampered X-Hub-Signature-256 → verify_request raises HTTPException 403."""
    monkeypatch.setenv("CHANNEL_WHATSAPP_SECRET", WA_SECRET)
    req = _make_post_request(TEXT_PAYLOAD, secret=WA_SECRET, tamper=True)
    with pytest.raises(HTTPException) as exc_info:
        await adapter.verify_request(req)
    assert exc_info.value.status_code == 403


@pytest.mark.asyncio
async def test_hmac_valid_accepts(adapter: Any, monkeypatch: pytest.MonkeyPatch) -> None:
    """Correct X-Hub-Signature-256 over raw body → verify_request returns True."""
    monkeypatch.setenv("CHANNEL_WHATSAPP_SECRET", WA_SECRET)
    req = _make_post_request(TEXT_PAYLOAD, secret=WA_SECRET, tamper=False)
    result = await adapter.verify_request(req)
    assert result is True


# ---------------------------------------------------------------------------
# parse_message tests — CHAN-11d, CHAN-11e
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_text_message_parses(adapter: Any, monkeypatch: pytest.MonkeyPatch) -> None:
    """Valid text payload → NormalizedMessage(channel='whatsapp', external_id=msg id, ...)."""
    async def mock_get_or_create(session: Any, channel: str, external_id: str) -> uuid.UUID:
        assert channel == "whatsapp"
        assert external_id == MSG_ID
        return CONVERSATION_ID

    async def mock_set_recipient(session: Any, anchor: str, address: str) -> None:
        assert anchor == MSG_ID
        # address == FROM_PHONE — PII, we don't assert its value here (never log)

    monkeypatch.setattr("src.channels.whatsapp.get_or_create_conversation", mock_get_or_create)
    monkeypatch.setattr("src.channels.whatsapp.set_reply_recipient", mock_set_recipient)

    session_mock = AsyncMock()
    session_mock.__aenter__ = AsyncMock(return_value=session_mock)
    session_mock.__aexit__ = AsyncMock(return_value=False)
    factory_mock = MagicMock(return_value=session_mock)
    monkeypatch.setattr("src.channels.whatsapp.async_session_factory", factory_mock)

    req = _make_post_request(TEXT_PAYLOAD)
    msg = await adapter.parse_message(req)

    assert isinstance(msg, NormalizedMessage)
    assert msg.channel == "whatsapp"
    assert msg.external_id == MSG_ID
    assert msg.text == "Hello from WhatsApp"
    assert msg.sender_ref == FROM_PHONE
    assert msg.conversation_id == CONVERSATION_ID


@pytest.mark.asyncio
async def test_status_update_dropped(adapter: Any, monkeypatch: pytest.MonkeyPatch) -> None:
    """Payload with no messages (status update) → DroppedMessage raised."""
    monkeypatch.setattr("src.channels.whatsapp.async_session_factory", MagicMock())
    req = _make_post_request(STATUS_PAYLOAD)
    with pytest.raises(DroppedMessage):
        await adapter.parse_message(req)


@pytest.mark.asyncio
async def test_non_text_dropped(adapter: Any, monkeypatch: pytest.MonkeyPatch) -> None:
    """Image message (type='image') → DroppedMessage raised (CHAN-14 deferred)."""
    monkeypatch.setattr("src.channels.whatsapp.async_session_factory", MagicMock())
    req = _make_post_request(IMAGE_PAYLOAD)
    with pytest.raises(DroppedMessage):
        await adapter.parse_message(req)


# ---------------------------------------------------------------------------
# send_reply test — delegates to backend.send_text via recipient store
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_send_reply_delegates_to_backend(
    adapter: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    """send_reply looks up recipient via get_reply_recipient then calls backend.send_text."""
    async def mock_get_recipient(session: Any, anchor: str) -> str:
        assert anchor == MSG_ID
        return FROM_PHONE  # the stored phone from parse_message

    session_mock = AsyncMock()
    session_mock.__aenter__ = AsyncMock(return_value=session_mock)
    session_mock.__aexit__ = AsyncMock(return_value=False)
    factory_mock = MagicMock(return_value=session_mock)
    monkeypatch.setattr("src.channels.whatsapp.async_session_factory", factory_mock)
    monkeypatch.setattr("src.channels.whatsapp.get_reply_recipient", mock_get_recipient)

    await adapter.send_reply(MSG_ID, "Reply text", [])

    adapter._backend.send_text.assert_awaited_once_with(FROM_PHONE, "Reply text")
