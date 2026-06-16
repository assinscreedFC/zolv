"""SlackAdapter — adaptateur canal Slack via Events API (CHAN-10).

Inbound  : POST /channels/slack/webhook avec headers X-Slack-Signature + X-Slack-Request-Timestamp.
Outbound : AsyncWebClient.chat_postMessage(channel=..., text=..., thread_ts=...).

Convention external_id : "{channel_id}:{thread_ts}" — encode les deux informations
nécessaires pour répondre dans le bon thread Slack.

Sécurité :
- verify_request : SignatureVerifier.is_valid_request (v0 HMAC sur v0:timestamp:body,
  timestamp window 5 min) — T-10-06, T-10-07.
- parse_message : X-Slack-Retry-Num → DroppedMessage (dedup, évite double-traitement) — T-10-08.
- parse_message : url_verification → SlackChallenge (short-circuit, jamais enqueué) — T-10-08.
- parse_message : bot_id présent → DroppedMessage (anti self-loop) — T-10-10.
- PII (external_id, user, text) jamais loggués — T-10-09, T-7-09.
- SLACK_BOT_TOKEN / CHANNEL_SLACK_SECRET via env uniquement — jamais loggués
  ni inclus dans HTTPException.detail.

Construction lazy du client : AsyncWebClient créé à la première utilisation
→ import safe sans token configuré.
"""
from __future__ import annotations

import json
import os
from typing import Any

from fastapi import HTTPException
from slack_sdk.signature import SignatureVerifier
from slack_sdk.web.async_client import AsyncWebClient
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from src.channels._db import get_or_create_conversation
from src.channels.base import DroppedMessage, NormalizedMessage
from src.config import settings

# ---------------------------------------------------------------------------
# Session factory — NullPool-patchable par conftest (même pattern que telegram.py)
# ---------------------------------------------------------------------------

_engine = create_async_engine(str(settings.DATABASE_URL))
async_session_factory = async_sessionmaker(
    _engine, class_=AsyncSession, expire_on_commit=False
)


# ---------------------------------------------------------------------------
# SlackChallenge — exception dédiée url_verification (Pitfall 2, 10-RESEARCH.md)
# ---------------------------------------------------------------------------


class SlackChallenge(Exception):
    """Raised by parse_message on url_verification payload.

    The router catches this and returns {"challenge": exc.challenge} synchronously
    WITHOUT enqueuing to Arq — url_verification must never be processed as a message.

    Attributes:
        challenge: The challenge string from Slack's url_verification payload.
    """

    def __init__(self, challenge: str) -> None:
        super().__init__("slack url_verification")
        self.challenge = challenge


# ---------------------------------------------------------------------------
# SlackAdapter
# ---------------------------------------------------------------------------


class SlackAdapter:
    """Adaptateur canal Slack — satisfait ChannelAdapter structurellement (sans héritage).

    Auth     : SignatureVerifier.is_valid_request (v0 HMAC, T-10-06/07).
    Parse    : url_verification → SlackChallenge ; retry → DroppedMessage ;
               event_callback message → NormalizedMessage.
    Reply    : AsyncWebClient.chat_postMessage dans le même thread_ts (T-10-08).
    """

    def __init__(self) -> None:
        self._signing_secret: str = os.environ.get("CHANNEL_SLACK_SECRET", "")
        # _verifier est None si secret non configuré → 403 fail-closed (T-10-06)
        self._verifier: SignatureVerifier | None = (
            SignatureVerifier(signing_secret=self._signing_secret)
            if self._signing_secret
            else None
        )
        self._bot_token: str = os.environ.get("SLACK_BOT_TOKEN", "")
        # Lazy — _client initialisé à None ; construit à la première utilisation
        self._client: AsyncWebClient | None = None

    @property
    def client(self) -> AsyncWebClient:
        """Retourne l'AsyncWebClient Slack, en le construisant à la première demande."""
        if self._client is None:
            self._client = AsyncWebClient(token=self._bot_token)
        return self._client

    # ------------------------------------------------------------------
    # verify_request — HMAC v0 (T-10-06, T-10-07)
    # ------------------------------------------------------------------

    async def verify_request(self, request: Any) -> bool:
        """Vérifier la signature Slack via SignatureVerifier (v0 HMAC).

        SignatureVerifier.is_valid_request est sync/CPU-only (HMAC-SHA256 + timestamp check).
        Appel direct sans run_in_executor — safe pour trafic faible à modéré (cf. RESEARCH.md).

        Args:
            request: Objet requête avec .body() async callable et .headers dict-like.

        Returns:
            True si la signature est valide.

        Raises:
            HTTPException(403): secret non configuré, signature absente ou invalide,
                                ou timestamp > 5 min (replay protection T-10-07).
        """
        if self._verifier is None:
            raise HTTPException(status_code=403, detail="Slack secret not configured")

        raw = await request.body()
        headers = dict(request.headers)
        if not self._verifier.is_valid_request(raw, headers):
            raise HTTPException(status_code=403, detail="Invalid Slack signature")
        return True

    # ------------------------------------------------------------------
    # parse_message — Events API → NormalizedMessage (CHAN-10)
    # ------------------------------------------------------------------

    async def parse_message(self, request: Any, session: Any = None) -> NormalizedMessage:
        """Parser un webhook Slack Events API en NormalizedMessage.

        Ordre des vérifications :
        1. X-Slack-Retry-Num header → DroppedMessage (dedup Pitfall 1).
        2. url_verification payload → SlackChallenge (Pitfall 2 — jamais enqueué).
        3. event_callback non-message ou bot → DroppedMessage (T-10-10).
        4. Message valide → NormalizedMessage avec external_id="{channel_id}:{thread_ts}".

        PII (external_id, user, text) JAMAIS loggués (T-10-09, T-7-09).

        Args:
            request: Objet requête avec .body() async callable et .headers dict-like.
            session: Session SQLAlchemy optionnelle (si None, une session est ouverte).

        Returns:
            NormalizedMessage normalisé avec conversation_id résolu.

        Raises:
            DroppedMessage: retry header présent, event non-message, ou bot echo.
            SlackChallenge: payload url_verification détecté.
        """
        # 1. Retry dedup (Pitfall 1) — drop AVANT tout parsing
        if request.headers.get("X-Slack-Retry-Num"):
            raise DroppedMessage()

        raw = await request.body()
        payload = json.loads(raw)

        # 2. url_verification short-circuit (Pitfall 2) — JAMAIS enqueué
        if payload.get("type") == "url_verification":
            raise SlackChallenge(payload.get("challenge", ""))

        event = payload.get("event") or {}

        # 3. Drop non-message events, bot echoes (T-10-10), and empty text
        if event.get("type") != "message" or not event.get("text") or event.get("bot_id"):
            raise DroppedMessage()

        channel_id: str = event["channel"]
        # thread_ts absent pour un message top-level → utiliser ts comme ancre
        thread_ts: str = event.get("thread_ts") or event["ts"]
        external_id: str = f"{channel_id}:{thread_ts}"
        sender_ref: str = event.get("user", "")

        if session is not None:
            conversation_id = await get_or_create_conversation(session, "slack", external_id)
        else:
            async with async_session_factory() as s:
                conversation_id = await get_or_create_conversation(s, "slack", external_id)

        return NormalizedMessage(
            conversation_id=conversation_id,
            external_id=external_id,
            channel="slack",
            text=event["text"],
            sender_ref=sender_ref,
        )

    # ------------------------------------------------------------------
    # send_reply — poster dans le même thread_ts (CHAN-10)
    # ------------------------------------------------------------------

    async def send_reply(
        self, external_id: str, text: str, citations: list[dict]
    ) -> None:
        """Poster une réponse dans le thread Slack via chat_postMessage.

        external_id = "{channel_id}:{thread_ts}" — splitter sur ':' pour récupérer
        les deux parties nécessaires à l'API Slack.

        En v0, les citations sont ignorées (plain text uniquement).
        La signature accepte citations pour satisfaire le Protocol ChannelAdapter.

        Args:
            external_id: Identifiant composé "{channel_id}:{thread_ts}".
            text: Texte de la réponse.
            citations: Liste de citations RAG (ignorée en v0).
        """
        channel_id, thread_ts = external_id.split(":", 1)
        await self.client.chat_postMessage(
            channel=channel_id,
            text=text,
            thread_ts=thread_ts,
        )
