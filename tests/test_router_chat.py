"""Tests RED pour POST /chat — CHAN-02 / CHAN-03.

Ces tests échouent à l'import tant que src/routers/chat.py n'existe pas (Wave 2).
run_agent_stream est mocké pour éviter tout appel LLM réel.
"""
from __future__ import annotations

import json

import pytest


# ---------------------------------------------------------------------------
# Fixtures locales
# ---------------------------------------------------------------------------

@pytest.fixture
def mock_stream(monkeypatch):
    """Async generator factice simulant run_agent_stream — status / token / done."""

    async def _mock_stream(*args, **kwargs):
        yield {"type": "status", "step": "classify", "label": "Analyse en cours…"}
        yield {"type": "token", "delta": "Bonjour"}
        yield {"type": "token", "delta": " !"}
        yield {
            "type": "done",
            "auto_sent": True,
            "confidence": 0.92,
            "conversation_id": "00000000-0000-0000-0000-000000000001",
            "citations": [],
        }

    monkeypatch.setattr("src.routers.chat.run_agent_stream", _mock_stream)
    return _mock_stream


# ---------------------------------------------------------------------------
# Tests CHAN-03 — endpoint /chat
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_chat_happy_path_sse(async_client, mock_stream) -> None:
    """POST /chat → 200 avec Content-Type text/event-stream."""
    async with async_client.stream(
        "POST",
        "/chat",
        json={"message": "Quel est le délai de retour ?"},
    ) as response:
        assert response.status_code == 200, (
            f"Attendu 200, obtenu {response.status_code}"
        )
        assert "text/event-stream" in response.headers["content-type"], (
            f"Content-Type doit contenir text/event-stream, obtenu: {response.headers['content-type']}"
        )


@pytest.mark.asyncio
async def test_chat_message_too_long(async_client) -> None:
    """Message > 2000 chars → 422 (protection DoS — CHAN-03)."""
    long_message = "A" * 2001
    response = await async_client.post(
        "/chat",
        json={"message": long_message},
    )
    assert response.status_code == 422, (
        f"Message trop long doit retourner 422, obtenu {response.status_code}"
    )


@pytest.mark.asyncio
async def test_chat_message_empty(async_client) -> None:
    """Message vide → 422 (min_length=1)."""
    response = await async_client.post(
        "/chat",
        json={"message": ""},
    )
    assert response.status_code == 422, (
        f"Message vide doit retourner 422, obtenu {response.status_code}"
    )


@pytest.mark.asyncio
async def test_chat_creates_conversation(async_client, mock_stream) -> None:
    """Sans conversation_id → event done contient un conversation_id non vide."""
    events = []
    async with async_client.stream(
        "POST",
        "/chat",
        json={"message": "Bonjour"},
    ) as response:
        assert response.status_code == 200
        async for line in response.aiter_lines():
            if line.startswith("data:"):
                events.append(json.loads(line[5:].strip()))

    done_events = [e for e in events if e.get("type") == "done"]
    assert done_events, "Aucun event 'done' reçu"
    assert done_events[0].get("conversation_id"), (
        "L'event 'done' doit contenir un conversation_id non vide"
    )


# ---------------------------------------------------------------------------
# Tests CHAN-02 — SSE event sequence
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_chat_sse_event_sequence(async_client, mock_stream) -> None:
    """SSE stream contient au moins un event token et un event done."""
    events = []
    async with async_client.stream(
        "POST",
        "/chat",
        json={"message": "Quel est le délai de retour ?"},
    ) as response:
        assert response.status_code == 200
        assert "text/event-stream" in response.headers["content-type"]
        async for line in response.aiter_lines():
            if line.startswith("data:"):
                events.append(json.loads(line[5:].strip()))

    types = [e["type"] for e in events]
    assert "token" in types, f"Aucun event 'token' dans le flux SSE. Events reçus: {types}"
    assert "done" in types, f"Aucun event 'done' dans le flux SSE. Events reçus: {types}"


@pytest.mark.skip(reason="rate-limit vérifié en intégration Wave 2")
@pytest.mark.asyncio
async def test_chat_rate_limit(async_client) -> None:
    """Après dépassement de la limite, l'endpoint retourne 429."""
    # Test non-déterministe sans slowapi limiter actif en isolation
    # Activé en Wave 2 une fois le router /chat implémenté avec le limiter
    for _ in range(25):
        response = await async_client.post(
            "/chat",
            json={"message": "test"},
        )
    assert response.status_code == 429
