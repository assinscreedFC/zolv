"""Tests CHAN-04 — ChannelRegistry dispatch par nom de canal."""
from __future__ import annotations

import pytest

from src.channels.base import ChannelAdapter, NormalizedMessage
from src.channels.registry import get, register, register_defaults
from src.channels.widget import WidgetAdapter


# ---------------------------------------------------------------------------
# Inline dummy adapter (jamais dans src/ — uniquement pour les tests)
# ---------------------------------------------------------------------------


class _DummyAdapter:
    """Adaptateur factice satisfaisant le Protocol structurellement."""

    async def verify_request(self, request: object) -> bool:
        return True

    async def parse_message(self, request: object) -> NormalizedMessage:
        import uuid

        return NormalizedMessage(
            conversation_id=uuid.uuid4(),
            external_id="dummy",
            channel="dummy",
            text="dummy",
            sender_ref="dummy",
        )

    async def send_reply(self, external_id: str, text: str, citations: list[dict]) -> None:
        return None


# ---------------------------------------------------------------------------
# Tests
# ---------------------------------------------------------------------------


def test_register_and_get() -> None:
    """register puis get retourne l'instance enregistrée."""
    adapter = _DummyAdapter()
    # Utiliser un nom unique pour éviter collision avec l'état module-level
    register("dummy_test_unique", adapter)
    assert get("dummy_test_unique") is adapter


def test_get_unknown_returns_none() -> None:
    """get sur un nom inconnu retourne None (pas d'exception)."""
    result = get("nonexistent_channel_xyz")
    assert result is None


def test_register_defaults_registers_widget() -> None:
    """register_defaults() enregistre un WidgetAdapter sous la clé 'widget'."""
    register_defaults()
    adapter = get("widget")
    assert adapter is not None
    assert isinstance(adapter, WidgetAdapter)
    assert isinstance(adapter, ChannelAdapter)


def test_dummy_adapter_satisfies_protocol() -> None:
    """L'adaptateur inline de test satisfait aussi le Protocol."""
    assert isinstance(_DummyAdapter(), ChannelAdapter)
