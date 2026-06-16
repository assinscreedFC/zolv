"""Modèle SQLAlchemy EmailReplyRecipient — table email_reply_recipients (CHAN-07).

Stocke l'adresse expéditeur inbound (To: de la réponse) keyed par thread anchor.
Keyed by the thread anchor (In-Reply-To si présent, sinon Message-ID) — même clé
que NormalizedMessage.external_id, round-trip garantit entre parse_message et send_reply.

anchor et recipient sont des PII (adresses email) — jamais loggués (T-7-09).
"""
from __future__ import annotations

from datetime import datetime

import sqlalchemy as sa
from sqlalchemy.orm import Mapped, mapped_column

from src.models import Base


class EmailReplyRecipient(Base):
    """Table `email_reply_recipients` — mapping anchor → inbound sender address.

    anchor (PK) : thread anchor = In-Reply-To si présent, sinon Message-ID.
                  Même valeur que NormalizedMessage.external_id — PII, jamais loggué.
    recipient   : adresse expéditeur inbound (= NormalizedMessage.sender_ref).
                  Utilisée comme To: dans la réponse SMTP. PII, jamais loggué.
    created_at  : timestamp d'insertion (timezone-aware).
    """

    __tablename__ = "email_reply_recipients"

    anchor: Mapped[str] = mapped_column(
        sa.Text(), primary_key=True
    )  # thread anchor — PII, never logged (T-7-09)
    recipient: Mapped[str] = mapped_column(
        sa.Text(), nullable=False
    )  # inbound sender address — PII, never logged
    created_at: Mapped[datetime] = mapped_column(
        sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
    )
