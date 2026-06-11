"""Tests AGENT-02 — graphe LangGraph et routing conditionnel.

RED Wave 1 : src/agent/graph.py n'existe pas encore →
ces tests échouent à l'import (ModuleNotFoundError attendu).

Couvre :
- test_smalltalk_routing : intent=smalltalk → court-circuite retrieve, va à decide.
- test_full_pipeline_routing : intent=kb_question → retrieve → draft → guardrail → decide.
"""
from __future__ import annotations

import uuid
from unittest.mock import AsyncMock, patch

import pytest
from pytest_httpx import HTTPXMock

from src.agent.graph import build_graph


@pytest.mark.asyncio
async def test_smalltalk_routing(agent_checkpointer) -> None:
    """AGENT-02 : intent='smalltalk' court-circuite le retrieval et va directement à decide.

    Vérifie que le graphe n'appelle pas le nœud 'retrieve' pour les smalltalk.
    Le résultat doit contenir decision='escalated' (smalltalk → pas de KB answer).
    """
    graph = build_graph(agent_checkpointer)
    thread_id = str(uuid.uuid4())
    config = {"configurable": {"thread_id": thread_id}}

    # Mock classify → smalltalk, mock decide → escalated directement
    with (
        patch("src.agent.nodes.classify.classify_node", new_callable=AsyncMock) as mock_classify,
        patch("src.agent.nodes.decide.decide_node", new_callable=AsyncMock) as mock_decide,
        patch("src.agent.nodes.retrieve.retrieve_node", new_callable=AsyncMock) as mock_retrieve,
    ):
        mock_classify.return_value = {"intent": "smalltalk"}
        mock_decide.return_value = {"decision": "escalated"}
        mock_retrieve.return_value = {"passages": []}

        result = await graph.ainvoke(
            {
                "message": "Bonjour, comment allez-vous ?",
                "conversation_id": uuid.UUID(thread_id),
                "intent": None,
                "passages": None,
                "draft": None,
                "citations": None,
                "confidence": None,
                "decision": None,
                "escalation_reason": None,
            },
            config=config,
        )

    # Pour smalltalk, retrieve ne doit pas avoir été appelé
    mock_retrieve.assert_not_called()
    assert result.get("decision") == "escalated"


@pytest.mark.asyncio
async def test_full_pipeline_routing(agent_checkpointer, mock_passages) -> None:
    """AGENT-02 : intent='kb_question' → retrieve → draft → guardrail → decide."""
    graph = build_graph(agent_checkpointer)
    thread_id = str(uuid.uuid4())
    config = {"configurable": {"thread_id": thread_id}}

    doc_id = "11111111-1111-1111-1111-111111111111"

    with (
        patch("src.agent.nodes.classify.classify_node", new_callable=AsyncMock) as mock_classify,
        patch("src.agent.nodes.retrieve.retrieve_node", new_callable=AsyncMock) as mock_retrieve,
        patch("src.agent.nodes.draft.draft_node", new_callable=AsyncMock) as mock_draft,
        patch("src.agent.nodes.guardrail.guardrail_node", new_callable=AsyncMock) as mock_guardrail,
        patch("src.agent.nodes.decide.decide_node", new_callable=AsyncMock) as mock_decide,
    ):
        mock_classify.return_value = {"intent": "kb_question"}
        mock_retrieve.return_value = {"passages": mock_passages}
        mock_draft.return_value = {
            "draft": "Vous avez 30 jours pour retourner un article.",
            "citations": [f"{doc_id}:0"],
        }
        mock_guardrail.return_value = {"confidence": 0.924, "citations": [f"{doc_id}:0"]}
        mock_decide.return_value = {"decision": "auto_sent"}

        result = await graph.ainvoke(
            {
                "message": "Quel est le délai de retour ?",
                "conversation_id": uuid.UUID(thread_id),
                "intent": None,
                "passages": None,
                "draft": None,
                "citations": None,
                "confidence": None,
                "decision": None,
                "escalation_reason": None,
            },
            config=config,
        )

    # Pipeline complet : tous les nœuds ont été appelés
    mock_classify.assert_called_once()
    mock_retrieve.assert_called_once()
    mock_draft.assert_called_once()
    mock_guardrail.assert_called_once()
    mock_decide.assert_called_once()
    assert result.get("decision") == "auto_sent"
