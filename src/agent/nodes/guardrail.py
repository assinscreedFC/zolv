"""Nœud guardrail — checks déterministes GUARD-01/02/03 (Phase 4, GA3).

Ordre des checks (Pattern 6 RESEARCH) :
1. GUARD-01 : passages vides → escalade immédiate
2. GUARD-01 : top sigmoid(score) < RELEVANCE_FLOOR → escalade (hors-contexte)
3. GUARD-01 : draft null (LLM n'a pas trouvé de réponse)
4. GUARD-02 : citations absentes
5. GUARD-02 : toutes citations invalides (IDs inconnus)
6. GUARD-03 : score hybride sur citations valides

Ce nœud est pur et synchrone en termes de logique — async pour uniformité LangGraph.
"""
from __future__ import annotations

from src.agent.guardrails import RELEVANCE_FLOOR, compute_confidence, normalize_citation, sigmoid
from src.agent.stream_util import safe_stream_writer
from src.agent.state import AgentState
from src.config import settings


async def guardrail_node(state: AgentState) -> dict:
    """Applique les garde-fous GUARD-01/02/03 de façon déterministe.

    Args:
        state: AgentState avec 'passages', 'draft', 'citations'.

    Returns:
        dict partiel avec 'confidence' et optionnellement 'escalation_reason'
        ou 'citations' (filtrées sur les ids valides).
    """
    safe_stream_writer()({"type": "status", "step": "guardrail", "label": "Vérification de la réponse…"})
    passages = state.get("passages") or []
    draft = state.get("draft")
    citations = state.get("citations") or []

    # GUARD-01 : aucun passage pertinent récupéré
    if not passages:
        return {"confidence": 0.0, "escalation_reason": "GUARD-01:no_passages"}

    # GUARD-01 : vérification floor pertinence sur le top passage
    top_score = sigmoid(passages[0].get("score", -999.0))
    if top_score < settings.RELEVANCE_FLOOR:
        return {"confidence": 0.0, "escalation_reason": "GUARD-01:low_relevance"}

    # GUARD-01 : draft null → LLM n'a pas pu répondre depuis le contexte
    if not draft:
        return {"confidence": 0.0, "escalation_reason": "GUARD-01:no_draft"}

    # GUARD-02 : citation obligatoire
    if not citations:
        return {"confidence": 0.0, "escalation_reason": "GUARD-02:no_citations"}

    # GUARD-02 : validation des citations — normaliser puis filtrer sur les ids connus
    passage_ids = {p["id"] for p in passages}
    valid_citations = [
        normalize_citation(c) for c in citations
        if normalize_citation(c) in passage_ids
    ]
    if not valid_citations:
        return {"confidence": 0.0, "escalation_reason": "GUARD-02:invalid_citations"}

    # GUARD-03 : score hybride sigmoid sur passages cités valides
    confidence = compute_confidence(passages, valid_citations)
    return {"confidence": confidence, "citations": valid_citations}
