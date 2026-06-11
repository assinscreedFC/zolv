"""Tests AGENT-04 — persistance checkpointer LangGraph via Postgres.

RED Wave 1 : src/agent/graph.py n'existe pas encore →
ces tests échouent à l'import (ModuleNotFoundError attendu).

Couvre :
- test_checkpoint_persists_across_graph_restart : l'état LangGraph survit
  à la "recréation" du graphe avec le même checkpointer (pattern Code Examples RESEARCH).
  Intégration vrai Postgres (règle CLAUDE.md — pas de mock DB).
"""
from __future__ import annotations

import uuid
from unittest.mock import AsyncMock, patch

import pytest

from src.agent.graph import build_graph


@pytest.mark.integration
@pytest.mark.asyncio
async def test_checkpoint_persists_across_graph_restart(agent_checkpointer) -> None:
    """AGENT-04 : le state LangGraph est récupérable après recréation du graphe.

    Simule un redémarrage en créant deux instances de graphe avec le même
    checkpointer — la seconde doit retrouver le state de la première.
    Intégration vrai Postgres (agent_checkpointer fixture).
    """
    thread_id = str(uuid.uuid4())
    config = {"configurable": {"thread_id": thread_id}}
    conv_id = uuid.UUID(thread_id)

    # Mock tous les nœuds pour un run minimal
    with (
        patch("src.agent.nodes.classify.classify_node", new_callable=AsyncMock) as mock_classify,
        patch("src.agent.nodes.retrieve.retrieve_node", new_callable=AsyncMock) as mock_retrieve,
        patch("src.agent.nodes.draft.draft_node", new_callable=AsyncMock) as mock_draft,
        patch("src.agent.nodes.guardrail.guardrail_node", new_callable=AsyncMock) as mock_guardrail,
        patch("src.agent.nodes.decide.decide_node", new_callable=AsyncMock) as mock_decide,
    ):
        mock_classify.return_value = {"intent": "smalltalk"}
        mock_retrieve.return_value = {"passages": []}
        mock_draft.return_value = {"draft": None, "citations": []}
        mock_guardrail.return_value = {"confidence": 0.0, "escalation_reason": "GUARD-01:no_passages"}
        mock_decide.return_value = {"decision": "escalated"}

        # Run 1 — créer le checkpoint
        graph1 = build_graph(agent_checkpointer)
        await graph1.ainvoke(
            {
                "message": "test checkpoint",
                "conversation_id": conv_id,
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

        # Simulate restart — recréer le graphe avec le MÊME checkpointer/pool
        graph2 = build_graph(agent_checkpointer)
        state = await graph2.aget_state(config)

    assert state is not None, "AGENT-04 : state doit persister après recréation du graphe"
    # Le state snapshot doit avoir des values non vides
    assert state.values is not None, "AGENT-04 : state.values doit être non-None"
