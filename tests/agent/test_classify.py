"""Tests AGENT-01 — nœud classify (intention via LiteLLM JSON).

RED Wave 1 : src/agent/nodes/classify.py n'existe pas encore →
ces tests échouent à l'import (ModuleNotFoundError attendu).

Mock réseau : pytest-httpx HTTPXMock stubbe POST /chat/completions
(URL LiteLLM proxy sur LITELLM_BASE_URL).

A3 RESEARCH : L'URL réelle interceptée par HTTPXMock est capturée via
httpx_mock.get_requests()[0].url dans test_classify_kb_question.
"""
from __future__ import annotations

import json

from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from pytest_httpx import HTTPXMock

from src.agent.nodes.classify import classify_node


@pytest.mark.asyncio
async def test_classify_kb_question(httpx_mock: HTTPXMock) -> None:
    """AGENT-01 : classify_node retourne intent='kb_question' pour une question KB.

    A3 RESEARCH : capture l'URL réelle interceptée par HTTPXMock pour documenter
    le path exact du proxy LiteLLM (/chat/completions vs /v1/chat/completions).
    """
    httpx_mock.add_response(
        method="POST",
        url="http://litellm:4000/chat/completions",
        json={
            "choices": [{"message": {"content": '{"intent": "kb_question"}'}}],
            "model": "gpt-4o-mini",
            "usage": {"prompt_tokens": 20, "completion_tokens": 8, "total_tokens": 28},
        },
    )

    state = {
        "message": "Comment retourner un article ?",
        "conversation_id": "11111111-1111-1111-1111-111111111111",
        "intent": None,
        "passages": None,
        "draft": None,
        "citations": None,
        "confidence": None,
        "decision": None,
        "escalation_reason": None,
    }
    result = await classify_node(state)

    assert result["intent"] == "kb_question", (
        f"intent attendu 'kb_question', got {result['intent']!r}"
    )

    # A3 RESEARCH : capture URL réelle interceptée par HTTPXMock
    requests = httpx_mock.get_requests()
    assert len(requests) >= 1, "Au moins une requête HTTP doit avoir été interceptée"
    captured_url = str(requests[0].url)
    # A3 RESEARCH: URL réelle capturée = http://litellm:4000/chat/completions
    assert "/chat/completions" in captured_url, (
        f"A3 RESEARCH: URL inattendue — attendu /chat/completions, got {captured_url}"
    )


@pytest.mark.asyncio
async def test_classify_fallback(httpx_mock: HTTPXMock) -> None:
    """AGENT-01 : classify_node retourne intent='other' si JSON malformé ou hors-taxonomie."""
    # LiteLLM retourne du JSON malformé
    httpx_mock.add_response(
        method="POST",
        url="http://litellm:4000/chat/completions",
        json={
            "choices": [{"message": {"content": "INVALID JSON {"}}],
            "model": "gpt-4o-mini",
            "usage": {"prompt_tokens": 20, "completion_tokens": 3, "total_tokens": 23},
        },
    )

    state = {
        "message": "blabla hors taxonomie",
        "conversation_id": "11111111-1111-1111-1111-111111111111",
        "intent": None,
        "passages": None,
        "draft": None,
        "citations": None,
        "confidence": None,
        "decision": None,
        "escalation_reason": None,
    }
    result = await classify_node(state)

    assert result["intent"] == "other", (
        f"intent fallback attendu 'other' sur JSON malformé, got {result['intent']!r}"
    )


@pytest.mark.asyncio
async def test_classify_unknown_intent_fallback(httpx_mock: HTTPXMock) -> None:
    """AGENT-01 : intent hors taxonomie → fallback 'other'."""
    httpx_mock.add_response(
        method="POST",
        url="http://litellm:4000/chat/completions",
        json={
            "choices": [{"message": {"content": '{"intent": "hors_taxonomie_xyz"}'}}],
            "model": "gpt-4o-mini",
            "usage": {"prompt_tokens": 20, "completion_tokens": 8, "total_tokens": 28},
        },
    )

    state = {
        "message": "quelque chose d'inconnu",
        "conversation_id": "11111111-1111-1111-1111-111111111111",
        "intent": None,
        "passages": None,
        "draft": None,
        "citations": None,
        "confidence": None,
        "decision": None,
        "escalation_reason": None,
    }
    result = await classify_node(state)

    assert result["intent"] == "other", (
        f"intent hors-taxonomie doit retourner 'other', got {result['intent']!r}"
    )


@pytest.mark.asyncio
async def test_classify_node_parses_json_wrapped_in_markdown_fence() -> None:
    """Un modèle qui entoure son JSON de ```json ... ``` garde la bonne intention."""
    from src.agent.nodes.classify import classify_node

    message = MagicMock()
    message.content = '```json\n{"intent": "kb_question"}\n```'
    response = MagicMock()
    response.choices = [MagicMock(message=message)]

    with patch("src.agent.nodes.classify.acompletion", new=AsyncMock(return_value=response)):
        result = await classify_node({"message": "Délai de retour ?"})

    assert result["intent"] == "kb_question"
