"""Tests RED pour src.agent.streaming.run_agent_stream — CHAN-02.

Ces tests échouent à l'import tant que src/agent/streaming.py n'existe pas (Wave 2).
build_graph et get_checkpointer sont mockés pour ne pas appeler le LLM réel.
"""
from __future__ import annotations

import uuid
from unittest.mock import AsyncMock, MagicMock

import pytest


# ---------------------------------------------------------------------------
# Helpers mock
# ---------------------------------------------------------------------------

def _make_mock_graph(events: list[tuple[str, dict]]):
    """Retourne un objet dont astream est un async generator yieldant les events fournis."""

    async def _astream(*args, **kwargs):
        for mode, chunk in events:
            yield mode, chunk

    graph = MagicMock()
    graph.astream = _astream
    return graph


# ---------------------------------------------------------------------------
# Tests run_agent_stream
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_stream_yields_tokens(monkeypatch) -> None:
    """run_agent_stream yield au moins un dict {"type": "token"}."""
    from src.agent.streaming import run_agent_stream
    import src.agent.streaming as streaming_mod
    import src.agent.checkpointer as _checkpointer_mod

    mock_graph = _make_mock_graph([
        ("custom", {"type": "status", "step": "classify", "label": "Analyse…"}),
        ("custom", {"type": "token", "delta": "Bonjour"}),
        ("values", {"decision": "auto_sent", "confidence": 0.92}),
    ])

    monkeypatch.setattr(streaming_mod, "build_graph", lambda *a, **kw: mock_graph)
    monkeypatch.setattr(
        _checkpointer_mod, "get_checkpointer", AsyncMock(return_value=MagicMock())
    )

    conv_id = uuid.uuid4()
    session = MagicMock(commit=AsyncMock())
    events = []
    async for event in run_agent_stream("Bonjour", conv_id, session):
        events.append(event)

    token_events = [e for e in events if e.get("type") == "token"]
    assert token_events, f"Aucun event token reçu. Events: {events}"


@pytest.mark.asyncio
async def test_stream_yields_done(monkeypatch) -> None:
    """run_agent_stream yield un event terminal type ∈ {done, escalated}."""
    from src.agent.streaming import run_agent_stream
    import src.agent.streaming as streaming_mod
    import src.agent.checkpointer as _checkpointer_mod

    mock_graph = _make_mock_graph([
        ("custom", {"type": "token", "delta": "X"}),
        ("custom", {"type": "done", "auto_sent": True, "confidence": 0.92, "citations": []}),
    ])

    monkeypatch.setattr(streaming_mod, "build_graph", lambda *a, **kw: mock_graph)
    monkeypatch.setattr(
        _checkpointer_mod, "get_checkpointer", AsyncMock(return_value=MagicMock())
    )

    conv_id = uuid.uuid4()
    session = MagicMock()
    events = []
    async for event in run_agent_stream("test", conv_id, session):
        events.append(event)

    terminal_events = [e for e in events if e.get("type") in ("done", "escalated")]
    assert terminal_events, f"Aucun event terminal reçu. Events: {events}"


@pytest.mark.asyncio
async def test_stream_error_yields_error_event(monkeypatch) -> None:
    """Si astream lève une exception, run_agent_stream yield {"type": "error", ...}."""
    from src.agent.streaming import run_agent_stream
    import src.agent.streaming as streaming_mod
    import src.agent.checkpointer as _checkpointer_mod

    async def _astream_raises(*args, **kwargs):
        raise RuntimeError("LLM unavailable")
        yield  # rend la fonction un generator

    mock_graph = MagicMock()
    mock_graph.astream = _astream_raises

    monkeypatch.setattr(streaming_mod, "build_graph", lambda *a, **kw: mock_graph)
    monkeypatch.setattr(
        _checkpointer_mod, "get_checkpointer", AsyncMock(return_value=MagicMock())
    )

    conv_id = uuid.uuid4()
    session = MagicMock()
    events = []
    async for event in run_agent_stream("test", conv_id, session):
        events.append(event)

    error_events = [e for e in events if e.get("type") == "error"]
    assert error_events, f"Aucun event error reçu après exception. Events: {events}"
    assert "message" in error_events[0], "L'event error doit contenir un champ 'message'"


@pytest.mark.asyncio
async def test_stream_escalated_contains_conversation_id(monkeypatch) -> None:
    """BUG-2 guard : l'event escalated doit contenir conversation_id.

    En mode 1-modèle (RERANK_ENABLED=false), toutes les réponses escaladent.
    Le widget doit pouvoir persister le conv_id en localStorage même sur escalade.
    """
    from src.agent.streaming import run_agent_stream
    import src.agent.streaming as streaming_mod
    import src.agent.checkpointer as _checkpointer_mod

    # Graphe qui produit decision="escalated" via values state
    mock_graph = _make_mock_graph([
        ("custom", {"type": "status", "step": "classify", "label": "Analyse…"}),
        ("values", {"decision": "escalated", "confidence": 0.1}),
    ])

    monkeypatch.setattr(streaming_mod, "build_graph", lambda *a, **kw: mock_graph)
    monkeypatch.setattr(
        _checkpointer_mod, "get_checkpointer", AsyncMock(return_value=MagicMock())
    )

    conv_id = uuid.uuid4()
    session = MagicMock()
    session.commit = AsyncMock()
    events = []
    async for event in run_agent_stream("test", conv_id, session):
        events.append(event)

    escalated_events = [e for e in events if e.get("type") == "escalated"]
    assert escalated_events, f"Aucun event escalated reçu. Events: {events}"
    assert escalated_events[0].get("conversation_id") == str(conv_id), (
        f"L'event escalated doit contenir conversation_id={conv_id}. "
        f"Obtenu: {escalated_events[0]}"
    )


# ---------------------------------------------------------------------------
# Garde-fou : un brouillon escaladé ne part jamais chez le client
# ---------------------------------------------------------------------------

async def _collect_stream(monkeypatch, graph_events: list[tuple[str, dict]]) -> list[dict]:
    from src.agent.streaming import run_agent_stream
    import src.agent.streaming as streaming_mod
    import src.agent.checkpointer as _checkpointer_mod

    monkeypatch.setattr(streaming_mod, "build_graph", lambda *a, **kw: _make_mock_graph(graph_events))
    monkeypatch.setattr(
        _checkpointer_mod, "get_checkpointer", AsyncMock(return_value=MagicMock())
    )
    session = MagicMock(commit=AsyncMock())
    return [event async for event in run_agent_stream("Délai ?", uuid.uuid4(), session)]


@pytest.mark.asyncio
async def test_stream_withholds_draft_tokens_when_escalated(monkeypatch) -> None:
    """Confiance sous le seuil → escalade : aucun token du brouillon n'atteint le client."""
    events = await _collect_stream(monkeypatch, [
        ("custom", {"type": "status", "step": "classify", "label": "Analyse…"}),
        ("custom", {"type": "token", "delta": "Vous avez"}),
        ("custom", {"type": "token", "delta": " 30 jours."}),
        ("values", {"decision": "escalated", "confidence": 0.73}),
    ])

    assert [e for e in events if e.get("type") == "token"] == []
    assert events[-1]["type"] == "escalated"
    assert any(e.get("type") == "status" for e in events)


@pytest.mark.asyncio
async def test_stream_releases_draft_tokens_before_done_when_auto_sent(monkeypatch) -> None:
    """Confiance au-dessus du seuil → les tokens partent, dans l'ordre, avant l'event done."""
    events = await _collect_stream(monkeypatch, [
        ("custom", {"type": "token", "delta": "Vous avez"}),
        ("custom", {"type": "token", "delta": " 30 jours."}),
        ("values", {"decision": "auto_sent", "confidence": 0.91}),
    ])

    types = [e["type"] for e in events]
    assert types == ["token", "token", "done"]
    assert "".join(e["delta"] for e in events if e["type"] == "token") == "Vous avez 30 jours."
