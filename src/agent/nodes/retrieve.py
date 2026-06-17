"""Nœud retrieve — pipeline RAG hybride + sérialisation JSON-safe (Phase 4).

Appelle src.rag.pipeline.retrieve() et convertit chaque RankedPassage en dict
compatible JSON pour le checkpointer Postgres (Pitfall 2 RESEARCH).

Construction de l'id de citation : f"{document_id}:{chunk_index}"
(RankedPassage n'a pas de champ id natif — voir interfaces 04-02-PLAN.md).
Le champ `score` (logit brut) est conservé pour GUARD-03 compute_confidence.
"""
from __future__ import annotations

import asyncio
import dataclasses
import logging

from src.agent.stream_util import safe_stream_writer
from sqlalchemy.ext.asyncio import AsyncSession

from src.agent.state import AgentState
from src.integrations.shopify import build_enrichment_passage, fetch_order_facts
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

    # Enrichissement Shopify (Phase 11 — SHOP-01/02). Uniquement pour les intents
    # commande/retour. Lancé en parallèle du RAG (I/O indépendantes) pour éviter
    # d'ajouter SHOPIFY_TIMEOUT en série sur le hot path commande/retour.
    intent = state.get("intent")
    shopify_task = (
        asyncio.ensure_future(fetch_order_facts(state["message"]))
        if intent in ("order_status", "return")
        else None
    )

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

    # fetch_order_facts ne lève jamais et renvoie None sur échec (timeout, identifiants
    # manquants, connecteur désactivé) → fallback RAG (SHOP-04).
    # Le passage est PRÉFIXÉ (pas appended) pour rester passages[0] (score 3.0 →
    # sigmoid 0.952 > RELEVANCE_FLOOR) et être cité par draft_node (Pitfall 4).
    # Aucune PII n'entre dans state : build_enrichment_passage ne contient que des
    # champs non-PII (SHOP-03). Le retour reste {"passages": ...} uniquement.
    if shopify_task is not None:
        try:
            facts = await shopify_task
            if facts is not None:
                passages_dicts = [build_enrichment_passage(facts)] + passages_dicts
        except Exception:
            logger.warning("retrieve_node: enrichissement Shopify ignoré", exc_info=True)
            # SHOP-04 : jamais de propagation — passages RAG restent disponibles

    return {"passages": passages_dicts}
