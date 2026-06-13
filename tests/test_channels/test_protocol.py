"""Tests CHAN-04 — ChannelAdapter Protocol conformance et NormalizedMessage immutabilité."""
from __future__ import annotations

import uuid

import pytest

from src.channels.base import ChannelAdapter, NormalizedMessage
from src.channels.widget import WidgetAdapter


# ---------------------------------------------------------------------------
# Protocol conformance
# ---------------------------------------------------------------------------


def test_widget_adapter_satisfies_protocol() -> None:
    """WidgetAdapter satisfait le Protocol sans en hériter."""
    adapter = WidgetAdapter()
    assert isinstance(adapter, ChannelAdapter)


# ---------------------------------------------------------------------------
# NormalizedMessage immutabilité (T-7-05)
# ---------------------------------------------------------------------------


def test_normalized_message_is_frozen() -> None:
    """Toute mutation de NormalizedMessage lève FrozenInstanceError."""
    msg = NormalizedMessage(
        conversation_id=uuid.uuid4(),
        external_id="ext-001",
        channel="widget",
        text="bonjour",
        sender_ref="anon",
    )
    with pytest.raises(Exception):  # dataclasses.FrozenInstanceError
        msg.text = "modified"  # type: ignore[misc]


# ---------------------------------------------------------------------------
# WidgetAdapter behaviors
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_widget_verify_request_always_true() -> None:
    """verify_request renvoie True quel que soit le type de requête."""
    adapter = WidgetAdapter()
    result = await adapter.verify_request(object())
    assert result is True


@pytest.mark.asyncio
async def test_widget_send_reply_is_noop() -> None:
    """send_reply retourne None et ne lève aucune exception."""
    adapter = WidgetAdapter()
    result = await adapter.send_reply("ext-id", "reply text", [])
    assert result is None


@pytest.mark.asyncio
async def test_widget_parse_message_uses_conversation_id() -> None:
    """parse_message utilise le conversation_id fourni et fixe channel='widget'."""

    class FakeChatRequest:
        def __init__(self, message: str, conversation_id: uuid.UUID | None = None) -> None:
            self.message = message
            self.conversation_id = conversation_id

    conv_id = uuid.uuid4()
    adapter = WidgetAdapter()
    msg = await adapter.parse_message(FakeChatRequest(message="hi", conversation_id=conv_id))

    assert msg.conversation_id == conv_id
    assert msg.channel == "widget"
    assert msg.text == "hi"
    assert msg.sender_ref == "widget-anonymous"
    assert msg.external_id == str(conv_id)


@pytest.mark.asyncio
async def test_widget_parse_message_generates_conv_id_when_absent() -> None:
    """parse_message génère un UUID si conversation_id est None."""

    class FakeChatRequest:
        message = "hello"
        conversation_id = None

    adapter = WidgetAdapter()
    msg = await adapter.parse_message(FakeChatRequest())

    assert isinstance(msg.conversation_id, uuid.UUID)
    assert msg.channel == "widget"
