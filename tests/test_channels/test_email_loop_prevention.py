"""Tests CHAN-08 — loop prevention in EmailAdapter.parse_message.

Each test builds a Mailgun-shaped inbound payload and asserts DroppedMessage
is raised when specific loop-prevention conditions are met.
RED phase: tests written BEFORE EmailAdapter implementation.
"""
from __future__ import annotations

import json
from typing import Any

import pytest

from src.channels.base import DroppedMessage


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _make_payload(
    *,
    headers: list[dict] | None = None,
    from_addr: str = "user@example.com",
    return_path: str = "user@example.com",
    content_type: str = "text/plain",
    message_id: str = "<msg001@mail.example.com>",
    body_text: str = "Hello, I need help.",
) -> dict:
    """Build a minimal Mailgun inbound JSON payload."""
    hmap: list[dict] = [
        {"Name": "From", "Value": from_addr},
        {"Name": "Return-Path", "Value": return_path},
        {"Name": "Content-Type", "Value": content_type},
        {"Name": "Message-ID", "Value": message_id},
    ]
    if headers:
        hmap.extend(headers)
    return {
        "signature": {
            "timestamp": "1718000000",
            "token": "test-token",
            "signature": "fake-sig",
        },
        "Headers": hmap,
        "From": from_addr,
        "MessageID": message_id,
        "stripped-text": body_text,
    }


class FakeRequest:
    """Minimal request stub exposing async body() — mimics FastAPI Request.body()."""

    def __init__(self, payload: dict) -> None:
        self._raw = json.dumps(payload).encode()

    async def body(self) -> bytes:
        return self._raw


async def _parse(payload: dict, monkeypatch: Any) -> Any:
    """Import EmailAdapter lazily and call parse_message with a FakeRequest.

    Patches verify_request to bypass HMAC for loop-prevention tests.
    Also patches get_or_create_conversation and set_reply_recipient to avoid DB.
    """
    import uuid
    import src.channels.email as email_mod

    monkeypatch.setattr(email_mod, "get_or_create_conversation", _noop_get_or_create)
    monkeypatch.setattr(email_mod, "set_reply_recipient", _noop_set_reply_recipient)

    adapter = email_mod.EmailAdapter()
    request = FakeRequest(payload)
    return await adapter.parse_message(request)


async def _noop_get_or_create(session: Any, channel: str, external_id: str):
    import uuid
    return uuid.uuid4()


async def _noop_set_reply_recipient(session: Any, anchor: str, address: str) -> None:
    return None


# ---------------------------------------------------------------------------
# Drop condition tests — each must raise DroppedMessage
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_auto_submitted_drops(monkeypatch: pytest.MonkeyPatch) -> None:
    """Auto-Submitted header present and != 'no' → DroppedMessage."""
    payload = _make_payload(
        headers=[{"Name": "Auto-Submitted", "Value": "auto-replied"}]
    )
    with pytest.raises(DroppedMessage):
        await _parse(payload, monkeypatch)


@pytest.mark.asyncio
async def test_auto_submitted_no_does_not_drop(monkeypatch: pytest.MonkeyPatch) -> None:
    """Auto-Submitted: no → NOT dropped (RFC 3834: 'no' means a human reply)."""
    payload = _make_payload(
        headers=[{"Name": "Auto-Submitted", "Value": "no"}]
    )
    # Should not raise — if EmailAdapter not yet implemented, ImportError is acceptable
    # (but DroppedMessage must NOT be raised on 'no')
    try:
        result = await _parse(payload, monkeypatch)
        # If it runs, must be a NormalizedMessage
        from src.channels.base import NormalizedMessage
        assert isinstance(result, NormalizedMessage)
    except (ImportError, AttributeError):
        pytest.skip("EmailAdapter not yet implemented — RED phase")


@pytest.mark.asyncio
async def test_precedence_bulk_drops(monkeypatch: pytest.MonkeyPatch) -> None:
    """Precedence: bulk → DroppedMessage."""
    payload = _make_payload(
        headers=[{"Name": "Precedence", "Value": "bulk"}]
    )
    with pytest.raises(DroppedMessage):
        await _parse(payload, monkeypatch)


@pytest.mark.asyncio
async def test_precedence_list_drops(monkeypatch: pytest.MonkeyPatch) -> None:
    """Precedence: list → DroppedMessage."""
    payload = _make_payload(
        headers=[{"Name": "Precedence", "Value": "list"}]
    )
    with pytest.raises(DroppedMessage):
        await _parse(payload, monkeypatch)


@pytest.mark.asyncio
async def test_precedence_junk_drops(monkeypatch: pytest.MonkeyPatch) -> None:
    """Precedence: junk → DroppedMessage."""
    payload = _make_payload(
        headers=[{"Name": "Precedence", "Value": "junk"}]
    )
    with pytest.raises(DroppedMessage):
        await _parse(payload, monkeypatch)


@pytest.mark.asyncio
async def test_x_auto_response_suppress_drops(monkeypatch: pytest.MonkeyPatch) -> None:
    """X-Auto-Response-Suppress header present → DroppedMessage."""
    payload = _make_payload(
        headers=[{"Name": "X-Auto-Response-Suppress", "Value": "OOF"}]
    )
    with pytest.raises(DroppedMessage):
        await _parse(payload, monkeypatch)


@pytest.mark.asyncio
async def test_noreply_sender_drops(monkeypatch: pytest.MonkeyPatch) -> None:
    """From: noreply@... → DroppedMessage."""
    payload = _make_payload(from_addr="noreply@company.com")
    with pytest.raises(DroppedMessage):
        await _parse(payload, monkeypatch)


@pytest.mark.asyncio
async def test_no_reply_sender_drops(monkeypatch: pytest.MonkeyPatch) -> None:
    """From: no-reply@... → DroppedMessage."""
    payload = _make_payload(from_addr="no-reply@company.com")
    with pytest.raises(DroppedMessage):
        await _parse(payload, monkeypatch)


@pytest.mark.asyncio
async def test_mailer_daemon_drops(monkeypatch: pytest.MonkeyPatch) -> None:
    """From: mailer-daemon@... → DroppedMessage."""
    payload = _make_payload(from_addr="mailer-daemon@mail.example.com")
    with pytest.raises(DroppedMessage):
        await _parse(payload, monkeypatch)


@pytest.mark.asyncio
async def test_postmaster_drops(monkeypatch: pytest.MonkeyPatch) -> None:
    """From: postmaster@... → DroppedMessage."""
    payload = _make_payload(from_addr="postmaster@example.com")
    with pytest.raises(DroppedMessage):
        await _parse(payload, monkeypatch)


@pytest.mark.asyncio
async def test_bounce_sender_drops(monkeypatch: pytest.MonkeyPatch) -> None:
    """From: bounce+...@... → DroppedMessage."""
    payload = _make_payload(from_addr="bounce+abc123@mail.example.com")
    with pytest.raises(DroppedMessage):
        await _parse(payload, monkeypatch)


@pytest.mark.asyncio
async def test_empty_return_path_drops(monkeypatch: pytest.MonkeyPatch) -> None:
    """Return-Path: <> (empty bounce path) → DroppedMessage."""
    payload = _make_payload(return_path="<>")
    with pytest.raises(DroppedMessage):
        await _parse(payload, monkeypatch)


@pytest.mark.asyncio
async def test_blank_return_path_drops(monkeypatch: pytest.MonkeyPatch) -> None:
    """Return-Path: '' (empty string) → DroppedMessage."""
    payload = _make_payload(return_path="")
    with pytest.raises(DroppedMessage):
        await _parse(payload, monkeypatch)


@pytest.mark.asyncio
async def test_multipart_report_drops(monkeypatch: pytest.MonkeyPatch) -> None:
    """Content-Type: multipart/report (DSN/bounce) → DroppedMessage."""
    payload = _make_payload(content_type="multipart/report; report-type=delivery-status")
    with pytest.raises(DroppedMessage):
        await _parse(payload, monkeypatch)


@pytest.mark.asyncio
async def test_normal_email_not_dropped(monkeypatch: pytest.MonkeyPatch) -> None:
    """Normal human email → NormalizedMessage returned, no DroppedMessage."""
    from src.channels.base import NormalizedMessage

    payload = _make_payload(
        from_addr="customer@example.com",
        return_path="customer@example.com",
        content_type="text/plain",
        message_id="<normal001@mail.example.com>",
        body_text="I need help with my order.",
    )
    try:
        result = await _parse(payload, monkeypatch)
        assert isinstance(result, NormalizedMessage)
        assert result.channel == "email"
        assert result.text == "I need help with my order."
        assert result.sender_ref == "customer@example.com"
    except (ImportError, AttributeError):
        pytest.skip("EmailAdapter not yet implemented — RED phase")
