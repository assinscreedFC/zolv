"""Router POST /channels/{name}/webhook — CHAN-05.

Dispatche les webhooks entrants via le registry de canaux.
Toute requête passe par verify_webhook() avant toute logique métier :
signature absente ou forgée → 403 avant même d'accéder au corps JSON.

Note Phase 7 (Pitfall 5): Ce router ne fait PAS d'appel à adapter.parse_message()
ni à run_agent(). Le squelette prouve le câblage HMAC + dispatch. L'invocation
complète de l'agent (parse_message + send_reply) est déférée aux Phases 9-11.
"""
from __future__ import annotations

import json

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import JSONResponse

from src.channels import registry as _registry
from src.channels.security import verify_webhook

router = APIRouter(prefix="/channels", tags=["channels"])


@router.post("/{name}/webhook")
async def channel_webhook(name: str, request: Request) -> JSONResponse:
    """Reçoit un webhook entrant, vérifie le HMAC, et accepte la requête.

    Ordre strict (T-7-01, T-7-02):
    1. Lookup registry → 404 si canal inconnu.
    2. verify_webhook → lit le corps brut, lève 403 si signature invalide.
    3. json.loads(raw) → parsing JSON après HMAC (jamais avant).
    4. Retourne {"status": "accepted"} — dispatch agent déféré Phases 9-11.

    Le handler ne déclare QUE (name, request) — pas de paramètre corps Pydantic
    (Pitfall 1: un Body Pydantic consommerait le stream avant verify_webhook).
    """
    adapter = _registry.get(name)
    if adapter is None:
        raise HTTPException(status_code=404, detail=f"Unknown channel: {name}")

    # HMAC verification — lit le corps brut, lève 403 si échec
    # DOIT précéder json.loads (T-7-02: raw body before parse)
    raw = await verify_webhook(request, channel=name)

    # Parsing JSON manuel APRÈS vérification HMAC
    data = json.loads(raw)  # noqa: F841 — parsing montre l'ordre raw-before-JSON

    # Phase 7: adapter.parse_message() + run_agent() + adapter.send_reply()
    # sont déférés aux Phases 9-11. Ce squelette prouve uniquement le
    # câblage HMAC + dispatch registry (CHAN-05).
    return JSONResponse({"status": "accepted"})
