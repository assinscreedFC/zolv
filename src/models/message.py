"""Modèle SQLAlchemy Message — historique conversation + inbox humaine (HAND-01, HAND-02).

Chaque message appartient à une Conversation (FK CASCADE).
role ∈ {user, assistant, human} — documentaire, pas de CHECK constraint.
PII (content) persisté en clair pour l'inbox humaine — jamais loggé (T-05-12).
"""
from __future__ import annotations

import uuid
from datetime import datetime

from sqlalchemy import DateTime, ForeignKey, String, Text, func
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column

from src.models import Base


class Message(Base):
    """Table `messages` — un message dans une conversation client."""

    __tablename__ = "messages"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        primary_key=True,
        server_default=func.gen_random_uuid(),
    )
    conversation_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("conversations.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    # role ∈ {user, assistant, human} — documentaire (pas de CHECK constraint en v0)
    role: Mapped[str] = mapped_column(String(20), nullable=False)
    content: Mapped[str] = mapped_column(Text, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
