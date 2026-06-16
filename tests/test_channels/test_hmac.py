"""Tests CHAN-05 — verify_webhook() HMAC-SHA256 helper.

RED phase: tests écrits AVANT l'implémentation (TDD).
Ces tests vérifient la sécurité HMAC sur src/channels/security.py.

Note: Le registry lookup se fait AVANT verify_webhook dans le router.
Le canal de test doit donc être enregistré pour que les tests de signature
atteignent la couche HMAC (sinon → 404 avant 403).
"""
from __future__ import annotations

import hashlib
import hmac
import json
import uuid
from typing import Any

import pytest

from src.channels.base import NormalizedMessage
from src.channels import registry as _registry
from src.channels.security import verify_webhook

# ---------------------------------------------------------------------------
# Constantes de test
# ---------------------------------------------------------------------------

CHANNEL = "testchan"
SECRET = "test-secret-xyz"


# ---------------------------------------------------------------------------
# DummyAdapter inline — NE PAS ajouter dans src/
# ---------------------------------------------------------------------------


class _DummyAdapter:
    """Adaptateur factice satisfaisant le Protocol ChannelAdapter structurellement.

    verify_request délègue à verify_webhook (HMAC-SHA256) — cohérent avec le
    refactor Plan 09-01 où chaque adapter gère sa propre auth.
    Accepte un nom de canal configurable pour les tests multi-canal.
    """

    def __init__(self, channel: str = CHANNEL) -> None:
        self._channel = channel

    async def verify_request(self, request: Any) -> bool:
        await verify_webhook(request, channel=self._channel)
        return True

    async def parse_message(self, request: Any) -> NormalizedMessage:
        return NormalizedMessage(
            conversation_id=uuid.uuid4(),
            external_id="hmac-test-ext",
            channel=self._channel,
            text="hmac test",
            sender_ref="hmac-sender",
        )

    async def send_reply(self, external_id: str, text: str, citations: list[dict]) -> None:
        return None


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------


@pytest.fixture(autouse=True)
def setup_test_channel(monkeypatch: pytest.MonkeyPatch) -> None:
    """Configure le secret ET enregistre le canal de test dans le registry.

    Le router fait registry lookup → verify_webhook dans cet ordre.
    Sans enregistrement, on obtient 404 (canal inconnu) avant 403 (HMAC).
    """
    monkeypatch.setenv(f"CHANNEL_{CHANNEL.upper()}_SECRET", SECRET)
    _registry.register(CHANNEL, _DummyAdapter())


# ---------------------------------------------------------------------------
# Helper
# ---------------------------------------------------------------------------


def _make_sig(body: bytes) -> str:
    """Calcule la signature HMAC-SHA256 correcte pour un corps de requête."""
    digest = hmac.new(SECRET.encode(), body, hashlib.sha256).hexdigest()
    return f"sha256={digest}"


# ---------------------------------------------------------------------------
# Tests via async_client (httpx AsyncClient + ASGITransport)
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_wrong_signature_returns_403(async_client) -> None:
    """POST avec signature forgée → 403 avant toute logique métier."""
    body = json.dumps({"text": "hello"}).encode()
    resp = await async_client.post(
        f"/channels/{CHANNEL}/webhook",
        content=body,
        headers={
            "X-Hub-Signature-256": "sha256=deadbeef",
            "Content-Type": "application/json",
        },
    )
    assert resp.status_code == 403


@pytest.mark.asyncio
async def test_missing_signature_returns_403(async_client) -> None:
    """POST sans header X-Hub-Signature-256 → 403."""
    body = json.dumps({"text": "hello"}).encode()
    resp = await async_client.post(
        f"/channels/{CHANNEL}/webhook",
        content=body,
        headers={"Content-Type": "application/json"},
    )
    assert resp.status_code == 403


@pytest.mark.asyncio
async def test_missing_secret_returns_403(async_client) -> None:
    """Canal enregistré mais sans CHANNEL_*_SECRET configuré → 403 fail-closed.

    On enregistre un second canal (nosecret) dans le registry sans configurer
    son secret env, pour prouver que verify_webhook retourne 403 (pas 500).
    """
    # Enregistrer le canal sans secret dans le registry
    _registry.register("nosecretchan", _DummyAdapter("nosecretchan"))

    body = json.dumps({"text": "hello"}).encode()
    # On utilise la signature du canal de test (incorrecte pour nosecretchan)
    # mais peu importe — le check secret absent doit fireR avant compare_digest
    sig = _make_sig(body)
    resp = await async_client.post(
        "/channels/nosecretchan/webhook",
        content=body,
        headers={
            "X-Hub-Signature-256": sig,
            "Content-Type": "application/json",
        },
    )
    # CHANNEL_NOSECRETCHAN_SECRET n'est pas configuré → 403 fail-closed
    assert resp.status_code == 403


@pytest.mark.asyncio
async def test_valid_signature_not_403(async_client) -> None:
    """Signature HMAC valide → ne retourne PAS 403 (passe le check HMAC)."""
    body = json.dumps({"text": "hello"}).encode()
    sig = _make_sig(body)
    resp = await async_client.post(
        f"/channels/{CHANNEL}/webhook",
        content=body,
        headers={
            "X-Hub-Signature-256": sig,
            "Content-Type": "application/json",
        },
    )
    # Peut être 200 (canal enregistré) ou 404 (canal non enregistré)
    # Mais PAS 403 (signature valide)
    assert resp.status_code != 403
