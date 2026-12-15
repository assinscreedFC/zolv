"""Tests pour src.agent.nodes.draft — BUG-1 regression guard.

Vérifie que draft_node :
1. N'émet PAS de tokens JSON bruts ({"draft":..., "citations":...})
2. Émet uniquement le texte du draft parsé mot par mot
3. Retourne le draft propre et les citations extraites
4. Gère le fallback JSON decode error
5. Retourne draft=None si pas de passages
"""
from __future__ import annotations

import json
from unittest.mock import AsyncMock, MagicMock, patch

import pytest


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _make_litellm_chunk(content: str):
    """Simule un chunk LiteLLM streaming."""
    delta = MagicMock()
    delta.content = content
    choice = MagicMock()
    choice.delta = delta
    chunk = MagicMock()
    chunk.choices = [choice]
    return chunk


async def _async_iter(items):
    for item in items:
        yield item


# ---------------------------------------------------------------------------
# Tests BUG-1 : tokens = texte du draft, pas JSON brut
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_draft_node_emits_text_tokens_not_raw_json(monkeypatch) -> None:
    """BUG-1 guard : les tokens SSE émis doivent être du texte, pas du JSON brut.

    Le LLM génère {"draft": "Bonjour le monde", "citations": ["id1"]}.
    Les tokens streamés doivent reconstituer "Bonjour le monde", pas le JSON.
    """
    from src.agent.nodes.draft import draft_node

    draft_text = "Bonjour le monde"
    llm_json_response = json.dumps({"draft": draft_text, "citations": ["doc1:0"]})

    # Simuler les chunks LLM qui émettent le JSON brut token par token
    chunks = [_make_litellm_chunk(c) for c in llm_json_response]

    mock_response = _async_iter(chunks)

    emitted_tokens: list[str] = []

    def capture_writer():
        def writer(event: dict) -> None:
            if event.get("type") == "token":
                emitted_tokens.append(event["delta"])
        return writer

    with patch("src.agent.nodes.draft.acompletion", return_value=mock_response), \
         patch("src.agent.nodes.draft.safe_stream_writer", return_value=capture_writer()):

        state = {
            "message": "Quels sont les délais ?",
            "passages": [{"id": "doc1:0", "text": "Livraison 3-5 jours", "score": 2.5}],
        }
        result = await draft_node(state)

    # Le résultat doit contenir le texte propre, pas le JSON
    assert result["draft"] == draft_text, (
        f"draft doit être le texte propre, obtenu: {result['draft']!r}"
    )
    assert result["citations"] == ["doc1:0"]

    # Les tokens émis doivent reconstituer le texte du draft (pas le JSON brut)
    reconstructed = "".join(emitted_tokens)
    assert reconstructed == draft_text, (
        f"Tokens reconstruits doivent égaler le draft: {reconstructed!r} != {draft_text!r}"
    )

    # Aucun token ne doit contenir d'accolade JSON
    for token in emitted_tokens:
        assert "{" not in token and "}" not in token, (
            f"Token contient du JSON brut: {token!r}"
        )


@pytest.mark.asyncio
async def test_draft_node_no_json_in_tokens_multiword(monkeypatch) -> None:
    """Les tokens sont émis mot par mot depuis le draft parsé."""
    from src.agent.nodes.draft import draft_node

    draft_text = "Les délais de livraison sont de 3 à 5 jours ouvrés."
    llm_json = json.dumps({"draft": draft_text, "citations": ["doc1:0"]})
    chunks = [_make_litellm_chunk(c) for c in llm_json]

    emitted_tokens: list[str] = []

    def capture_writer():
        def writer(event: dict) -> None:
            if event.get("type") == "token":
                emitted_tokens.append(event["delta"])
        return writer

    with patch("src.agent.nodes.draft.acompletion", return_value=_async_iter(chunks)), \
         patch("src.agent.nodes.draft.safe_stream_writer", return_value=capture_writer()):

        result = await draft_node({
            "message": "Quels délais ?",
            "passages": [{"id": "doc1:0", "text": "3-5 jours", "score": 2.5}],
        })

    assert result["draft"] == draft_text
    # Reconstruction par concaténation = texte original
    assert "".join(emitted_tokens) == draft_text


@pytest.mark.asyncio
async def test_draft_node_returns_none_when_no_passages() -> None:
    """Sans passages → draft=None, citations=[], aucun token émis."""
    from src.agent.nodes.draft import draft_node

    with patch("src.agent.nodes.draft.safe_stream_writer", return_value=lambda e: None):
        result = await draft_node({"message": "test", "passages": []})

    assert result["draft"] is None
    assert result["citations"] == []


@pytest.mark.asyncio
async def test_draft_node_fallback_on_json_decode_error(monkeypatch) -> None:
    """Si LLM retourne du texte non-JSON, fallback = contenu brut comme draft."""
    from src.agent.nodes.draft import draft_node

    raw_text = "Désolé, je ne peux pas répondre."
    chunks = [_make_litellm_chunk(c) for c in raw_text]

    emitted_tokens: list[str] = []

    def capture_writer():
        def writer(event: dict) -> None:
            if event.get("type") == "token":
                emitted_tokens.append(event["delta"])
        return writer

    with patch("src.agent.nodes.draft.acompletion", return_value=_async_iter(chunks)), \
         patch("src.agent.nodes.draft.safe_stream_writer", return_value=capture_writer()):

        result = await draft_node({
            "message": "test",
            "passages": [{"id": "doc1:0", "text": "info", "score": 2.5}],
        })

    # Fallback : draft = contenu brut
    assert result["draft"] == raw_text
    assert result["citations"] == []


@pytest.mark.asyncio
async def test_draft_node_null_draft_from_llm(monkeypatch) -> None:
    """LLM retourne {"draft": null, "citations": []} → draft=None."""
    from src.agent.nodes.draft import draft_node

    llm_json = json.dumps({"draft": None, "citations": []})
    chunks = [_make_litellm_chunk(c) for c in llm_json]

    with patch("src.agent.nodes.draft.acompletion", return_value=_async_iter(chunks)), \
         patch("src.agent.nodes.draft.safe_stream_writer", return_value=lambda e: None):

        result = await draft_node({
            "message": "hors-sujet",
            "passages": [{"id": "doc1:0", "text": "info", "score": 2.5}],
        })

    assert result["draft"] is None
    assert result["citations"] == []


# ---------------------------------------------------------------------------
# Robustesse multi-LLM : JSON entouré de balises Markdown, flux vide
# ---------------------------------------------------------------------------

async def _run_draft_with_stream(content_chunks: list[str]) -> tuple[dict, list[str]]:
    from src.agent.nodes.draft import draft_node

    emitted: list[str] = []

    def writer(event: dict) -> None:
        if event.get("type") == "token":
            emitted.append(event["delta"])

    chunks = [_make_litellm_chunk(c) for c in content_chunks]
    with patch("src.agent.nodes.draft.acompletion", return_value=_async_iter(chunks)), \
         patch("src.agent.nodes.draft.safe_stream_writer", return_value=writer):
        result = await draft_node({
            "message": "Délai de retour ?",
            "passages": [{"id": "doc1:0", "text": "30 jours", "score": 2.5}],
        })
    return result, emitted


@pytest.mark.asyncio
async def test_draft_node_parses_json_wrapped_in_markdown_fence() -> None:
    """Gemini renvoie ```json ... ``` : le draft doit être le texte, pas le bloc brut."""
    fenced = '```json\n{"draft": "Tu as 30 jours.", "citations": ["doc1:0"]}\n```'

    result, emitted = await _run_draft_with_stream([fenced[:20], fenced[20:]])

    assert result["draft"] == "Tu as 30 jours."
    assert result["citations"] == ["doc1:0"]
    assert "".join(emitted) == "Tu as 30 jours."


@pytest.mark.asyncio
async def test_draft_node_returns_none_when_stream_is_empty() -> None:
    """Un fournisseur qui renvoie un flux vide sans erreur → draft=None (escalade)."""
    result, emitted = await _run_draft_with_stream(["", ""])

    assert result["draft"] is None
    assert result["citations"] == []
    assert emitted == []
