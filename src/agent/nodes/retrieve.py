"""Nœud retrieve — pipeline RAG hybride + sérialisation JSON-safe (Phase 4).

Appelle src.rag.pipeline.retrieve() et convertit chaque RankedPassage en dict
compatible JSON pour le checkpointer Postgres (Pitfall 2 RESEARCH).

Construction de l'id de citation : f"{document_id}:{chunk_index}"
(RankedPassage n'a pas de champ id natif — voir interfaces 04-02-PLAN.md).
Le champ `score` (logit brut) est conservé pour GUARD-03 compute_confidence.
"""
from __future__ import annotations

import dataclasses
import logging

from src.agent.stream_util import safe_stream_writer
from sqlalchemy.ext.asyncio import AsyncSession

from src.agent.state import AgentState
from src.rag.pipeline import retrieve as rag_retrieve

logger = logging.getLogger(__name__)


async def retrieve_node(state: AgentState, session: AsyncSession) -> dict:
    """Récupère les passages pertinents depuis le pipeline RAG (AGENT-01, GUARD-01).

    Args:
        state: AgentState avec au minimum 'message'.
        session: Session SQLAlchemy async injectée via functools.partial.

    Returns:
        dict partiel {"passages": list[dict]} — passages JSON-sérialisables.
    """
    safe_stream_writer()({"type": "status", "step": "retrieve", "label": "Recherche dans la base de connaissance…"})
    passages_raw = await rag_retrieve(
        session=session,
        query=state["message"],
        top_k=20,
        top_n=5,
    )

    passages_dicts: list[dict] = []
    for p in passages_raw:
        d = dataclasses.asdict(p)
        # UUID → str pour JSON-sérialisation (Pitfall 2)
        d["document_id"] = str(d["document_id"])
        # Construire l'id de citation stable (RankedPassage n'a pas de champ id natif)
        d["id"] = f"{d['document_id']}:{d['chunk_index']}"
        passages_dicts.append(d)

    return {"passages": passages_dicts}
