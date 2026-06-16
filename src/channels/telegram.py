"""TelegramAdapter — adaptateur canal Telegram via aiogram v3 webhook (CHAN-09).

Inbound  : POST /channels/telegram/webhook avec header X-Telegram-Bot-Api-Secret-Token.
Outbound : Bot.send_message(chat_id=int(external_id), text=...).

Sécurité :
- verify_request : timing-safe compare (hmac.compare_digest) du header
  X-Telegram-Bot-Api-Secret-Token vs CHANNEL_TELEGRAM_SECRET.
  Forged/missing token → 403 avant tout parse (T-09-10).
- PII (chat_id, sender_ref, text) jamais loggués (T-7-09, T-09-12).
- TELEGRAM_BOT_TOKEN via env uniquement — jamais loggué ni inclu dans HTTPException.

Lazy Bot construction : Bot créé à la première utilisation → import safe sans token.
"""
from __future__ import annotations

import hmac
import json
import os
from typing import Any

from aiogram import Bot
from aiogram.types import Update
from fastapi import HTTPException
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from src.channels._db import get_or_create_conversation
from src.channels.base import DroppedMessage, NormalizedMessage
from src.config import settings

# ---------------------------------------------------------------------------
# Session factory — NullPool-patchable par conftest (même pattern que email.py)
# ---------------------------------------------------------------------------

_engine = create_async_engine(str(settings.DATABASE_URL))
async_session_factory = async_sessionmaker(
    _engine, class_=AsyncSession, expire_on_commit=False
)


class TelegramAdapter:
    """Adaptateur canal Telegram — satisfait ChannelAdapter structurellement (sans héritage).

    Auth : timing-safe compare du header X-Telegram-Bot-Api-Secret-Token (T-09-10).
    Parse : Update.model_validate avec context={"bot": bot} requis (aiogram Pitfall 2).
    Reply : Bot.send_message au même chat_id.
    """

    def __init__(self) -> None:
        self._token: str | None = os.environ.get("TELEGRAM_BOT_TOKEN")
        # Lazy — _bot initialisé à None ; construit à la première utilisation
        # pour éviter un appel réseau/erreur token au simple import du module.
        self._bot: Bot | None = None

    @property
    def bot(self) -> Bot:
        """Retourne le Bot aiogram, en le construisant à la première demande."""
        if self._bot is None:
            self._bot = Bot(token=self._token or "")
        return self._bot

    # ------------------------------------------------------------------
    # verify_request — auth token header (T-09-10)
    # ------------------------------------------------------------------

    async def verify_request(self, request: Any) -> bool:
        """Vérifier le header X-Telegram-Bot-Api-Secret-Token par compare_digest.

        Args:
            request: Objet requête avec attribut .headers (dict-like).

        Returns:
            True si le token correspond.

        Raises:
            HTTPException(403): secret non configuré, token absent ou incorrect.
        """
        secret = os.environ.get("CHANNEL_TELEGRAM_SECRET", "")
        if not secret:
            raise HTTPException(status_code=403, detail="Telegram secret not configured")

        received = request.headers.get("X-Telegram-Bot-Api-Secret-Token", "")
        if not hmac.compare_digest(secret.encode(), received.encode()):
            raise HTTPException(status_code=403, detail="Invalid Telegram token")

        return True

    # ------------------------------------------------------------------
    # parse_message — aiogram Update → NormalizedMessage (CHAN-09)
    # ------------------------------------------------------------------

    async def parse_message(self, request: Any, session: Any = None) -> NormalizedMessage:
        """Parser une requête Telegram en NormalizedMessage.

        Utilise Update.model_validate avec context={"bot": bot} (aiogram Pitfall 2 —
        OBLIGATOIRE sinon TypeError dans aiogram v3).

        Drops (DroppedMessage) si :
        - pas de message ni edited_message (ex : channel_post, inline query, etc.)
        - message sans champ text (ex : photo, sticker, document)

        PII (chat_id, sender_ref, text) JAMAIS loggués (T-7-09, T-09-12).

        Args:
            request: Objet requête avec .body() async callable.
            session: Session SQLAlchemy optionnelle (si None, une session est ouverte).

        Returns:
            NormalizedMessage normalisé avec conversation_id résolu.
        """
        raw = await request.body()
        # context={"bot": ...} est REQUIS par aiogram v3 (Pitfall 2 RESEARCH)
        update = Update.model_validate(json.loads(raw), context={"bot": self.bot})

        msg = update.message or update.edited_message
        if msg is None or msg.text is None:
            raise DroppedMessage()

        chat_id = str(msg.chat.id)
        sender_ref = str(msg.from_user.id) if msg.from_user else chat_id

        if session is not None:
            conversation_id = await get_or_create_conversation(session, "telegram", chat_id)
        else:
            async with async_session_factory() as s:
                conversation_id = await get_or_create_conversation(s, "telegram", chat_id)

        return NormalizedMessage(
            conversation_id=conversation_id,
            external_id=chat_id,
            channel="telegram",
            text=msg.text,
            sender_ref=sender_ref,
        )

    # ------------------------------------------------------------------
    # send_reply — répondre au même chat_id (CHAN-09)
    # ------------------------------------------------------------------

    async def send_reply(
        self, external_id: str, text: str, citations: list[dict]
    ) -> None:
        """Poster une réponse au chat_id via Bot.send_message.

        En v0, les citations sont intégrées dans text par l'agent upstream ou ignorées.
        La signature accepte citations pour satisfaire le Protocol ChannelAdapter.

        Args:
            external_id: chat_id Telegram (str) — converti en int pour l'API.
            text: Texte de la réponse.
            citations: Liste de citations RAG (ignorée en v0 plain text).
        """
        await self.bot.send_message(chat_id=int(external_id), text=text)
