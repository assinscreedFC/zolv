"""Tests CHAN-05 — POST /channels/{name}/webhook route.

RED phase: tests écrits AVANT l'implémentation du router (TDD).
Vérifie le dispatch via registry, la sécurité HMAC, et les codes retour.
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
# Satisfait le Protocol structurellement (3 méthodes async requises)
# ---------------------------------------------------------------------------


class _DummyAdapter:
    """Adaptateur factice satisfaisant le Protocol ChannelAdapter structurellement.

    verify_request délègue à verify_webhook (HMAC-SHA256) — cohérent avec le
    refactor Plan 09-01 où chaque adapter gère sa propre auth.
    """

    async def verify_request(self, request: Any) -> bool:
        await verify_webhook(request, channel=CHANNEL)
        return True

    async def parse_message(self, request: Any) -> NormalizedMessage:
        return NormalizedMessage(
            conversation_id=uuid.uuid4(),
            external_id="test-ext-001",
            channel=CHANNEL,
            text="test message",
            sender_ref="test-sender",
        )

    async def send_reply(self, external_id: str, text: str, citations: list[dict]) -> None:
        return None


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------


@pytest.fixture(autouse=True)
def register_test_channel(monkeypatch: pytest.MonkeyPatch) -> None:
    """Enregistre le canal de test dans le registry et configure son secret.

    Le registry lookup se fait AVANT verify_webhook, donc le canal doit être
    enregistré pour que les tests de signature atteignent la couche HMAC.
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
# Tests
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_unknown_channel_returns_404(async_client) -> None:
    """Canal non enregistré dans le registry → 404 avant toute autre vérification."""
    body = json.dumps({"text": "hello"}).encode()
    sig = _make_sig(body)
    resp = await async_client.post(
        "/channels/unknownchan/webhook",
        content=body,
        headers={
            "X-Hub-Signature-256": sig,
            "Content-Type": "application/json",
        },
    )
    assert resp.status_code == 404
    assert "unknownchan" in resp.json().get("detail", "")


@pytest.mark.asyncio
async def test_valid_signature_returns_200(async_client) -> None:
    """Signature HMAC valide + canal enregistré → 200 {"status": "accepted"}."""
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
    assert resp.status_code == 200
    assert resp.json().get("status") == "ok"


@pytest.mark.asyncio
async def test_forged_signature_returns_403(async_client) -> None:
    """Signature forgée → 403 (canal enregistré, secret présent, mais sig incorrecte)."""
    body = json.dumps({"text": "hello"}).encode()
    resp = await async_client.post(
        f"/channels/{CHANNEL}/webhook",
        content=body,
        headers={
            "X-Hub-Signature-256": "sha256=deadbeef000000",
            "Content-Type": "application/json",
        },
    )
    assert resp.status_code == 403


@pytest.mark.asyncio
async def test_missing_signature_header_returns_403(async_client) -> None:
    """Absence du header X-Hub-Signature-256 → 403."""
    body = json.dumps({"text": "hello"}).encode()
    resp = await async_client.post(
        f"/channels/{CHANNEL}/webhook",
        content=body,
        headers={"Content-Type": "application/json"},
    )
    assert resp.status_code == 403


@pytest.mark.asyncio
async def test_malformed_prefix_returns_403(async_client) -> None:
    """Header de signature sans préfixe 'sha256=' → 403 (malformed)."""
    body = json.dumps({"text": "hello"}).encode()
    # Signature sans le préfixe requis
    digest = hmac.new(SECRET.encode(), body, hashlib.sha256).hexdigest()
    resp = await async_client.post(
        f"/channels/{CHANNEL}/webhook",
        content=body,
        headers={
            "X-Hub-Signature-256": digest,  # manque le préfixe "sha256="
            "Content-Type": "application/json",
        },
    )
    assert resp.status_code == 403
