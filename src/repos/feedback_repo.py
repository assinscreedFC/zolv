"""Repository feedback_logs — création et récupération des corrections opérateur (LEARN-01).

Conventions :
- Aucun commit ici — la transaction est gérée par l'appelant (router / job Arq).
- flush() après add() pour récupérer l'id généré côté serveur (UUID gen_random_uuid).
- PII (original_question, corrected_answer) jamais loggé (T-12-02).
"""
from __future__ import annotations

import logging
import uuid

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from src.models.feedback_log import FeedbackLog
from src.models.message import Message

logger = logging.getLogger(__name__)


async def get_first_user_question(
    session: AsyncSession,
    conversation_id: uuid.UUID,
) -> str | None:
    """Retourne le contenu du premier message utilisateur de la conversation.

    Récupère le Message(role='user') le plus ancien (created_at ASC).
    Utilisé pour remplir original_question dans feedback_logs (LEARN-01).

    Args:
        session: Session SQLAlchemy — pas de commit.
        conversation_id: UUID de la conversation cible.

    Returns:
        Contenu du premier message utilisateur, ou None si absent.
    """
    result = await session.execute(
        select(Message.content)
        .where(
            Message.conversation_id == conversation_id,
            Message.role == "user",
        )
        .order_by(Message.created_at.asc())
        .limit(1)
    )
    return result.scalar_one_or_none()


async def create_feedback_log(
    session: AsyncSession,
    conversation_id: uuid.UUID,
    original_question: str,
    corrected_answer: str,
) -> FeedbackLog:
    """Crée un feedback_log en statut pending (LEARN-01).

    Le row est flushed (pas committed) pour que l'id soit disponible immédiatement
    (utile pour l'enqueue du gate job en Plan 02 dans la même transaction).
    L'appelant est responsable du commit.

    PII : ne jamais logger original_question ni corrected_answer (T-12-02).

    Args:
        session: Session SQLAlchemy — pas de commit.
        conversation_id: UUID de la conversation source.
        original_question: Premier message utilisateur (PII — ne pas logger).
        corrected_answer: Correction soumise par l'opérateur (PII — ne pas logger).

    Returns:
        FeedbackLog flushed avec son id disponible.
    """
    feedback_log = FeedbackLog(
        conversation_id=conversation_id,
        original_question=original_question,
        corrected_answer=corrected_answer,
        status="pending",
    )
    session.add(feedback_log)
    # flush pour obtenir l'id généré côté serveur (Plan 02 — enqueue gate job)
    await session.flush()
    # PII — jamais logger original_question ni corrected_answer (T-12-02)
    logger.info(
        "feedback_log created conversation_id=%s status=pending",
        conversation_id,
    )
    return feedback_log
