"""Router admin agent — endpoint POST /admin/agent (AGENT-03).

Protégé par X-Admin-Key timing-safe (T-04-09).
Borne DoS : message limité à 2000 chars (T-04-08, Security V5).
Message client jamais loggé (T-04-10 — anti-PII RGPD).
"""
from __future__ import annotations

import uuid as _uuid_mod
from typing import Optional
from uuid import UUID

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field

from src.agent.runner import run_agent
from src.db import async_session_factory
from src.models.conversation import Conversation
from src.routers.admin_auth import require_admin_key

router = APIRouter(
    prefix="/admin",
    tags=["agent"],
    dependencies=[Depends(require_admin_key)],
)


class AgentRequest(BaseModel):
    """Corps de la requête POST /admin/agent.

    message est borné à 2000 chars maximum (DoS protection T-04-08).
    min_length=1 rejette les messages vides (tokens LLM gaspillés).
    """

    message: str = Field(..., min_length=1, max_length=2000)
    conversation_id: Optional[UUID] = None


@router.post("/agent")
async def run_agent_endpoint(body: AgentRequest) -> dict:
    """Exécute l'agent sur un message et retourne la décision (AGENT-03).

    Crée ou récupère la conversation identifiée par conversation_id.
    Délègue entièrement à run_agent() — thin wrapper.

    Note sécurité : body.message n'est jamais loggé (T-04-10 — anti-PII).
    """
    conv_id = body.conversation_id or _uuid_mod.uuid4()

    async with async_session_factory() as session:
        conv = await session.get(Conversation, conv_id)
        if not conv:
            conv = Conversation(id=conv_id, status="open", channel="admin")
            session.add(conv)
            await session.commit()

        result = await run_agent(body.message, conv_id, session)

    return {**result, "conversation_id": str(conv_id)}
