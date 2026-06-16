"""Nœud decide — décision seuil + escalade + mise à jour conversation (AGENT-03).

Tranche la décision finale :
- smalltalk → escalated (SMALLTALK:no_kb_answer)
- confidence >= settings.CONFIDENCE_THRESHOLD → auto_sent
- sinon → escalated + reason

Met à jour conversation.status et conversation.draft via session SQLAlchemy.
Log structuré sans PII (Pitfall 6 RESEARCH, T-04-06) :
JAMAIS logger message ni draft — uniquement intent/confidence/decision/citations.
"""
from __future__ import annotations

import json
import logging

from sqlalchemy import update
from sqlalchemy.ext.asyncio import AsyncSession

from src.agent.state import AgentState
from src.config import settings
from src.models.conversation import Conversation
from src.models.system_config import get_auto_send_threshold

logger = logging.getLogger(__name__)


async def decide_node(state: AgentState, session: AsyncSession) -> dict:
    """Tranche la décision finale et met à jour la conversation en DB (AGENT-03).

    Args:
        state: AgentState complet après guardrail_node.
        session: Session SQLAlchemy async injectée via functools.partial.

    Returns:
        dict partiel {"decision": str} — "auto_sent" | "escalated".
    """
    confidence: float = state.get("confidence") or 0.0
    intent: str | None = state.get("intent")
    draft: str | None = state.get("draft")
    escalation_reason: str | None = state.get("escalation_reason")

    # Cas smalltalk : court-circuitage KB → escalade directe
    if intent == "smalltalk":
        decision = "escalated"
        reason: str | None = "SMALLTALK:no_kb_answer"
    elif confidence >= await get_auto_send_threshold(session):  # LEARN-04 : seuil live
        decision = "auto_sent"
        reason = None
    else:
        decision = "escalated"
        reason = escalation_reason or "LOW_CONFIDENCE"

    # Mise à jour de la conversation en DB (AGENT-03, AGENT-04)
    # UPDATE direct via Core SQL — évite les problèmes d'identité ORM et de greenlet
    # cross-loop dans les tests d'intégration NullPool + asyncpg (Rule 1 - Bug).
    # confidence persistée uniquement sur auto_sent — source de données EWMA (LEARN-03).
    await session.execute(
        update(Conversation)
        .where(Conversation.id == state["conversation_id"])
        .values(
            status=decision,
            draft=draft,
            confidence=(confidence if decision == "auto_sent" else None),
        )
    )
    await session.flush()

    # Log structuré SANS PII (Pitfall 6 — RGPD, T-04-06)
    # JAMAIS logger state["message"] ni state["draft"]
    logger.info(json.dumps({
        "event": "agent_decision",
        "conversation_id": str(state["conversation_id"]),
        "intent": intent,
        "decision": decision,
        "confidence": round(confidence, 4),
        "reason": reason,
        "citations": state.get("citations"),
    }))

    return {"decision": decision}
