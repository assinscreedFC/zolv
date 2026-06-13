"""Regression-guard : /chat route via WidgetAdapter (CHAN-04, Plan 07-04).

Deux tests :
1. test_chat_response_is_sse      — POST /chat retourne 200 text/event-stream (regression SSE)
2. test_widget_adapter_on_chat_path — _widget_adapter est bien un WidgetAdapter et est invoqué
"""
from __future__ import annotations

import pytest

from src.channels.widget import WidgetAdapter


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------

@pytest.fixture
def mock_stream(monkeypatch):
    """Async generator factice — évite tout appel LLM/DB agent réel."""

    async def _mock(message: str, conv_id, session):
        yield {"type": "token", "delta": "ok"}
        yield {
            "type": "done",
            "auto_sent": True,
            "confidence": 0.9,
            "conversation_id": str(conv_id),
            "citations": [],
        }

    monkeypatch.setattr("src.routers.chat.run_agent_stream", _mock)
    return _mock


# ---------------------------------------------------------------------------
# Test 1 : régression SSE — le refactor ne casse pas l'endpoint
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_chat_response_is_sse(async_client, mock_stream) -> None:
    """POST /chat → 200 avec Content-Type text/event-stream (identique à v1.0)."""
    async with async_client.stream(
        "POST",
        "/chat",
        json={"message": "test widget refactor"},
    ) as response:
        assert response.status_code == 200, (
            f"Attendu 200, obtenu {response.status_code}"
        )
        assert "text/event-stream" in response.headers["content-type"], (
            f"Content-Type doit contenir text/event-stream, "
            f"obtenu: {response.headers['content-type']}"
        )


# ---------------------------------------------------------------------------
# Test 2 : WidgetAdapter sur le chemin /chat (CHAN-04 invariant)
# ---------------------------------------------------------------------------

def test_widget_adapter_on_chat_path() -> None:
    """_widget_adapter dans chat.py est bien une instance de WidgetAdapter (CHAN-04).

    Vérifie que le module chat expose _widget_adapter et que c'est bien une
    instance de WidgetAdapter satisfaisant le protocole ChannelAdapter.
    Ce test est un verrou structurel : si quelqu'un retire l'adapter du chemin
    /chat, ce test échoue immédiatement.
    """
    import src.routers.chat as chat_mod

    assert hasattr(chat_mod, "_widget_adapter"), (
        "src.routers.chat doit exposer _widget_adapter (singleton WidgetAdapter)"
    )
    assert isinstance(chat_mod._widget_adapter, WidgetAdapter), (
        f"_widget_adapter doit être une instance de WidgetAdapter, "
        f"obtenu : {type(chat_mod._widget_adapter)}"
    )


@pytest.mark.asyncio
async def test_widget_adapter_parse_message_called(async_client, mock_stream, monkeypatch) -> None:
    """parse_message est effectivement appelé pendant une requête POST /chat.

    Spy sur _widget_adapter.parse_message pour confirmer qu'il est awaité une fois.
    """
    import src.routers.chat as chat_mod

    call_count = 0
    original_parse = chat_mod._widget_adapter.parse_message

    async def spy_parse(request):
        nonlocal call_count
        call_count += 1
        return await original_parse(request)

    monkeypatch.setattr(chat_mod._widget_adapter, "parse_message", spy_parse)

    async with async_client.stream(
        "POST",
        "/chat",
        json={"message": "spy test"},
    ) as response:
        assert response.status_code == 200

    assert call_count == 1, (
        f"_widget_adapter.parse_message doit être appelé exactement 1 fois par requête, "
        f"obtenu : {call_count}"
    )
