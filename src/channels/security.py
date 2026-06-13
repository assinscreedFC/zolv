"""HMAC-SHA256 webhook verification helper — CHAN-05.

Fournit verify_webhook(), réutilisable par tous les adaptateurs de canal
(Telegram, Slack, WhatsApp, Email en Phases 9-11).

Contraintes de sécurité (T-7-01, T-7-02, T-7-03):
- Le corps brut est lu AVANT tout json.loads (sinon HMAC échoue silencieusement).
- hmac.compare_digest() — timing-safe, jamais d'opérateur == sur les signatures.
- Le secret vient exclusivement d'os.environ (jamais hardcodé, jamais loggué).
- Secret absent → 403 fail-closed (pas 500).
"""
from __future__ import annotations

import hashlib
import hmac
import os

from fastapi import HTTPException, Request


async def verify_webhook(
    request: Request,
    channel: str,
    sig_header: str = "X-Hub-Signature-256",
    sig_prefix: str = "sha256=",
) -> bytes:
    """Vérifie la signature HMAC-SHA256 et retourne le corps brut.

    Args:
        request: FastAPI Request — le corps est consommé ici (DOIT être appelé
                 avant tout json.loads, sinon le corps est vide pour le HMAC).
        channel: Nom du canal — sert à lire CHANNEL_{NAME}_SECRET en env.
        sig_header: Header contenant la signature (défaut GitHub/Meta/Slack).
        sig_prefix: Préfixe à retirer avant décodage hex (ex: "sha256=").

    Returns:
        Corps brut en bytes — les appelants doivent parser JSON eux-mêmes.

    Raises:
        HTTPException 403 si secret absent, signature absente/malformée,
        ou si le digest ne correspond pas.
    """
    secret_key = os.environ.get(f"CHANNEL_{channel.upper()}_SECRET")
    if not secret_key:
        raise HTTPException(status_code=403, detail="Channel secret not configured")

    # CRITICAL (T-7-02): lire le corps brut AVANT toute autre opération de parsing.
    # await request.body() est idempotent — FastAPI met en cache le résultat.
    raw = await request.body()

    sig_value = request.headers.get(sig_header, "")
    if not sig_value.startswith(sig_prefix):
        raise HTTPException(status_code=403, detail="Missing or malformed signature")

    received = sig_value[len(sig_prefix):]
    expected = hmac.new(secret_key.encode(), raw, hashlib.sha256).hexdigest()

    # T-7-02: hmac.compare_digest() est timing-safe — jamais d'opérateur ==
    if not hmac.compare_digest(expected, received):
        raise HTTPException(status_code=403, detail="Invalid signature")

    return raw
