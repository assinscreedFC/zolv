"""EmailAdapter — adaptateur canal email pour Mailgun inbound parse (CHAN-07, CHAN-08).

Inbound : POST /channels/email/webhook (Mailgun inbound-parse webhook).
Outbound : aiosmtplib SMTP relay (BYO credentials via env).

Sécurité :
- verify_request : HMAC-SHA256 Mailgun sur timestamp+token (NON le corps brut).
  verify_webhook() (raw-body HMAC) est incompatible — cet adapter implémente
  son propre verify_request qui réutilise uniquement hmac.compare_digest.
- Loop prevention (CHAN-08) : auto/bounce/noreply/DSN droppés avant tout appel agent.
- PII (from_addr, anchor, recipient, sender_ref) jamais loggués (T-7-09).

Anchor contract (source unique de vérité) :
  anchor = In-Reply-To si présent, sinon Message-ID.
  NormalizedMessage.external_id == anchor.
  Utilisé pour : channel_ids, recipient store, In-Reply-To/References outbound.
"""
from __future__ import annotations

import hashlib
import hmac
import json
import os
import re
from email.message import EmailMessage
from email.utils import make_msgid
from typing import Any

import aiosmtplib
from fastapi import HTTPException
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from src.channels._db import (
    get_or_create_conversation,
    get_reply_recipient,
    set_reply_recipient,
)
from src.channels.base import DroppedMessage, NormalizedMessage
from src.config import settings

# ---------------------------------------------------------------------------
# Session factory — NullPool-patchable par conftest (même pattern que chat.py)
# ---------------------------------------------------------------------------

_engine = create_async_engine(str(settings.DATABASE_URL))
async_session_factory = async_sessionmaker(
    _engine, class_=AsyncSession, expire_on_commit=False
)

# ---------------------------------------------------------------------------
# Module-level constants — no magic numbers, no inline secrets
# ---------------------------------------------------------------------------

_NOREPLY_PATTERN = re.compile(
    r"^(noreply|no-reply|mailer-daemon|postmaster|bounce\+?.*?)@",
    re.IGNORECASE,
)
_DROP_PRECEDENCE = {"bulk", "list", "junk"}


# ---------------------------------------------------------------------------
# Pure helpers (module-level, no side effects)
# ---------------------------------------------------------------------------


def _extract_header_map(headers_array: list[dict]) -> dict[str, str]:
    """Flatten Mailgun Headers array to a dict (last-wins on duplicate names).

    Args:
        headers_array: List of {"Name": ..., "Value": ...} dicts from Mailgun payload.

    Returns:
        Dict mapping header name → header value.
    """
    return {h["Name"]: h["Value"] for h in headers_array}


def _should_drop(
    headers: dict[str, str],
    from_addr: str,
    return_path: str,
    content_type: str,
) -> bool:
    """Return True when this inbound should be dropped (CHAN-08 loop prevention).

    Conditions (any one is sufficient):
    1. Auto-Submitted present and != 'no' (RFC 3834).
    2. Precedence in {bulk, list, junk}.
    3. X-Auto-Response-Suppress present (Exchange/Outlook OOF suppression).
    4. From matches noreply / no-reply / mailer-daemon / postmaster / bounce pattern.
    5. Return-Path empty or '<>' (bounce envelope).
    6. Content-Type contains 'multipart/report' (DSN/bounce report).

    Args:
        headers: Flat header dict from _extract_header_map().
        from_addr: Inbound From address (may be PII — never logged).
        return_path: Inbound Return-Path value.
        content_type: Inbound Content-Type value.

    Returns:
        True if the message should be silently dropped.
    """
    # 1. Auto-Submitted (RFC 3834)
    auto_submitted = headers.get("Auto-Submitted", "")
    if auto_submitted and auto_submitted.lower() != "no":
        return True

    # 2. Precedence bulk / list / junk
    precedence = headers.get("Precedence", "").lower().strip()
    if precedence in _DROP_PRECEDENCE:
        return True

    # 3. X-Auto-Response-Suppress (Exchange OOF)
    if "X-Auto-Response-Suppress" in headers:
        return True

    # 4. Noreply / bounce sender pattern (PII — not logged)
    clean_from = from_addr.strip().lower()
    if _NOREPLY_PATTERN.match(clean_from):
        return True

    # 5. Empty or null Return-Path (bounce envelope)
    rp = return_path.strip()
    if not rp or rp == "<>":
        return True

    # 6. DSN / bounce report
    if "multipart/report" in content_type.lower():
        return True

    return False


def _resolve_anchor(in_reply_to: str, message_id: str) -> str:
    """Resolve the thread anchor — the single key for channel_ids + recipient store.

    anchor = In-Reply-To if set (follow-up reply), else Message-ID (first email).
    Deterministic: two inbounds sharing the same In-Reply-To converge to the same key.

    Args:
        in_reply_to: Inbound In-Reply-To header value (empty string if absent).
        message_id: Inbound Message-ID header value.

    Returns:
        The thread anchor string (PII — never logged).
    """
    return in_reply_to if in_reply_to else message_id


# ---------------------------------------------------------------------------
# EmailAdapter
# ---------------------------------------------------------------------------


class EmailAdapter:
    """Adaptateur canal email — satisfait ChannelAdapter structurellement (sans héritage).

    verify_request : HMAC-SHA256 Mailgun timestamp+token (incompatible avec verify_webhook).
    parse_message  : drop loops, normalise en NormalizedMessage, persiste sender par anchor.
    send_reply     : lookup recipient DB, construit EmailMessage threadé, envoie via aiosmtplib.
    """

    async def verify_request(self, request: Any) -> bool:
        """Vérifier la signature Mailgun inbound (HMAC-SHA256 sur timestamp+token).

        Mailgun inbound sign: HMAC-SHA256(key=CHANNEL_EMAIL_SECRET, msg=f"{timestamp}{token}")
        NOT the raw-body HMAC used by verify_webhook() — incompatible scheme.

        Args:
            request: FastAPI Request — body() consommé ici.

        Returns:
            True si la signature est valide.

        Raises:
            HTTPException 403 si secret absent, ou si le digest ne correspond pas.
        """
        key = os.environ.get("CHANNEL_EMAIL_SECRET")
        if not key:
            raise HTTPException(status_code=403, detail="Email channel secret not configured")

        raw = await request.body()
        data = json.loads(raw)
        sig_data = data.get("signature", {})
        timestamp = sig_data.get("timestamp", "")
        token = sig_data.get("token", "")
        received = sig_data.get("signature", "")

        expected = hmac.new(
            key.encode(),
            f"{timestamp}{token}".encode(),
            hashlib.sha256,
        ).hexdigest()

        if not hmac.compare_digest(expected, received):
            raise HTTPException(status_code=403, detail="Invalid Mailgun signature")

        return True

    async def parse_message(self, request: Any, session: AsyncSession | None = None) -> NormalizedMessage:
        """Parser un inbound Mailgun webhook en NormalizedMessage.

        Drop loops avant tout appel DB/agent (CHAN-08).
        Résout le thread anchor et persiste l'expéditeur dans la même transaction.
        external_id == thread anchor (contrat — jamais le Message-ID brut).

        Args:
            request: FastAPI Request — body() consommé ici.
            session: Session SQLAlchemy async optionnelle (injectée en tests).

        Returns:
            NormalizedMessage avec external_id == thread anchor.

        Raises:
            DroppedMessage si loop/bounce/noreply détecté (router → 200, jamais 4xx).
        """
        raw = await request.body()
        data = json.loads(raw)
        hmap = _extract_header_map(data.get("Headers", []))

        # Gather fields for drop check — PII, never logged
        from_addr = data.get("From") or hmap.get("From", "")
        return_path = hmap.get("Return-Path", "")
        content_type = hmap.get("Content-Type", "")

        # CHAN-08: drop BEFORE any DB / agent / recipient-store call
        if _should_drop(hmap, from_addr, return_path, content_type):
            raise DroppedMessage()

        # Thread anchor resolution — PII, never logged
        message_id = data.get("MessageID") or hmap.get("Message-ID", "")
        in_reply_to = hmap.get("In-Reply-To", "")
        anchor = _resolve_anchor(in_reply_to, message_id)

        text = (
            data.get("stripped-text")
            or data.get("body-plain")
            or data.get("text")
            or ""
        )

        # Use provided session or open one from factory
        if session is not None:
            conversation_id = await get_or_create_conversation(session, "email", anchor)
            await set_reply_recipient(session, anchor, from_addr)
        else:
            async with async_session_factory() as s:
                conversation_id = await get_or_create_conversation(s, "email", anchor)
                await set_reply_recipient(s, anchor, from_addr)

        # CONTRACT: external_id IS the thread anchor (not the raw current Message-ID).
        # On first email: anchor == Message-ID.
        # On follow-up: anchor == In-Reply-To → same key as stored in recipient table.
        return NormalizedMessage(
            conversation_id=conversation_id,
            external_id=anchor,
            channel="email",
            text=text,
            sender_ref=from_addr,  # PII — never logged (T-7-09)
        )

    async def send_reply(
        self, external_id: str, text: str, citations: list[dict]
    ) -> None:
        """Envoyer la réponse agent via SMTP avec threading headers corrects.

        external_id == thread anchor (= clé écrite par parse_message dans recipient store).
        Résolution recipient DB-backed (pas de dict in-process — race-free).
        To: = adresse expéditeur inbound, jamais loggué (PII T-7-09).

        Args:
            external_id: Thread anchor (== NormalizedMessage.external_id == recipient store key).
            text: Texte de la réponse agent.
            citations: Citations RAG (non utilisées en email v0 — texte uniquement).

        Raises:
            RuntimeError si aucun recipient n'est persisté pour cet anchor.
        """
        async with async_session_factory() as s:
            recipient = await get_reply_recipient(s, external_id)

        if recipient is None:
            raise RuntimeError(
                "No reply recipient persisted for this thread anchor"
            )  # never send to a wrong/empty To

        msg = EmailMessage()
        msg["From"] = os.environ["SMTP_FROM"]
        msg["To"] = recipient  # inbound sender, from the DB store — PII, never logged
        msg["Subject"] = "Re: Support"
        msg["Message-ID"] = make_msgid()
        msg["In-Reply-To"] = external_id  # thread anchor (CHAN-07)
        msg["References"] = external_id   # full ancestry starts with the anchor

        msg.set_content(text)

        port = int(os.environ["SMTP_PORT"])
        await aiosmtplib.send(
            msg,
            hostname=os.environ["SMTP_HOST"],
            port=port,
            username=os.environ["SMTP_USER"],
            password=os.environ["SMTP_PASSWORD"],
            use_tls=(port == 465),
            start_tls=(port == 587),
        )
