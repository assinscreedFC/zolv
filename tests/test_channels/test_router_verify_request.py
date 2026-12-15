"""Tests Wave 0 — POST /channels/{name}/webhook adapter-driven dispatch (09-01).

Vérifie :
- adapter.verify_request() est appelé (plus verify_webhook() hardcodé)
- Forged/missing HMAC → 403 (CHAN-05 regression)
- Canal inconnu → 404 avant toute auth
- Dispatch ok : parse_message + run_agent + send_reply + 200 {"status":"ok"}
- parse_message lève DroppedMessage → 200 {"status":"dropped"}, run_agent non appelé
"""
from __future__ import annotations

import hashlib
import hmac
import json
import uuid
from typing import Any

import pytest

from src.channels.base import DroppedMessage, NormalizedMessage
from src.channels import registry as _registry
from src.channels.security import verify_webhook

# ---------------------------------------------------------------------------
# Constantes de test
# ---------------------------------------------------------------------------

CHANNEL = "testverify"
SECRET = "verify-secret-abc"

# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _make_sig(body: bytes) -> str:
    """Calcule la signature HMAC-SHA256 correcte pour un corps de requête."""
    digest = hmac.new(SECRET.encode(), body, hashlib.sha256).hexdigest()
    return f"sha256={digest}"


def _make_normalized() -> NormalizedMessage:
    return NormalizedMessage(
        conversation_id=uuid.UUID("00000000-0000-0000-0000-000000000001"),
        external_id="ext-001",
        channel=CHANNEL,
        text="hello test",
        sender_ref="sender@example.com",
    )


# ---------------------------------------------------------------------------
# Inline adapters (NE PAS ajouter dans src/)
# ---------------------------------------------------------------------------


class _HmacAdapter:
    """Délègue verify_request à verify_webhook — exerce le chemin CHAN-05 complet."""

    _send_calls: list[tuple[str, str]]

    def __init__(self) -> None:
        self._send_calls = []

    async def verify_request(self, request: Any) -> bool:
        # Appelle verify_webhook (existant CHAN-05) — lève HTTPException 403 si échec
        await verify_webhook(request, channel=CHANNEL)
        return True

    async def parse_message(self, request: Any) -> NormalizedMessage:
        return _make_normalized()

    async def send_reply(self, external_id: str, text: str, citations: list[dict]) -> None:
        self._send_calls.append((external_id, text))


class _OkAdapter:
    """verify_request=True, parse_message ok, send_reply enregistre l'appel."""

    _send_calls: list[tuple[str, str]]

    def __init__(self) -> None:
        self._send_calls = []

    async def verify_request(self, request: Any) -> bool:
        return True

    async def parse_message(self, request: Any) -> NormalizedMessage:
        return _make_normalized()

    async def send_reply(self, external_id: str, text: str, citations: list[dict]) -> None:
        self._send_calls.append((external_id, text))


class _DropAdapter:
    """verify_request=True, parse_message lève DroppedMessage (loop prevention)."""

    async def verify_request(self, request: Any) -> bool:
        return True

    async def parse_message(self, request: Any) -> NormalizedMessage:
        raise DroppedMessage("auto-reply loop detected")

    async def send_reply(self, external_id: str, text: str, citations: list[dict]) -> None:
        pass


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------

_hmac_adapter_instance = _HmacAdapter()
_ok_adapter_instance = _OkAdapter()
_drop_adapter_instance = _DropAdapter()

_run_agent_calls: list[dict] = []


async def _fake_run_agent(message: str, conversation_id: uuid.UUID, session: Any) -> dict:
    """Fake run_agent — enregistre l'appel et retourne un résultat fictif."""
    _run_agent_calls.append({"message": message, "conversation_id": conversation_id})
    return {"decision": "auto_sent", "draft": "agent reply", "citations": []}


@pytest.fixture(autouse=True)
def setup_adapters_and_patch(monkeypatch: pytest.MonkeyPatch) -> None:
    """Enregistre les canaux de test et patche run_agent + async_session_factory."""
    # Clear call trackers
    _hmac_adapter_instance._send_calls.clear()
    _ok_adapter_instance._send_calls.clear()
    _run_agent_calls.clear()

    # Env secret pour le canal HMAC
    monkeypatch.setenv(f"CHANNEL_{CHANNEL.upper()}_SECRET", SECRET)

    # Enregistrer les adaptateurs inline
    _registry.register(CHANNEL, _hmac_adapter_instance)
    _registry.register("testok", _ok_adapter_instance)
    _registry.register("testdrop", _drop_adapter_instance)

    # Patcher run_agent utilisé par le router (module-level import)
    monkeypatch.setattr("src.routers.channels.run_agent", _fake_run_agent)

    # Patcher async_session_factory dans channels.py avec un no-op
    # (DB non disponible hors Docker)
    from unittest.mock import AsyncMock, MagicMock
    from contextlib import asynccontextmanager

    @asynccontextmanager
    async def _null_factory_ctx():
        yield MagicMock()

    # Patch via monkeypatch pour cohérence
    try:
        import src.routers.channels as channels_mod
        monkeypatch.setattr(channels_mod, "async_session_factory", _null_factory_ctx)
    except Exception:
        pass


# ---------------------------------------------------------------------------
# Tests 403 — HMAC channel (CHAN-05 regression)
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_forged_signature_returns_403(async_client) -> None:
    """Signature forgée sur un canal HMAC → 403 (CHAN-05 regression)."""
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
async def test_missing_signature_returns_403(async_client) -> None:
    """Absence du header de signature sur un canal HMAC → 403 (CHAN-05 regression)."""
    body = json.dumps({"text": "hello"}).encode()
    resp = await async_client.post(
        f"/channels/{CHANNEL}/webhook",
        content=body,
        headers={"Content-Type": "application/json"},
    )
    assert resp.status_code == 403


# ---------------------------------------------------------------------------
# Test 404 — canal inconnu (registry lookup BEFORE auth)
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_unknown_channel_returns_404(async_client) -> None:
    """Canal non enregistré → 404 avant toute vérification d'auth."""
    body = json.dumps({"text": "hello"}).encode()
    resp = await async_client.post(
        "/channels/unknown_channel_xyz/webhook",
        content=body,
        headers={"Content-Type": "application/json"},
    )
    assert resp.status_code == 404
    assert "unknown_channel_xyz" in resp.json().get("detail", "")


# ---------------------------------------------------------------------------
# Test dispatch OK — parse_message + run_agent + send_reply → 200 ok
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_valid_adapter_dispatches_and_returns_ok(async_client) -> None:
    """Adapter ok : verify_request=True, parse_message → NormalizedMessage,
    router appelle run_agent puis send_reply, retourne 200 {"status":"ok"}."""
    body = json.dumps({"text": "hello"}).encode()
    resp = await async_client.post(
        "/channels/testok/webhook",
        content=body,
        headers={"Content-Type": "application/json"},
    )
    assert resp.status_code == 200
    assert resp.json().get("status") == "ok"
    # run_agent a bien été appelé
    assert len(_run_agent_calls) == 1
    # send_reply a bien été appelé
    assert len(_ok_adapter_instance._send_calls) == 1
    ext_id, text = _ok_adapter_instance._send_calls[0]
    assert ext_id == "ext-001"
    assert text == "agent reply"


# ---------------------------------------------------------------------------
# Test drop — parse_message lève DroppedMessage → 200 dropped, pas de run_agent
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_dropped_message_returns_200_no_agent(async_client) -> None:
    """parse_message lève DroppedMessage → 200 {"status":"dropped"}, run_agent non appelé."""
    body = json.dumps({"text": "auto-reply"}).encode()
    resp = await async_client.post(
        "/channels/testdrop/webhook",
        content=body,
        headers={"Content-Type": "application/json"},
    )
    assert resp.status_code == 200
    assert resp.json().get("status") == "dropped"
    # run_agent ne doit PAS avoir été appelé
    assert len(_run_agent_calls) == 0


# ---------------------------------------------------------------------------
# Garde-fou : un brouillon escaladé ne part jamais chez le client (email, Telegram)
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_escalated_draft_is_never_sent_to_customer(async_client, monkeypatch) -> None:
    """Décision escalated → le client reçoit le message d'attente, pas le brouillon."""
    from src.channels.base import ESCALATION_REPLY

    async def _escalated_run_agent(message: str, conversation_id: uuid.UUID, session: Any) -> dict:
        return {"decision": "escalated", "draft": "brouillon non validé", "citations": ["d:0"]}

    monkeypatch.setattr("src.routers.channels.run_agent", _escalated_run_agent)

    resp = await async_client.post(
        "/channels/testok/webhook",
        content=json.dumps({"text": "hello"}).encode(),
        headers={"Content-Type": "application/json"},
    )

    assert resp.status_code == 200
    assert _ok_adapter_instance._send_calls == [("ext-001", ESCALATION_REPLY)]
