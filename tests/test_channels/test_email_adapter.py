"""Tests CHAN-07 / CHAN-08 — EmailAdapter: Mailgun auth, recipient propagation,
threading headers, anchor round-trip, thread-key resolution.

RED phase: tests written BEFORE EmailAdapter implementation.
All DB calls are mocked — NO live DB, NO live Mailgun, NO live SMTP.
"""
from __future__ import annotations

import hashlib
import hmac
import json
import uuid
from email.headerregistry import Address
from typing import Any
from unittest.mock import AsyncMock, MagicMock

import pytest

from src.channels.base import DroppedMessage, NormalizedMessage

# ---------------------------------------------------------------------------
# Constants
# ---------------------------------------------------------------------------

SECRET = "test-mailgun-signing-key"
SMTP_HOST = "smtp.example.com"
SMTP_PORT = "587"
SMTP_USER = "user@example.com"
SMTP_PASSWORD = "smtp-password"
SMTP_FROM = "support@example.com"

INBOUND_FROM = "customer@example.com"
MESSAGE_ID_FIRST = "<first001@mail.example.com>"
MESSAGE_ID_FOLLOWUP = "<followup002@mail.example.com>"
ANCHOR_FIRST = MESSAGE_ID_FIRST  # First email: anchor == Message-ID
ANCHOR_FOLLOWUP = MESSAGE_ID_FIRST  # Follow-up: anchor == In-Reply-To == first's Message-ID
FIXED_CONV_ID = uuid.UUID("12345678-1234-5678-1234-567812345678")


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _make_mailgun_sig(secret: str, timestamp: str, token: str) -> str:
    """Compute a valid Mailgun timestamp+token HMAC-SHA256 signature."""
    return hmac.new(
        secret.encode(),
        f"{timestamp}{token}".encode(),
        hashlib.sha256,
    ).hexdigest()


def _make_payload(
    *,
    timestamp: str = "1718000000",
    token: str = "test-token-abc",
    signature: str | None = None,
    from_addr: str = INBOUND_FROM,
    message_id: str = MESSAGE_ID_FIRST,
    in_reply_to: str = "",
    references: str = "",
    return_path: str = INBOUND_FROM,
    content_type: str = "text/plain",
    body_text: str = "Hello, I need support.",
    extra_headers: list[dict] | None = None,
) -> dict:
    """Build a Mailgun inbound JSON payload with configurable signature."""
    if signature is None:
        signature = _make_mailgun_sig(SECRET, timestamp, token)

    headers: list[dict] = [
        {"Name": "From", "Value": from_addr},
        {"Name": "Return-Path", "Value": return_path},
        {"Name": "Content-Type", "Value": content_type},
        {"Name": "Message-ID", "Value": message_id},
    ]
    if in_reply_to:
        headers.append({"Name": "In-Reply-To", "Value": in_reply_to})
    if references:
        headers.append({"Name": "References", "Value": references})
    if extra_headers:
        headers.extend(extra_headers)

    return {
        "signature": {
            "timestamp": timestamp,
            "token": token,
            "signature": signature,
        },
        "Headers": headers,
        "From": from_addr,
        "MessageID": message_id,
        "stripped-text": body_text,
    }


class FakeRequest:
    """Minimal FastAPI Request stub with async body()."""

    def __init__(self, payload: dict) -> None:
        self._raw = json.dumps(payload).encode()

    async def body(self) -> bytes:
        return self._raw


def _smtp_env(monkeypatch: pytest.MonkeyPatch) -> None:
    """Set all SMTP env vars for send_reply tests."""
    monkeypatch.setenv("SMTP_HOST", SMTP_HOST)
    monkeypatch.setenv("SMTP_PORT", SMTP_PORT)
    monkeypatch.setenv("SMTP_USER", SMTP_USER)
    monkeypatch.setenv("SMTP_PASSWORD", SMTP_PASSWORD)
    monkeypatch.setenv("SMTP_FROM", SMTP_FROM)


# ---------------------------------------------------------------------------
# verify_request tests
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_valid_mailgun_signature_accepts(monkeypatch: pytest.MonkeyPatch) -> None:
    """Valid Mailgun timestamp+token HMAC → verify_request returns True."""
    monkeypatch.setenv("CHANNEL_EMAIL_SECRET", SECRET)

    import src.channels.email as email_mod
    adapter = email_mod.EmailAdapter()

    ts = "1718000000"
    tok = "valid-token-xyz"
    sig = _make_mailgun_sig(SECRET, ts, tok)
    payload = _make_payload(timestamp=ts, token=tok, signature=sig)
    request = FakeRequest(payload)

    result = await adapter.verify_request(request)
    assert result is True


@pytest.mark.asyncio
async def test_forged_mailgun_signature_403(monkeypatch: pytest.MonkeyPatch) -> None:
    """Forged signature → HTTPException with status_code 403."""
    from fastapi import HTTPException

    monkeypatch.setenv("CHANNEL_EMAIL_SECRET", SECRET)

    import src.channels.email as email_mod
    adapter = email_mod.EmailAdapter()

    payload = _make_payload(signature="deadbeef000000bad")
    request = FakeRequest(payload)

    with pytest.raises(HTTPException) as exc_info:
        await adapter.verify_request(request)
    assert exc_info.value.status_code == 403


@pytest.mark.asyncio
async def test_missing_secret_403(monkeypatch: pytest.MonkeyPatch) -> None:
    """Missing CHANNEL_EMAIL_SECRET env var → HTTPException 403."""
    from fastapi import HTTPException

    monkeypatch.delenv("CHANNEL_EMAIL_SECRET", raising=False)

    import src.channels.email as email_mod
    adapter = email_mod.EmailAdapter()

    request = FakeRequest(_make_payload())

    with pytest.raises(HTTPException) as exc_info:
        await adapter.verify_request(request)
    assert exc_info.value.status_code == 403


# ---------------------------------------------------------------------------
# parse_message: external_id == anchor tests
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_parse_message_external_id_is_anchor_first(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """FIRST email (no In-Reply-To) → external_id == Message-ID (anchor == Message-ID)."""
    import src.channels.email as email_mod

    spy_set = AsyncMock()
    monkeypatch.setattr(email_mod, "get_or_create_conversation", AsyncMock(return_value=FIXED_CONV_ID))
    monkeypatch.setattr(email_mod, "set_reply_recipient", spy_set)
    monkeypatch.setenv("CHANNEL_EMAIL_SECRET", SECRET)

    adapter = email_mod.EmailAdapter()
    payload = _make_payload(
        from_addr=INBOUND_FROM,
        message_id=MESSAGE_ID_FIRST,
        in_reply_to="",  # no In-Reply-To → anchor == Message-ID
    )
    result = await adapter.parse_message(FakeRequest(payload))

    assert isinstance(result, NormalizedMessage)
    assert result.external_id == MESSAGE_ID_FIRST  # anchor == Message-ID on first email
    assert result.channel == "email"
    assert result.sender_ref == INBOUND_FROM


@pytest.mark.asyncio
async def test_external_id_is_anchor_on_followup(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """FOLLOW-UP (In-Reply-To set) → external_id == In-Reply-To (the anchor), NOT current Message-ID."""
    import src.channels.email as email_mod

    spy_set = AsyncMock()
    monkeypatch.setattr(email_mod, "get_or_create_conversation", AsyncMock(return_value=FIXED_CONV_ID))
    monkeypatch.setattr(email_mod, "set_reply_recipient", spy_set)
    monkeypatch.setenv("CHANNEL_EMAIL_SECRET", SECRET)

    adapter = email_mod.EmailAdapter()
    payload = _make_payload(
        from_addr=INBOUND_FROM,
        message_id=MESSAGE_ID_FOLLOWUP,          # current message ID (different from anchor)
        in_reply_to=MESSAGE_ID_FIRST,            # anchor = this
    )
    result = await adapter.parse_message(FakeRequest(payload))

    assert isinstance(result, NormalizedMessage)
    assert result.external_id == MESSAGE_ID_FIRST  # anchor == In-Reply-To, NOT followup Message-ID
    assert result.external_id != MESSAGE_ID_FOLLOWUP

    # set_reply_recipient must be called with the anchor (== external_id)
    spy_set.assert_awaited_once()
    call_args = spy_set.call_args
    # args: (session, anchor, from_addr) — anchor is args[1]
    assert call_args.args[1] == MESSAGE_ID_FIRST


# ---------------------------------------------------------------------------
# parse_message: sender persistence
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_parse_message_persists_sender(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """parse_message calls set_reply_recipient(anchor, inbound_from_addr)."""
    import src.channels.email as email_mod

    spy_set = AsyncMock()
    monkeypatch.setattr(email_mod, "get_or_create_conversation", AsyncMock(return_value=FIXED_CONV_ID))
    monkeypatch.setattr(email_mod, "set_reply_recipient", spy_set)
    monkeypatch.setenv("CHANNEL_EMAIL_SECRET", SECRET)

    adapter = email_mod.EmailAdapter()
    payload = _make_payload(from_addr=INBOUND_FROM, message_id=MESSAGE_ID_FIRST)
    result = await adapter.parse_message(FakeRequest(payload))

    # set_reply_recipient must have been awaited with (session, anchor, from_addr)
    spy_set.assert_awaited_once()
    call_args = spy_set.call_args
    anchor_arg = call_args.args[1]
    from_arg = call_args.args[2]
    assert anchor_arg == result.external_id  # anchor == external_id
    assert from_arg == INBOUND_FROM


# ---------------------------------------------------------------------------
# send_reply: threading headers
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_send_reply_threading_headers(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """send_reply builds EmailMessage with In-Reply-To == external_id and external_id in References."""
    import src.channels.email as email_mod

    _smtp_env(monkeypatch)
    monkeypatch.setenv("CHANNEL_EMAIL_SECRET", SECRET)

    # Stub get_reply_recipient to return a known recipient
    monkeypatch.setattr(
        email_mod, "get_reply_recipient", AsyncMock(return_value=INBOUND_FROM)
    )

    captured: list = []

    async def _fake_send(msg, **kwargs):
        captured.append(msg)

    monkeypatch.setattr(email_mod.aiosmtplib, "send", _fake_send)

    adapter = email_mod.EmailAdapter()
    await adapter.send_reply(
        external_id=MESSAGE_ID_FIRST,
        text="Here is the answer.",
        citations=[],
    )

    assert len(captured) == 1
    msg = captured[0]
    assert msg["In-Reply-To"] == MESSAGE_ID_FIRST
    assert MESSAGE_ID_FIRST in msg["References"]


# ---------------------------------------------------------------------------
# send_reply: recipient resolution
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_send_reply_sets_recipient(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """send_reply resolves To: from DB store via get_reply_recipient(external_id==anchor)."""
    import src.channels.email as email_mod

    _smtp_env(monkeypatch)
    monkeypatch.setenv("CHANNEL_EMAIL_SECRET", SECRET)

    inbound_from_addr = "customer@example.com"
    monkeypatch.setattr(
        email_mod, "get_reply_recipient", AsyncMock(return_value=inbound_from_addr)
    )

    captured: list = []

    async def _fake_send(msg, **kwargs):
        captured.append(msg)

    monkeypatch.setattr(email_mod.aiosmtplib, "send", _fake_send)

    adapter = email_mod.EmailAdapter()
    await adapter.send_reply(
        external_id=MESSAGE_ID_FIRST,
        text="Reply text.",
        citations=[],
    )

    assert len(captured) == 1
    msg = captured[0]
    assert msg["To"] == inbound_from_addr


# ---------------------------------------------------------------------------
# send_reply: follow-up round-trip (external_id==anchor resolves recipient)
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_followup_reply_resolves_recipient(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Follow-up: send_reply(external_id=anchor) resolves recipient via get_reply_recipient(anchor)."""
    import src.channels.email as email_mod

    _smtp_env(monkeypatch)
    monkeypatch.setenv("CHANNEL_EMAIL_SECRET", SECRET)

    anchor = MESSAGE_ID_FIRST  # the anchor from parse_message (In-Reply-To of followup)

    spy_get = AsyncMock(return_value=INBOUND_FROM)
    monkeypatch.setattr(email_mod, "get_reply_recipient", spy_get)

    captured: list = []

    async def _fake_send(msg, **kwargs):
        captured.append(msg)

    monkeypatch.setattr(email_mod.aiosmtplib, "send", _fake_send)

    adapter = email_mod.EmailAdapter()
    await adapter.send_reply(
        external_id=anchor,  # external_id == anchor (the key written in parse_message)
        text="Reply to follow-up.",
        citations=[],
    )

    # get_reply_recipient was called with the anchor
    spy_get.assert_awaited_once()
    queried_anchor = spy_get.call_args.args[1]
    assert queried_anchor == anchor

    assert len(captured) == 1
    msg = captured[0]
    assert msg["To"] == INBOUND_FROM
    assert msg["In-Reply-To"] == anchor


# ---------------------------------------------------------------------------
# Thread-key resolution (unit, mocked DB)
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_same_thread_key_resolves_same_conversation(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Two inbound emails sharing the same In-Reply-To → same external_id/anchor → same conversation key."""
    import src.channels.email as email_mod

    spy_get_or_create = AsyncMock(return_value=FIXED_CONV_ID)
    monkeypatch.setattr(email_mod, "get_or_create_conversation", spy_get_or_create)
    monkeypatch.setattr(email_mod, "set_reply_recipient", AsyncMock())
    monkeypatch.setenv("CHANNEL_EMAIL_SECRET", SECRET)

    adapter = email_mod.EmailAdapter()

    # Two different follow-up emails sharing the same In-Reply-To anchor
    payload_a = _make_payload(
        message_id="<reply-a@mail.example.com>",
        in_reply_to=MESSAGE_ID_FIRST,  # both share this anchor
        from_addr="customer-a@example.com",
    )
    payload_b = _make_payload(
        message_id="<reply-b@mail.example.com>",
        in_reply_to=MESSAGE_ID_FIRST,  # same anchor
        from_addr="customer-b@example.com",
    )

    result_a = await adapter.parse_message(FakeRequest(payload_a))
    result_b = await adapter.parse_message(FakeRequest(payload_b))

    # Both resolve to the same anchor / external_id
    assert result_a.external_id == MESSAGE_ID_FIRST
    assert result_b.external_id == MESSAGE_ID_FIRST

    # get_or_create_conversation was called with the SAME anchor both times
    assert spy_get_or_create.call_count == 2
    calls = spy_get_or_create.call_args_list
    anchor_a = calls[0].args[2]  # (session, channel, external_id)
    anchor_b = calls[1].args[2]
    assert anchor_a == anchor_b == MESSAGE_ID_FIRST
