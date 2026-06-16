"""WhatsApp channel package — WhatsAppAdapter facade + make_backend factory (CHAN-11, CHAN-12).

Async channel: agent runs in channel_agent_job (Plan 10-01); this adapter is called from worker.

Reply `to` resolution: the recipient phone number (PII) is stored in the EmailReplyRecipient
table keyed by external_id (msg["id"]) during parse_message and retrieved in send_reply.
This is the same race-free, DB-backed pattern as email.py — not an in-process dict.
PII (from phone, external_id) is NEVER logged (T-7-09, T-10-13).

Dual backend (CHAN-12): make_backend() reads WHATSAPP_BACKEND env var.
- cloudapi (default, unset) → CloudApiBackend (Meta Graph API, production)
- wppconnect → WPPConnectBackend (WPPConnect sidecar, dev/demo only)
Zero code change required to switch backends — env var only.
"""
from __future__ import annotations

import hashlib
import hmac
import json
import os
from typing import Any

from fastapi import HTTPException
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from src.channels._db import (
    get_or_create_conversation,
    get_reply_recipient,
    set_reply_recipient,
)
from src.channels.base import DroppedMessage, NormalizedMessage
from src.channels.security import verify_webhook
from src.channels.whatsapp._backend import WhatsAppBackend
from src.config import settings

# ---------------------------------------------------------------------------
# Session factory — NullPool-patchable by conftest (same pattern as telegram.py)
# ---------------------------------------------------------------------------

_engine = create_async_engine(str(settings.DATABASE_URL))
async_session_factory = async_sessionmaker(
    _engine, class_=AsyncSession, expire_on_commit=False
)


# ---------------------------------------------------------------------------
# make_backend factory — CHAN-12: env-driven, zero code change to switch
# ---------------------------------------------------------------------------


def make_backend() -> "WhatsAppBackend":
    """Select and instantiate the WhatsApp send backend from WHATSAPP_BACKEND env var.

    Default: 'cloudapi' (Meta Cloud API, production-ready).
    Alternative: 'wppconnect' (WPPConnect sidecar, dev/demo only — high ban risk).
    Lazy imports prevent ImportError when a backend's optional deps are absent.

    Returns:
        An instance satisfying the WhatsAppBackend Protocol.
    """
    backend = os.environ.get("WHATSAPP_BACKEND", "cloudapi")
    if backend == "wppconnect":
        from .wppconnect import WPPConnectBackend  # noqa: PLC0415

        return WPPConnectBackend()
    from .cloudapi import CloudApiBackend  # noqa: PLC0415

    return CloudApiBackend()


# ---------------------------------------------------------------------------
# WhatsAppAdapter — CHAN-11
# ---------------------------------------------------------------------------


class WhatsAppAdapter:
    """WhatsApp channel adapter — satisfies ChannelAdapter structurally (no inheritance).

    verify_challenge : GET hub.challenge verification (timing-safe compare_digest).
    verify_request   : POST X-Hub-Signature-256 HMAC via verify_webhook() helper (T-10-11).
    parse_message    : Cloud API payload parse; drops status updates + non-text (T-10-14).
    send_reply       : Resolves recipient phone via DB store; delegates to env-selected backend.

    Backend selection: make_backend() reads WHATSAPP_BACKEND — cloudapi default, wppconnect
    for dev/demo (CHAN-12). Switch is env-only — zero code change.
    """

    def __init__(self) -> None:
        self._backend: WhatsAppBackend = make_backend()

    # ------------------------------------------------------------------
    # verify_challenge — GET hub.challenge (T-10-12)
    # ------------------------------------------------------------------

    async def verify_challenge(self, request: Any) -> str:
        """Verify Meta's GET hub.challenge handshake and return the challenge value.

        Uses hmac.compare_digest for timing-safe comparison of hub.verify_token.
        Token mismatch → 403 fail-closed (T-10-12).

        Args:
            request: Request-like object with .query_params mapping.

        Returns:
            hub.challenge string (plain text) to return to Meta.

        Raises:
            HTTPException 403 if hub.mode != 'subscribe' or token mismatch.
        """
        mode: str = request.query_params.get("hub.mode", "")
        token: str | None = request.query_params.get("hub.verify_token")
        challenge: str = request.query_params.get("hub.challenge", "")
        expected: str = os.environ.get("WHATSAPP_VERIFY_TOKEN", "")

        if mode == "subscribe" and hmac.compare_digest(token or "", expected):
            return challenge
        raise HTTPException(status_code=403, detail="Invalid verify token")

    # ------------------------------------------------------------------
    # verify_request — POST X-Hub-Signature-256 HMAC (T-10-11)
    # ------------------------------------------------------------------

    async def verify_request(self, request: Any) -> bool:
        """Verify the HMAC-SHA256 signature on inbound POST webhook.

        Delegates to verify_webhook(request, channel='whatsapp') which reads
        CHANNEL_WHATSAPP_SECRET and verifies X-Hub-Signature-256 header.
        403 fail-closed on missing secret, missing header, or digest mismatch (T-10-11).

        Args:
            request: FastAPI Request — body consumed here (idempotent via cache).

        Returns:
            True if signature is valid.

        Raises:
            HTTPException 403 on any verification failure.
        """
        await verify_webhook(request, channel="whatsapp")
        return True

    # ------------------------------------------------------------------
    # parse_message — Cloud API payload parse (CHAN-11)
    # ------------------------------------------------------------------

    async def parse_message(
        self, request: Any, session: AsyncSession | None = None
    ) -> NormalizedMessage:
        """Parse an inbound WhatsApp Cloud API webhook payload.

        Drops status updates (messages == []) and non-text messages (type != 'text').
        Stores the sender phone keyed by external_id (msg id) for send_reply resolution.
        PII (from phone, external_id) NEVER logged (T-7-09, T-10-13).

        Args:
            request: Request-like object with .body() async callable.
            session: Optional AsyncSession (injected in tests to avoid real DB).

        Returns:
            NormalizedMessage with channel='whatsapp', external_id=msg['id'].

        Raises:
            DroppedMessage: If status update (messages==[]) or non-text message type.
        """
        raw = await request.body()
        value = json.loads(raw)["entry"][0]["changes"][0]["value"]
        messages = value.get("messages", [])

        if not messages:
            raise DroppedMessage()  # status update / read receipt (T-10-14)

        msg = messages[0]
        if msg.get("type") != "text":
            raise DroppedMessage()  # image/audio/etc. — CHAN-14 deferred

        external_id: str = msg["id"]        # unique per message — never log
        from_phone: str = msg["from"]       # sender phone — PII, never log
        text: str = msg["text"]["body"]

        # Resolve conversation + store reply recipient in same session (email pattern)
        if session is not None:
            conversation_id = await get_or_create_conversation(session, "whatsapp", external_id)
            await set_reply_recipient(session, external_id, from_phone)
        else:
            async with async_session_factory() as s:
                conversation_id = await get_or_create_conversation(s, "whatsapp", external_id)
                await set_reply_recipient(s, external_id, from_phone)

        return NormalizedMessage(
            conversation_id=conversation_id,
            external_id=external_id,
            channel="whatsapp",
            text=text,
            sender_ref=from_phone,  # PII — never logged (T-7-09)
        )

    # ------------------------------------------------------------------
    # send_reply — resolve recipient + delegate to backend (CHAN-11)
    # ------------------------------------------------------------------

    async def send_reply(
        self, external_id: str, text: str, citations: list[dict]
    ) -> None:
        """Send reply via the env-selected backend.

        Resolves the recipient phone from the DB store (set during parse_message).
        Delegates to self._backend.send_text(to, text).
        citations ignored in v0 (WhatsApp plain text only).

        Args:
            external_id: msg['id'] used as key in the recipient store.
            text: Reply text to send.
            citations: RAG citations (ignored in v0).

        Raises:
            RuntimeError: If no recipient found for this external_id.
        """
        async with async_session_factory() as s:
            to = await get_reply_recipient(s, external_id)

        if to is None:
            raise RuntimeError(
                "No WhatsApp reply recipient for this message id"
            )  # never send to wrong/empty To

        await self._backend.send_text(to, text)  # to is PII — backend must not log it
