"""Modèle SQLAlchemy ChannelIdMapping — table channel_ids (CHAN-06).

Composite PK (channel, external_id) : O(1) lookup pour clients récurrents.
FK CASCADE vers conversations.id : suppression conversation → nettoyage auto des mappings.
external_id peut être un email, telegram user_id, etc. — jamais loggué (RGPD T-7-09).
"""
from __future__ import annotations

import uuid
from datetime import datetime

import sqlalchemy as sa
from sqlalchemy.orm import Mapped, mapped_column

from src.models import Base


class ChannelIdMapping(Base):
    """Table `channel_ids` — mapping (channel, external_id) → conversation_id."""

    __tablename__ = "channel_ids"

    channel: Mapped[str] = mapped_column(sa.String(20), primary_key=True)
    external_id: Mapped[str] = mapped_column(sa.Text(), primary_key=True)
    conversation_id: Mapped[uuid.UUID] = mapped_column(
        sa.ForeignKey("conversations.id", ondelete="CASCADE"), nullable=False
    )
    created_at: Mapped[datetime] = mapped_column(
        sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
    )
