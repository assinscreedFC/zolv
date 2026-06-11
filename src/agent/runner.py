"""Point d'entrée réutilisable de l'agent LangGraph (AGENT-02..04).

run_agent() est appelé par POST /admin/agent (Phase 4) et sera réutilisé par Phase 5.
La session SQLAlchemy est fournie par l'appelant et injectée dans le graphe via build_graph.
"""
from __future__ import annotations

from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

import src.agent.checkpointer as _checkpointer_mod
from src.agent.graph import build_graph


async def run_agent(
    message: str,
    conversation_id: UUID,
    session: AsyncSession,
) -> dict:
    """Exécute le graphe LangGraph pour un message et une conversation donnés.

    Args:
        message: Message client entrant.
        conversation_id: UUID de la conversation — utilisé comme thread_id LangGraph
            (persistance checkpointer AGENT-04).
        session: Session SQLAlchemy async — injectée dans retrieve_node et decide_node.

    Returns:
        dict avec les clés : decision, draft, confidence, citations, intent.
    """
    checkpointer = await _checkpointer_mod.get_checkpointer()
    graph = build_graph(checkpointer, session)
    config = {"configurable": {"thread_id": str(conversation_id)}}
    result = await graph.ainvoke(
        {"message": message, "conversation_id": conversation_id},
        config=config,
    )
    return {
        "decision": result.get("decision"),
        "draft": result.get("draft"),
        "confidence": result.get("confidence"),
        "citations": result.get("citations"),
        "intent": result.get("intent"),
    }
