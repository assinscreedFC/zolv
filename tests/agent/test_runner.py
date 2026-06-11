"""Tests run_agent() — point d'entrée end-to-end de l'agent (AGENT-01..04).

RED Wave 1 : src/agent/runner.py n'existe pas encore →
ces tests échouent à l'import (ModuleNotFoundError attendu).

Mock réseau LiteLLM via pytest-httpx (classify + draft).
Vrai Postgres via db_session (règle CLAUDE.md — pas de mock DB).
"""
from __future__ import annotations

import json
import uuid
from unittest.mock import AsyncMock, patch

import pytest
from pytest_httpx import HTTPXMock

from src.agent.runner import run_agent


@pytest.mark.asyncio
async def test_run_agent_end_to_end(
    httpx_mock: HTTPXMock,
    db_session,
    agent_checkpointer,
) -> None:
    """Test end-to-end de run_agent : mock LiteLLM classify + draft, vrai Postgres.

    Retourne un dict avec {decision, draft, confidence, citations, intent}.
    """
    doc_id = "11111111-1111-1111-1111-111111111111"

    # Mock classify (LiteLLM → kb_question)
    httpx_mock.add_response(
        method="POST",
        url="http://litellm:4000/chat/completions",
        json={
            "choices": [{"message": {"content": '{"intent": "kb_question"}'}}],
            "model": "gpt-4o-mini",
            "usage": {"prompt_tokens": 20, "completion_tokens": 8, "total_tokens": 28},
        },
    )
    # Mock draft (LiteLLM → réponse avec citation)
    draft_response = json.dumps({
        "draft": "Vous avez 30 jours pour retourner un article.",
        "citations": [f"{doc_id}:0"],
    })
    httpx_mock.add_response(
        method="POST",
        url="http://litellm:4000/chat/completions",
        json={
            "choices": [{"message": {"content": draft_response}}],
            "model": "gpt-4o-mini",
            "usage": {"prompt_tokens": 100, "completion_tokens": 30, "total_tokens": 130},
        },
    )

    # Mock retrieve pour éviter un appel DB réel aux chunks
    mock_passages = [
        {
            "id": f"{doc_id}:0",
            "text": "Notre politique de retour est de 30 jours.",
            "score": 2.5,
            "document_id": doc_id,
            "title": "Politique de retours",
            "source_url": "https://example.com/retours",
            "filename": None,
            "page_no": 1,
            "headings": ["Délai"],
            "chunk_index": 0,
        }
    ]

    conv_id = uuid.uuid4()

    with patch("src.agent.nodes.retrieve.retrieve_node", new_callable=AsyncMock) as mock_retrieve:
        mock_retrieve.return_value = {"passages": mock_passages}

        with patch("src.agent.checkpointer.get_checkpointer", new_callable=AsyncMock) as mock_cp:
            mock_cp.return_value = agent_checkpointer

            result = await run_agent(
                message="Quel est le délai de retour ?",
                conversation_id=conv_id,
                session=db_session,
            )

    assert isinstance(result, dict), f"run_agent doit retourner un dict, got {type(result)}"
    assert "decision" in result, "résultat doit contenir 'decision'"
    assert "draft" in result, "résultat doit contenir 'draft'"
    assert "confidence" in result, "résultat doit contenir 'confidence'"
    assert "citations" in result, "résultat doit contenir 'citations'"
    assert "intent" in result, "résultat doit contenir 'intent'"
    assert result["intent"] == "kb_question"
    assert result["decision"] in ("auto_sent", "escalated")
