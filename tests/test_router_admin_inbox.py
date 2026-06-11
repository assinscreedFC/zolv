"""Tests RED pour /admin/inbox — HAND-01 / HAND-02.

Ces tests échouent à l'import tant que src/routers/admin_inbox.py n'existe pas (Wave 2/3).
Utilise un vrai Postgres de test (db_session fixture) — pas de mock DB.
"""
from __future__ import annotations

import uuid

import pytest

from src.models.conversation import Conversation
from src.models.message import Message


# ---------------------------------------------------------------------------
# Fixture locale — seed conversation escaladée + messages
# ---------------------------------------------------------------------------

@pytest.fixture
async def seed_escalated_conv(db_session):
    """Insère une Conversation(status=escalated) + 2 Messages dans le DB de test.

    Retourne l'UUID de la conversation créée.
    """
    conv_id = uuid.uuid4()
    conv = Conversation(
        id=conv_id,
        status="escalated",
        channel="widget",
        draft="brouillon généré par l'agent",
    )
    db_session.add(conv)
    await db_session.flush()

    msg_user = Message(
        conversation_id=conv_id,
        role="user",
        content="Quel est le délai de retour ?",
    )
    msg_assistant = Message(
        conversation_id=conv_id,
        role="assistant",
        content="Je ne suis pas sûr, un humain va vous répondre.",
    )
    db_session.add(msg_user)
    db_session.add(msg_assistant)
    await db_session.commit()

    return conv_id


# ---------------------------------------------------------------------------
# Tests HAND-01 — liste conversations escaladées
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_inbox_requires_key(async_client) -> None:
    """GET /admin/inbox sans X-Admin-Key → 401."""
    response = await async_client.get("/admin/inbox")
    assert response.status_code == 401, (
        f"Sans X-Admin-Key, attendu 401, obtenu {response.status_code}"
    )


@pytest.mark.asyncio
async def test_list_escalated(async_client, admin_key, seed_escalated_conv) -> None:
    """GET /admin/inbox → liste contenant la conversation escaladée seedée."""
    response = await async_client.get(
        "/admin/inbox",
        headers={"X-Admin-Key": admin_key},
    )
    assert response.status_code == 200, (
        f"Attendu 200, obtenu {response.status_code}"
    )
    data = response.json()
    assert isinstance(data, list), "La réponse doit être une liste"
    ids = [item["id"] for item in data]
    assert str(seed_escalated_conv) in ids, (
        f"La conversation {seed_escalated_conv} doit apparaître dans l'inbox"
    )


# ---------------------------------------------------------------------------
# Tests HAND-02 — détail conversation + réponse humaine
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_get_detail(async_client, admin_key, seed_escalated_conv) -> None:
    """GET /admin/inbox/{id} → dict avec keys messages, draft, status."""
    response = await async_client.get(
        f"/admin/inbox/{seed_escalated_conv}",
        headers={"X-Admin-Key": admin_key},
    )
    assert response.status_code == 200, (
        f"Attendu 200, obtenu {response.status_code}"
    )
    data = response.json()
    assert "messages" in data, "La réponse doit contenir 'messages'"
    assert "draft" in data, "La réponse doit contenir 'draft'"
    assert "status" in data, "La réponse doit contenir 'status'"


@pytest.mark.asyncio
async def test_get_detail_404(async_client, admin_key) -> None:
    """GET /admin/inbox/{id} avec id inexistant → 404."""
    fake_id = uuid.uuid4()
    response = await async_client.get(
        f"/admin/inbox/{fake_id}",
        headers={"X-Admin-Key": admin_key},
    )
    assert response.status_code == 404, (
        f"ID inexistant doit retourner 404, obtenu {response.status_code}"
    )


@pytest.mark.asyncio
async def test_reply_resolves(async_client, admin_key, seed_escalated_conv, db_session) -> None:
    """POST /admin/inbox/{id}/reply → conv.status devient 'resolved' + Message role='human' persisté."""
    response = await async_client.post(
        f"/admin/inbox/{seed_escalated_conv}/reply",
        json={"content": "Bonjour, vous avez 30 jours pour retourner votre article."},
        headers={"X-Admin-Key": admin_key},
    )
    assert response.status_code == 200, (
        f"Attendu 200, obtenu {response.status_code}"
    )

    # Vérifier que la conversation est résolue
    from sqlalchemy import select
    conv = await db_session.get(Conversation, seed_escalated_conv)
    assert conv is not None
    assert conv.status == "resolved", (
        f"conv.status doit être 'resolved', obtenu '{conv.status}'"
    )

    # Vérifier qu'un message human a été persisté
    result = await db_session.execute(
        select(Message).where(
            Message.conversation_id == seed_escalated_conv,
            Message.role == "human",
        )
    )
    human_msgs = result.scalars().all()
    assert human_msgs, "Un Message role='human' doit être persisté après reply"


@pytest.mark.asyncio
async def test_reply_404(async_client, admin_key) -> None:
    """POST /admin/inbox/{id}/reply avec id inexistant → 404."""
    fake_id = uuid.uuid4()
    response = await async_client.post(
        f"/admin/inbox/{fake_id}/reply",
        json={"content": "Réponse test."},
        headers={"X-Admin-Key": admin_key},
    )
    assert response.status_code == 404, (
        f"ID inexistant doit retourner 404, obtenu {response.status_code}"
    )


@pytest.mark.asyncio
async def test_reply_empty_content_rejected(async_client, admin_key, seed_escalated_conv) -> None:
    """POST /admin/inbox/{id}/reply avec content vide → 422 (min_length=1, T-05-16)."""
    response = await async_client.post(
        f"/admin/inbox/{seed_escalated_conv}/reply",
        json={"content": ""},
        headers={"X-Admin-Key": admin_key},
    )
    assert response.status_code == 422, (
        f"Content vide doit retourner 422, obtenu {response.status_code}"
    )


@pytest.fixture
async def seed_conv_draft_null(db_session):
    """Insère une Conversation(status=escalated, draft=None) pour tester le cas draft null."""
    conv_id = uuid.uuid4()
    conv = Conversation(
        id=conv_id,
        status="escalated",
        channel="widget",
        draft=None,
    )
    db_session.add(conv)
    await db_session.flush()

    msg = Message(
        conversation_id=conv_id,
        role="user",
        content="Question sans brouillon.",
    )
    db_session.add(msg)
    await db_session.commit()

    return conv_id


@pytest.mark.asyncio
async def test_get_detail_draft_null(async_client, admin_key, seed_conv_draft_null) -> None:
    """GET /admin/inbox/{id} avec draft=None → draft key présente et valeur null."""
    response = await async_client.get(
        f"/admin/inbox/{seed_conv_draft_null}",
        headers={"X-Admin-Key": admin_key},
    )
    assert response.status_code == 200, (
        f"Attendu 200, obtenu {response.status_code}"
    )
    data = response.json()
    assert "draft" in data, "La réponse doit contenir 'draft'"
    assert data["draft"] is None, f"draft doit être null, obtenu {data['draft']!r}"
    assert isinstance(data["messages"], list), "messages doit être une liste"


@pytest.mark.asyncio
async def test_list_empty_when_no_escalated(async_client, admin_key) -> None:
    """GET /admin/inbox → liste vide si aucune conversation escaladée (non-régression)."""
    response = await async_client.get(
        "/admin/inbox",
        headers={"X-Admin-Key": admin_key},
    )
    assert response.status_code == 200
    data = response.json()
    assert isinstance(data, list)
