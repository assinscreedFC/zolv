"""Modèle SQLAlchemy FeedbackLog — log auditable des corrections opérateur (LEARN-01).

Cycle de vie : pending → promoted (gate >= 0.85) | rejected (gate < 0.85).
La correction n'entre jamais directement dans la KB — le gate (Plan 02) est obligatoire.

PII : original_question et corrected_answer jamais loggés (T-12-02).
"""
from __future__ import annotations

import uuid
from datetime import datetime

from sqlalchemy import DateTime, Float, ForeignKey, String, Text, func
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column

from src.models import Base


class FeedbackLog(Base):
    """Table `feedback_logs` — correction opérateur en attente de gate qualité."""

    __tablename__ = "feedback_logs"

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
    # PII — jamais loggé (T-12-02)
    original_question: Mapped[str] = mapped_column(Text, nullable=False)
    # PII — jamais loggé (T-12-02)
    corrected_answer: Mapped[str] = mapped_column(Text, nullable=False)
    # status ∈ {pending, promoted, rejected}
    status: Mapped[str] = mapped_column(
        String(20), nullable=False, default="pending"
    )
    # Score du gate faithfulness (LEARN-02) — null jusqu'à évaluation
    faithfulness_score: Mapped[float | None] = mapped_column(Float, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    # Rempli lors de la promotion en KB (LEARN-02)
    promoted_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
