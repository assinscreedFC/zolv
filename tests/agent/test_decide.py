"""Tests AGENT-03 — nœud decide (seuil de confiance + mise à jour conversation).

RED Wave 1 : src/agent/nodes/decide.py n'existe pas encore →
ces tests échouent à l'import (ModuleNotFoundError attendu).

Couvre :
- test_auto_sent : confidence >= 0.85 → decision='auto_sent'
- test_escalade : confidence < 0.85 → decision='escalated' + conversation.status='escalated'
  (intégration vrai Postgres via db_session).
"""
from __future__ import annotations

import uuid
from unittest.mock import AsyncMock, MagicMock

import pytest

from src.agent.nodes.decide import decide_node
from src.config import settings


@pytest.mark.asyncio
async def test_auto_sent() -> None:
    """AGENT-03 : confidence >= CONFIDENCE_THRESHOLD → decision='auto_sent'."""
    assert settings.CONFIDENCE_THRESHOLD == 0.85, "Threshold doit être 0.85 (figé ROADMAP)"

    # Mock session SQLAlchemy (decide_node met à jour la conversation)
    mock_session = AsyncMock()
    mock_session.get = AsyncMock(return_value=None)  # Pas de conversation en DB pour ce test unit

    conv_id = uuid.uuid4()
    state = {
        "message": "Quel est le délai de retour ?",
        "conversation_id": conv_id,
        "intent": "kb_question",
        "passages": [{"id": "11111111-1111-1111-1111-111111111111:0", "score": 2.5, "text": "..."}],
        "draft": "Vous avez 30 jours pour retourner un article.",
        "citations": ["11111111-1111-1111-1111-111111111111:0"],
        "confidence": 0.924,  # > 0.85 → auto_sent
        "decision": None,
        "escalation_reason": None,
    }

    result = await decide_node(state, session=mock_session)

    assert result["decision"] == "auto_sent", (
        f"confidence=0.924 >= threshold=0.85 → 'auto_sent' attendu, got {result['decision']!r}"
    )


@pytest.mark.asyncio
async def test_escalade(db_session, seeded_conversation) -> None:
    """AGENT-03 : confidence < CONFIDENCE_THRESHOLD → decision='escalated' + conversation.status mis à jour.

    Intégration vrai Postgres via db_session (règle CLAUDE.md — pas de mock DB).
    seeded_conversation fournit une conversation réelle en DB.
    """
    from src.models.conversation import Conversation

    conv_id = seeded_conversation  # UUID de la conversation créée en DB

    state = {
        "message": "Je veux retourner un article",
        "conversation_id": conv_id,
        "intent": "kb_question",
        "passages": [{"id": "11111111-1111-1111-1111-111111111111:0", "score": 0.1, "text": "..."}],
        "draft": "Brouillon de réponse incertain.",
        "citations": [],
        "confidence": 0.45,  # < 0.85 → escalated
        "decision": None,
        "escalation_reason": "GUARD-02:no_citations",
    }

    result = await decide_node(state, session=db_session)

    assert result["decision"] == "escalated", (
        f"confidence=0.45 < threshold=0.85 → 'escalated' attendu, got {result['decision']!r}"
    )

    # Vérifie que la conversation en DB a bien été mise à jour
    await db_session.refresh(await db_session.get(Conversation, conv_id))
    conv = await db_session.get(Conversation, conv_id)
    assert conv is not None, "La conversation doit exister en DB"
    assert conv.status == "escalated", (
        f"conversation.status doit être 'escalated', got {conv.status!r}"
    )
