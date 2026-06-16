"""Router /channels/{name}/webhook — CHAN-05 / Plan 09-01 + Plan 10-01.

Dispatch générique par adaptateur : chaque canal gère sa propre authentification
via adapter.verify_request(request) (plus de verify_webhook() hardcodé).

Ordre strict POST (T-09-01, T-09-02) :
1. Registry lookup → 404 si canal inconnu (AVANT tout auth).
2. adapter.verify_request(request) → chaque adapter lève HTTPException(403) si échec.
3. adapter.parse_message(request) → DroppedMessage → 200 dropped (T-09-03, jamais 4xx).
4a. Canal async (slack/whatsapp) → enqueue channel_agent_job → 200 "accepted" (Plan 10-01).
4b. Canal sync (email/telegram) → run_agent + send_reply → 200 "ok" (Phase 9 path).

GET /channels/{name}/webhook → délégué à adapter.verify_challenge() ou 404 (WhatsApp hub.challenge).

Sécurité (T-09-04) : le logger n'enregistre JAMAIS msg.text / external_id / sender_ref (PII).
"""
from __future__ import annotations

import logging
from typing import Any

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import JSONResponse, PlainTextResponse

from src.agent.runner import run_agent
from src.channels import registry as _registry
from src.channels.base import DroppedMessage
from src.channels.slack import SlackChallenge
from src.config import settings
from src.db import async_session_factory

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/channels", tags=["channels"])

# ---------------------------------------------------------------------------
# Async channels — enqueue to Arq (ack fast, worker runs agent + send_reply)
# Slack: must ack < 3s (Pitfall 1, 10-RESEARCH.md)
# WhatsApp: must ack < 5s
# ---------------------------------------------------------------------------

ASYNC_CHANNELS: frozenset[str] = frozenset({"slack", "whatsapp"})

# Arq pool singleton — one pool per process, not per request (Pitfall 5)
_arq_pool_singleton: Any = None


async def _get_or_create_pool() -> Any:
    """Return the Arq pool singleton, creating it lazily on first call."""
    global _arq_pool_singleton
    if _arq_pool_singleton is None:
        from arq import create_pool
        from arq.connections import RedisSettings

        _arq_pool_singleton = await create_pool(
            RedisSettings.from_dsn(str(settings.REDIS_URL))
        )
    return _arq_pool_singleton


@router.post("/{name}/webhook")
async def channel_webhook(name: str, request: Request) -> JSONResponse:
    """Reçoit un webhook entrant et dispatch via l'adaptateur du canal.

    Ordre strict : registry (404) → verify_request (403) → parse_message →
    run_agent → send_reply → 200 ok.
    DroppedMessage → 200 dropped (loop storm prevention T-09-03).

    Le handler ne déclare QUE (name, request) — pas de paramètre corps Pydantic
    (Pitfall 1 : un Body Pydantic consommerait le stream avant verify_request).
    """
    # 1. Registry lookup AVANT toute auth (T-09-02)
    adapter = _registry.get(name)
    if adapter is None:
        raise HTTPException(status_code=404, detail=f"Unknown channel: {name}")

    # 2. Auth déléguée à l'adaptateur — chaque canal implémente sa propre logique
    #    (HMAC raw-body, Mailgun timestamp+token, Telegram header compare_digest…)
    #    L'adaptateur lève HTTPException(403) en cas d'échec (T-09-01).
    await adapter.verify_request(request)

    # 3. Parsing — DroppedMessage = message filtré (loop prevention CHAN-08)
    #    Retourner 200 jamais 4xx : les providers retraient sur non-200 → loop storm (Pitfall 4)
    try:
        msg = await adapter.parse_message(request)
    except SlackChallenge as exc:
        # url_verification handshake — return challenge synchronously, NEVER enqueue (Pitfall 2)
        return JSONResponse({"challenge": exc.challenge})
    except DroppedMessage:
        logger.info("inbound dropped (loop prevention) channel=%s", name)
        return JSONResponse({"status": "dropped"})

    # 4a. Async channels — enqueue to Arq, return 200 immediately (Plan 10-01)
    #     Slack: must ack < 3s; WhatsApp: must ack < 5s — never run agent inline (Pitfall 1).
    #     PII (external_id, text, sender_ref) never logged here (T-09-04).
    if name in ASYNC_CHANNELS:
        pool = await _get_or_create_pool()
        await pool.enqueue_job(
            "channel_agent_job",
            channel=name,
            external_id=msg.external_id,
            conversation_id=str(msg.conversation_id),
            text=msg.text,
        )
        return JSONResponse({"status": "accepted"})

    # 4b. Sync channels (email, telegram) — run agent inline (Phase 9 path, unchanged)
    #     async_session_factory importé au module level → patchable par conftest NullPool (Pitfall 7)
    async with async_session_factory() as session:
        result = await run_agent(msg.text, msg.conversation_id, session)

    # 5. Réponse canal
    await adapter.send_reply(
        msg.external_id,
        result.get("draft") or "",
        result.get("citations") or [],
    )

    return JSONResponse({"status": "ok"})


@router.get("/{name}/webhook")
async def channel_webhook_verify(name: str, request: Request) -> PlainTextResponse:
    """GET webhook verification (WhatsApp hub.challenge). 404 for channels without verify_challenge.

    Duck-typed: only adapters that implement verify_challenge() answer this route.
    The WhatsApp adapter validates hub.verify_token before returning the challenge (T-10-01).
    """
    adapter = _registry.get(name)
    if adapter is None or not hasattr(adapter, "verify_challenge"):
        raise HTTPException(
            status_code=404,
            detail=f"No challenge verification for channel: {name}",
        )
    challenge = await adapter.verify_challenge(request)
    return PlainTextResponse(challenge)
