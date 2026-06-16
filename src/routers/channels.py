"""Router POST /channels/{name}/webhook — CHAN-05 / Plan 09-01.

Dispatch générique par adaptateur : chaque canal gère sa propre authentification
via adapter.verify_request(request) (plus de verify_webhook() hardcodé).

Ordre strict (T-09-01, T-09-02) :
1. Registry lookup → 404 si canal inconnu (AVANT tout auth).
2. adapter.verify_request(request) → chaque adapter lève HTTPException(403) si échec.
3. adapter.parse_message(request) → DroppedMessage → 200 dropped (T-09-03, jamais 4xx).
4. run_agent(msg.text, msg.conversation_id, session) → draft + citations.
5. adapter.send_reply(msg.external_id, draft, citations).
6. Retourne 200 {"status": "ok"}.

Sécurité (T-09-04) : le logger n'enregistre JAMAIS msg.text / external_id / sender_ref (PII).
"""
from __future__ import annotations

import logging

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import JSONResponse

from src.agent.runner import run_agent
from src.channels import registry as _registry
from src.channels.base import DroppedMessage
from src.db import async_session_factory

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/channels", tags=["channels"])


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
    except DroppedMessage:
        logger.info("inbound dropped (loop prevention) channel=%s", name)
        return JSONResponse({"status": "dropped"})

    # 4. Session DB + invocation agent
    #    async_session_factory importé au module level → patchable par conftest NullPool (Pitfall 7)
    async with async_session_factory() as session:
        result = await run_agent(msg.text, msg.conversation_id, session)

    # 5. Réponse canal
    await adapter.send_reply(
        msg.external_id,
        result.get("draft") or "",
        result.get("citations") or [],
    )

    return JSONResponse({"status": "ok"})
