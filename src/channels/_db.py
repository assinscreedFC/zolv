"""Helpers DB pour la couche channels — get-or-create conversation threading (CHAN-06).

Séparé de base.py pour garder base.py pur (Protocol + dataclass, zéro import DB).
Consommé par Email/Telegram/Slack/WhatsApp adapters dans les Phases 9-11.

Sécurité :
- external_id n'est jamais loggué (peut être PII : email, numéro de téléphone) — T-7-09
- anchor et recipient (adresses email) ne sont jamais loggués — T-7-09
- Lookup via session.get() avec PK — ORM paramétré, zéro interpolation SQL — T-7-04
"""
from __future__ import annotations

import uuid

from sqlalchemy.ext.asyncio import AsyncSession

from src.models.channel_id import ChannelIdMapping
from src.models.conversation import Conversation
from src.models.email_recipient import EmailReplyRecipient


async def get_or_create_conversation(
    session: AsyncSession, channel: str, external_id: str
) -> uuid.UUID:
    """Résoudre (channel, external_id) → conversation_id. Créer si premier contact.

    Clients récurrents : retourne le même conversation_id (CHAN-06).
    Premier contact : crée une Conversation + un mapping ChannelIdMapping atomiquement.

    Args:
        session: Session SQLAlchemy async.
        channel: Nom du canal (ex: "telegram", "email", "widget").
        external_id: Identifiant natif du canal (chat_id, Message-ID, etc.).
                     Jamais loggué — peut être PII (T-7-09).

    Returns:
        UUID de la conversation existante ou nouvellement créée.
    """
    mapping = await session.get(ChannelIdMapping, (channel, external_id))
    if mapping:
        return mapping.conversation_id

    # Premier contact — créer conversation + mapping atomiquement
    conv = Conversation(status="open", channel=channel)
    session.add(conv)
    # flush() pour obtenir conv.id (gen_random_uuid() côté serveur) sans committer
    await session.flush()

    session.add(
        ChannelIdMapping(
            channel=channel,
            external_id=external_id,
            conversation_id=conv.id,
        )
    )
    await session.commit()
    return conv.id


async def set_reply_recipient(
    session: AsyncSession, anchor: str, address: str
) -> None:
    """Persiste l'adresse expéditeur inbound keyed par le thread anchor.

    Upsert par anchor (PK) — last-write-wins pour le même thread.
    Appel dans la même session/transaction que get_or_create_conversation
    → atomicité garantie, race-free par thread anchor.

    Args:
        session: Session SQLAlchemy async partagée (même txn que parse_message).
        anchor: Thread anchor (In-Reply-To si présent, sinon Message-ID).
                PII (adresse email) — jamais loggué (T-7-09).
        address: Adresse expéditeur inbound (NormalizedMessage.sender_ref).
                 PII — jamais loggué (T-7-09).
    """
    existing = await session.get(EmailReplyRecipient, anchor)
    if existing:
        existing.recipient = address
    else:
        session.add(EmailReplyRecipient(anchor=anchor, recipient=address))
    await session.flush()


async def get_reply_recipient(
    session: AsyncSession, anchor: str
) -> str | None:
    """Résoudre le thread anchor → adresse expéditeur inbound pour le To: SMTP.

    Args:
        session: Session SQLAlchemy async.
        anchor: Thread anchor (== NormalizedMessage.external_id).
                PII — jamais loggué (T-7-09).

    Returns:
        Adresse expéditeur inbound, ou None si anchor inconnu.
    """
    row = await session.get(EmailReplyRecipient, anchor)
    return row.recipient if row else None
