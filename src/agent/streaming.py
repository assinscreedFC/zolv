"""run_agent_stream — async generator d'events SSE pour le canal widget (CHAN-02).

Utilise graph.astream(stream_mode=["values","custom"]) + get_stream_writer() dans
les nœuds pour streamer les tokens LiteLLM et les events de statut sans bypasser
le checkpointer Postgres (AGENT-04 maintenu).

Architecture decision : Pattern 2 RESEARCH — Option A retenue (voir 05-RESEARCH.md).
"""
from __future__ import annotations

import logging
from collections.abc import AsyncGenerator
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

import src.agent.checkpointer as _checkpointer_mod
from src.agent.graph import build_graph

logger = logging.getLogger(__name__)


async def run_agent_stream(
    message: str,
    conversation_id: UUID,
    session: AsyncSession,
) -> AsyncGenerator[dict, None]:
    """Exécute le graphe LangGraph et yield des dicts d'events SSE.

    Les events custom (status, token) sont poussés depuis les nœuds via
    get_stream_writer(). Les events values capturent l'état final pour
    construire l'event terminal (done / escalated).

    Yields:
        {"type": "status", "step": "classify|retrieve|guardrail", "label": "..."}
        {"type": "token", "delta": "..."}
        {"type": "done", "auto_sent": True, "confidence": float,
         "conversation_id": str, "citations": list}
        {"type": "escalated"}
        {"type": "error", "message": "Erreur interne"}

    Note sécurité T-05-10 : en cas d'exception, l'event error ne contient
    jamais de détail technique ou de PII.
    Note historique v0 : stateless par message — ne lit pas la table messages.
    """
    checkpointer = await _checkpointer_mod.get_checkpointer()
    graph = build_graph(checkpointer, session)
    config = {"configurable": {"thread_id": str(conversation_id)}}

    try:
        final_state: dict = {}
        # Les tokens du brouillon sont retenus jusqu'à la décision : un brouillon
        # escaladé (confiance sous le seuil) ne doit jamais atteindre le client.
        held_tokens: list[dict] = []

        async for mode, chunk in graph.astream(
            {"message": message, "conversation_id": conversation_id},
            config=config,
            stream_mode=["values", "custom"],
        ):
            if mode == "custom":
                # Events poussés par get_stream_writer() dans les nœuds
                if isinstance(chunk, dict) and chunk.get("type") == "token":
                    held_tokens.append(chunk)
                else:
                    yield chunk
            elif mode == "values":
                # Capture de l'état final après chaque nœud
                if isinstance(chunk, dict):
                    final_state.update(chunk)

        # Persister les écritures du graphe (decide_node UPDATE status/draft via flush
        # uniquement) — sans ce commit, l'escalade ne remonte jamais dans l'inbox.
        await session.commit()

        # Event terminal selon la décision de decide_node
        decision = final_state.get("decision")
        if decision == "auto_sent":
            for token in held_tokens:
                yield token
            yield {
                "type": "done",
                "auto_sent": True,
                "confidence": final_state.get("confidence", 0.0),
                "conversation_id": str(conversation_id),
                "citations": final_state.get("citations") or [],
            }
        else:
            # escalated ou None (chemin non déterminé)
            # Inclure conversation_id pour que le widget puisse le persister
            # en localStorage même sur escalade (BUG-2 fix).
            yield {"type": "escalated", "conversation_id": str(conversation_id)}

    except Exception:
        logger.exception("run_agent_stream: erreur non-récupérable")
        yield {"type": "error", "message": "Erreur interne"}
