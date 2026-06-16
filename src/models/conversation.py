"""Modèle SQLAlchemy Conversation — thread LangGraph + état décision agent (AGENT-04, GA1).

Chaque conversation correspond à un thread LangGraph : son `id` (UUID) sert de
`thread_id` au checkpointer AsyncPostgresSaver. Le statut évolue en
{open → auto_sent | escalated} selon la décision du nœud `decide` (GA4).

Le champ `draft` persiste le brouillon généré pour la reprise humaine (Phase 5,
TEXT nullable — Open Question 3 RESEARCH).
"""
from __future__ import annotations

import uuid
from datetime import datetime

from sqlalchemy import DateTime, Float, String, Text, func
from sqlalchemy.orm import Mapped, mapped_column

from src.models import Base


class Conversation(Base):
    """Table `conversations` — une conversation client = un thread LangGraph."""

    __tablename__ = "conversations"

    id: Mapped[uuid.UUID] = mapped_column(
        primary_key=True,
        server_default=func.gen_random_uuid(),
    )
    # status ∈ {open, auto_sent, escalated} (GA1/GA4)
    status: Mapped[str] = mapped_column(
        String(20), nullable=False, default="open"
    )
    channel: Mapped[str] = mapped_column(
        String(20), nullable=False, default="admin"
    )
    # Brouillon généré — persiste pour reprise humaine Phase 5 (GA4)
    draft: Mapped[str | None] = mapped_column(Text, nullable=True)
    # Confidence score au moment de la décision auto_sent (LEARN-03 source de données)
    # Null si décision=escalated ou si la conversation est antérieure à Phase 12.
    confidence: Mapped[float | None] = mapped_column(Float, nullable=True)

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
    updated_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), onupdate=func.now()
    )
