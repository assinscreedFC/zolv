"""Router admin inbox — /admin/inbox (HAND-01, HAND-02).

Liste les conversations escaladées, expose l'historique complet + brouillon,
et permet à un humain de répondre en clôturant la conversation (status=resolved).

Sécurité :
- Protégé par X-Admin-Key timing-safe (T-05-14).
- IDOR mitigé : UUID4 non devinable + liste déjà protégée par auth (T-05-15).
- Borne DoS sur le contenu de la réponse humaine (T-05-16).
- PII (content) jamais loggé (T-05-17).
"""
from __future__ import annotations

import logging
import uuid as _uuid_mod
from uuid import UUID

import sqlalchemy
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import select

from src.channels import registry as channel_registry
from src.channels._db import get_conversation_origin
from src.db import async_session_factory
from src.models.conversation import Conversation
from src.models.message import Message
from src.repos.feedback_repo import create_feedback_log, get_first_user_question
from src.routers.admin_auth import require_admin_key

logger = logging.getLogger(__name__)

router = APIRouter(
    prefix="/admin",
    tags=["inbox"],
    dependencies=[Depends(require_admin_key)],
)


class ReplyRequest(BaseModel):
    """Corps de la requête POST /admin/inbox/{id}/reply.

    content est borné à 5000 chars maximum (DoS protection T-05-16).
    min_length=1 rejette les réponses vides.
    is_correction=True déclenche la capture d'un feedback_log (LEARN-01, opt-in).
    """

    content: str = Field(..., min_length=1, max_length=5000)
    is_correction: bool = False


@router.get("/inbox")
async def list_escalated() -> list[dict]:
    """Liste les conversations avec status=escalated, ordonnées par created_at DESC.

    Retourne : liste de {id, status, created_at}.
    Note sécurité : la liste n'expose pas les contenus messages (PII — T-05-17).
    """
    async with async_session_factory() as session:
        result = await session.execute(
            select(Conversation)
            .where(Conversation.status == "escalated")
            .order_by(Conversation.created_at.desc())
        )
        convs = result.scalars().all()

    return [
        {
            "id": str(c.id),
            "status": c.status,
            "created_at": c.created_at.isoformat(),
        }
        for c in convs
    ]


@router.get("/inbox/{conversation_id}")
async def get_conversation_detail(conversation_id: UUID) -> dict:
    """Retourne l'historique complet + brouillon d'une conversation.

    Retourne : {id, status, draft, messages[{role, content, created_at}]}.
    confidence non persistée en v0 — l'inbox React tolère son absence.
    Lève 404 si la conversation est introuvable.
    """
    async with async_session_factory() as session:
        conv = await session.get(Conversation, conversation_id)
        if conv is None:
            raise HTTPException(status_code=404, detail="Conversation not found")

        result = await session.execute(
            select(Message)
            .where(Message.conversation_id == conversation_id)
            .order_by(Message.created_at.asc())
        )
        msgs = result.scalars().all()

    return {
        "id": str(conv.id),
        "status": conv.status,
        "draft": conv.draft,
        "messages": [
            {
                "role": m.role,
                "content": m.content,
                "created_at": m.created_at.isoformat(),
            }
            for m in msgs
        ],
    }


@router.post("/inbox/{conversation_id}/reply")
async def send_reply(conversation_id: UUID, body: ReplyRequest) -> dict:
    """Persiste la réponse humaine et clôt la conversation (status=resolved).

    Actions :
    1. Ajoute un Message(role='human') dans la conversation.
    2. Passe conversation.status à 'resolved'.
    3. Commit transactionnel — les deux opérations réussissent ou échouent ensemble.

    Note sécurité : body.content n'est jamais loggé (PII — T-05-17).
    Lève 404 si la conversation est introuvable.
    """
    async with async_session_factory() as session:
        conv = await session.get(Conversation, conversation_id)
        if conv is None:
            raise HTTPException(status_code=404, detail="Conversation not found")

        # Persiste la réponse humaine — PII, jamais loggé (T-05-17)
        human_msg = Message(
            conversation_id=conversation_id,
            role="human",
            content=body.content,
        )
        session.add(human_msg)

        # Clôt la conversation
        await session.execute(
            sqlalchemy.update(Conversation)
            .where(Conversation.id == conversation_id)
            .values(status="resolved")
        )

        # LEARN-01 — correction opt-in : crée un feedback_log status=pending.
        # Uniquement si is_correction=True (non-breaking, plain replies inchangées).
        # PII (original_question, corrected_answer) jamais loggé (T-12-02).
        feedback_log_id: str | None = None
        if body.is_correction:
            original_question = await get_first_user_question(session, conversation_id)
            feedback_log = await create_feedback_log(
                session,
                conversation_id=conversation_id,
                original_question=original_question or "",
                corrected_answer=body.content,
            )
            feedback_log_id = str(feedback_log.id)

        # CHAN-13 — origin channel lu dans la même session (avant commit, read pur).
        origin = await get_conversation_origin(session, conversation_id)

        await session.commit()

    # Enqueue gate job AFTER commit so the row is visible to the worker (LEARN-02).
    # Fire-and-forget — never 500 the inbox on enqueue failure.
    if feedback_log_id is not None:
        try:
            from src.eval.llm_judge import _get_or_create_pool

            pool = await _get_or_create_pool()
            await pool.enqueue_job("gate_correction_job", feedback_log_id)
        except Exception:
            pass  # fire-and-forget — jamais bloquer l'inbox (T-12-07)

    # CHAN-13 — deliver the human reply on the customer's origin channel.
    # Non-fatal: the reply is already persisted; channel failure must not 500 the inbox.
    if origin is not None:
        channel_name, ext_id = origin
        adapter = channel_registry.get(channel_name)
        if adapter is not None:
            try:
                await adapter.send_reply(ext_id, body.content, [])
            except Exception:
                # PII (content, ext_id) never logged (T-05-17 / T-10-19)
                logger.warning("escalation dispatch failed channel=%s", channel_name)
    else:
        logger.info("no channel origin for conversation — escalation dispatch skipped")

    return {"status": "resolved"}
