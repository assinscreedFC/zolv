"""Tests d'intégration pour admin_dashboard router — DASH-01 (conversations) + DASH-02 (stats).

Tous les tests utilisent un vrai Postgres (no DB mock) et graines de données réelles.
Marqueur @pytest.mark.integration.
"""
from __future__ import annotations

import uuid
from datetime import datetime, timedelta, timezone

import pytest
from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession

from src.models.conversation import Conversation
from src.models.message import Message

# ---------------------------------------------------------------------------
# Helpers de seed
# ---------------------------------------------------------------------------


async def _seed_conv(
    session: AsyncSession,
    status: str,
    channel: str = "widget",
    created_at: datetime | None = None,
) -> Conversation:
    """Insère une Conversation et retourne l'objet persisté."""
    conv = Conversation(
        id=uuid.uuid4(),
        status=status,
        channel=channel,
    )
    session.add(conv)
    await session.flush()  # obtenir l'id

    if created_at is not None:
        # Forcer created_at via UPDATE (server_default sinon)
        from sqlalchemy import update

        await session.execute(
            update(Conversation)
            .where(Conversation.id == conv.id)
            .values(created_at=created_at)
        )
        await session.flush()
        await session.refresh(conv)

    return conv


async def _seed_message(
    session: AsyncSession,
    conv_id: uuid.UUID,
    content: str,
    role: str = "user",
) -> Message:
    """Insère un Message dans la conversation donnée."""
    msg = Message(
        id=uuid.uuid4(),
        conversation_id=conv_id,
        role=role,
        content=content,
    )
    session.add(msg)
    await session.flush()
    return msg


async def _cleanup(session: AsyncSession, conv_ids: list[uuid.UUID]) -> None:
    """Supprime les conversations et messages créés en test pour ne pas polluer."""
    from sqlalchemy import delete

    if not conv_ids:
        return
    await session.execute(
        delete(Message).where(Message.conversation_id.in_(conv_ids))
    )
    await session.execute(
        delete(Conversation).where(Conversation.id.in_(conv_ids))
    )
    await session.commit()


# ---------------------------------------------------------------------------
# Tests GET /admin/stats
# ---------------------------------------------------------------------------


@pytest.mark.integration
@pytest.mark.asyncio
async def test_stats_aggregation(
    async_client: AsyncClient, admin_key: str, db_session: AsyncSession
) -> None:
    """Vérifie total=4, resolution_rate=50.0, escalated_count=1, period='all'."""
    c1 = await _seed_conv(db_session, "auto_sent")
    c2 = await _seed_conv(db_session, "resolved")
    c3 = await _seed_conv(db_session, "escalated")
    c4 = await _seed_conv(db_session, "open")
    await db_session.commit()

    conv_ids = [c1.id, c2.id, c3.id, c4.id]
    try:
        resp = await async_client.get(
            "/admin/stats?period=all",
            headers={"X-Admin-Key": admin_key},
        )
        assert resp.status_code == 200
        data = resp.json()
        assert data["total"] == 4
        assert data["resolution_rate"] == 50.0
        assert data["escalated_count"] == 1
        assert data["period"] == "all"
    finally:
        await _cleanup(db_session, conv_ids)


@pytest.mark.integration
@pytest.mark.asyncio
async def test_resolution_rate_formula(
    async_client: AsyncClient, admin_key: str, db_session: AsyncSession
) -> None:
    """3 auto_sent + 1 resolved + 2 escalated → resolution_rate == 66.7."""
    convs = []
    for _ in range(3):
        convs.append(await _seed_conv(db_session, "auto_sent"))
    convs.append(await _seed_conv(db_session, "resolved"))
    for _ in range(2):
        convs.append(await _seed_conv(db_session, "escalated"))
    await db_session.commit()

    conv_ids = [c.id for c in convs]
    try:
        resp = await async_client.get(
            "/admin/stats?period=all",
            headers={"X-Admin-Key": admin_key},
        )
        assert resp.status_code == 200
        data = resp.json()
        assert data["total"] == 6
        assert data["resolution_rate"] == round((3 + 1) / 6 * 100, 1)  # 66.7
    finally:
        await _cleanup(db_session, conv_ids)


@pytest.mark.integration
@pytest.mark.asyncio
async def test_stats_period_7d(
    async_client: AsyncClient, admin_key: str, db_session: AsyncSession
) -> None:
    """2 conversations récentes + 2 vieilles → period=7d → total==2 ; all → total==4."""
    now = datetime.now(tz=timezone.utc)
    old = now - timedelta(days=10)

    convs = []
    for _ in range(2):
        convs.append(await _seed_conv(db_session, "auto_sent", created_at=now))
    for _ in range(2):
        convs.append(await _seed_conv(db_session, "auto_sent", created_at=old))
    await db_session.commit()

    conv_ids = [c.id for c in convs]
    try:
        resp7 = await async_client.get(
            "/admin/stats?period=7d",
            headers={"X-Admin-Key": admin_key},
        )
        assert resp7.status_code == 200
        assert resp7.json()["total"] == 2

        resp_all = await async_client.get(
            "/admin/stats?period=all",
            headers={"X-Admin-Key": admin_key},
        )
        assert resp_all.status_code == 200
        assert resp_all.json()["total"] == 4
    finally:
        await _cleanup(db_session, conv_ids)


@pytest.mark.integration
@pytest.mark.asyncio
async def test_stats_period_all(
    async_client: AsyncClient, admin_key: str, db_session: AsyncSession
) -> None:
    """period=all inclut toutes les conversations sans filtre de date."""
    now = datetime.now(tz=timezone.utc)
    old = now - timedelta(days=100)

    convs = []
    convs.append(await _seed_conv(db_session, "resolved", created_at=now))
    convs.append(await _seed_conv(db_session, "resolved", created_at=old))
    await db_session.commit()

    conv_ids = [c.id for c in convs]
    try:
        resp = await async_client.get(
            "/admin/stats?period=all",
            headers={"X-Admin-Key": admin_key},
        )
        assert resp.status_code == 200
        assert resp.json()["total"] == 2
    finally:
        await _cleanup(db_session, conv_ids)


@pytest.mark.integration
@pytest.mark.asyncio
async def test_stats_excludes_eval_channel(
    async_client: AsyncClient, admin_key: str, db_session: AsyncSession
) -> None:
    """1 auto_sent widget + 1 auto_sent eval → /admin/stats → total==1 (eval exclu)."""
    c1 = await _seed_conv(db_session, "auto_sent", channel="widget")
    c2 = await _seed_conv(db_session, "auto_sent", channel="eval")
    await db_session.commit()

    conv_ids = [c1.id, c2.id]
    try:
        resp = await async_client.get(
            "/admin/stats?period=all",
            headers={"X-Admin-Key": admin_key},
        )
        assert resp.status_code == 200
        data = resp.json()
        assert data["total"] == 1
    finally:
        await _cleanup(db_session, conv_ids)


@pytest.mark.integration
@pytest.mark.asyncio
async def test_stats_requires_key(async_client: AsyncClient) -> None:
    """GET /admin/stats sans X-Admin-Key → 401."""
    resp = await async_client.get("/admin/stats?period=all")
    assert resp.status_code == 401


@pytest.mark.integration
@pytest.mark.asyncio
async def test_stats_invalid_period(
    async_client: AsyncClient, admin_key: str
) -> None:
    """period='bogus' → 422 (regex allowlist)."""
    resp = await async_client.get(
        "/admin/stats?period=bogus",
        headers={"X-Admin-Key": admin_key},
    )
    assert resp.status_code == 422


# ---------------------------------------------------------------------------
# Tests GET /admin/conversations
# ---------------------------------------------------------------------------


@pytest.mark.integration
@pytest.mark.asyncio
async def test_list_conversations(
    async_client: AsyncClient, admin_key: str, db_session: AsyncSession
) -> None:
    """3 conversations de statuts variés → items triés DESC, total==3, page_size==20."""
    now = datetime.now(tz=timezone.utc)
    c1 = await _seed_conv(db_session, "open", created_at=now - timedelta(seconds=2))
    c2 = await _seed_conv(
        db_session, "escalated", created_at=now - timedelta(seconds=1)
    )
    c3 = await _seed_conv(db_session, "resolved", created_at=now)
    await db_session.commit()

    conv_ids = [c1.id, c2.id, c3.id]
    try:
        resp = await async_client.get(
            "/admin/conversations",
            headers={"X-Admin-Key": admin_key},
        )
        assert resp.status_code == 200
        data = resp.json()
        assert data["total"] == 3
        assert data["page"] == 1
        assert data["page_size"] == 20
        assert data["total_pages"] == 1
        items = data["items"]
        assert len(items) == 3
        # Triés created_at DESC : c3, c2, c1
        assert items[0]["id"] == str(c3.id)
        assert items[1]["id"] == str(c2.id)
        assert items[2]["id"] == str(c1.id)
        # Champs attendus
        for item in items:
            assert "id" in item
            assert "status" in item
            assert "created_at" in item
            assert "preview" in item
    finally:
        await _cleanup(db_session, conv_ids)


@pytest.mark.integration
@pytest.mark.asyncio
async def test_conversations_filter_by_status(
    async_client: AsyncClient, admin_key: str, db_session: AsyncSession
) -> None:
    """2 escalated + 1 resolved → ?status=escalated → total==2, tous status=='escalated'."""
    c1 = await _seed_conv(db_session, "escalated")
    c2 = await _seed_conv(db_session, "escalated")
    c3 = await _seed_conv(db_session, "resolved")
    await db_session.commit()

    conv_ids = [c1.id, c2.id, c3.id]
    try:
        resp = await async_client.get(
            "/admin/conversations?status=escalated",
            headers={"X-Admin-Key": admin_key},
        )
        assert resp.status_code == 200
        data = resp.json()
        assert data["total"] == 2
        assert all(item["status"] == "escalated" for item in data["items"])
    finally:
        await _cleanup(db_session, conv_ids)


@pytest.mark.integration
@pytest.mark.asyncio
async def test_conversations_excludes_eval_channel(
    async_client: AsyncClient, admin_key: str, db_session: AsyncSession
) -> None:
    """1 widget + 1 eval → GET /admin/conversations → total==1 (eval exclu)."""
    c1 = await _seed_conv(db_session, "open", channel="widget")
    c2 = await _seed_conv(db_session, "open", channel="eval")
    await db_session.commit()

    conv_ids = [c1.id, c2.id]
    try:
        resp = await async_client.get(
            "/admin/conversations",
            headers={"X-Admin-Key": admin_key},
        )
        assert resp.status_code == 200
        data = resp.json()
        assert data["total"] == 1
        assert data["items"][0]["id"] == str(c1.id)
    finally:
        await _cleanup(db_session, conv_ids)


@pytest.mark.integration
@pytest.mark.asyncio
async def test_conversations_count_excludes_eval(
    async_client: AsyncClient, admin_key: str, db_session: AsyncSession
) -> None:
    """CRITICAL: 2 widget + 3 eval → total==2 dans le COUNT (pas 5).

    Vérifie que count_q ET fetch_q portent tous les deux le filtre channel != 'eval'.
    Si count_q omet le filtre, total sera 5 (FAIL).
    """
    convs = []
    for _ in range(2):
        convs.append(await _seed_conv(db_session, "open", channel="widget"))
    for _ in range(3):
        convs.append(await _seed_conv(db_session, "open", channel="eval"))
    await db_session.commit()

    conv_ids = [c.id for c in convs]
    try:
        resp = await async_client.get(
            "/admin/conversations",
            headers={"X-Admin-Key": admin_key},
        )
        assert resp.status_code == 200
        data = resp.json()
        # Le count doit refléter uniquement les conversations non-eval
        assert data["total"] == 2, (
            f"total={data['total']} — count_q inclut probablement les conversations eval"
        )
        assert len(data["items"]) == 2
    finally:
        await _cleanup(db_session, conv_ids)


@pytest.mark.integration
@pytest.mark.asyncio
async def test_page_size_capped(
    async_client: AsyncClient, admin_key: str
) -> None:
    """?page_size=99999 → réponse page_size==100 (cappé, DoS protection)."""
    resp = await async_client.get(
        "/admin/conversations?page_size=99999",
        headers={"X-Admin-Key": admin_key},
    )
    # FastAPI le=100 sur le Query param retourne 422 — le min() est la défense en profondeur
    # Si l'API retourne 200, page_size doit être cappé à 100
    if resp.status_code == 200:
        assert resp.json()["page_size"] == 100
    else:
        # 422 est aussi acceptable (FastAPI Query le=100)
        assert resp.status_code == 422


@pytest.mark.integration
@pytest.mark.asyncio
async def test_conversations_requires_key(async_client: AsyncClient) -> None:
    """GET /admin/conversations sans X-Admin-Key → 401."""
    resp = await async_client.get("/admin/conversations")
    assert resp.status_code == 401


@pytest.mark.integration
@pytest.mark.asyncio
async def test_conversations_preview(
    async_client: AsyncClient, admin_key: str, db_session: AsyncSession
) -> None:
    """Conversation avec un message user → preview commence par le début du contenu."""
    c1 = await _seed_conv(db_session, "open")
    await _seed_message(
        db_session, c1.id, "Bonjour le délai de livraison est-il respecté ?"
    )
    await db_session.commit()

    conv_ids = [c1.id]
    try:
        resp = await async_client.get(
            "/admin/conversations",
            headers={"X-Admin-Key": admin_key},
        )
        assert resp.status_code == 200
        items = resp.json()["items"]
        target = next((i for i in items if i["id"] == str(c1.id)), None)
        assert target is not None
        assert target["preview"] is not None
        assert target["preview"].startswith("Bonjour le délai")
    finally:
        await _cleanup(db_session, conv_ids)


# ---------------------------------------------------------------------------
# Tests couverture branches (Task 3 — ajoutés anticipativement)
# ---------------------------------------------------------------------------


@pytest.mark.integration
@pytest.mark.asyncio
async def test_stats_empty_db(
    async_client: AsyncClient, admin_key: str
) -> None:
    """DB sans conversations non-eval → total==0, resolution_rate==0.0, total_pages peut être 1."""
    # On ne seed rien — le résultat dépend de l'état de la DB de test
    # On vérifie juste que le endpoint répond sans erreur
    resp = await async_client.get(
        "/admin/stats?period=all",
        headers={"X-Admin-Key": admin_key},
    )
    assert resp.status_code == 200
    data = resp.json()
    assert isinstance(data["total"], int)
    assert isinstance(data["resolution_rate"], float)
    assert isinstance(data["escalated_count"], int)


@pytest.mark.integration
@pytest.mark.asyncio
async def test_conversations_page_beyond_results(
    async_client: AsyncClient, admin_key: str, db_session: AsyncSession
) -> None:
    """Page au-delà des résultats → items==[] sans erreur."""
    c1 = await _seed_conv(db_session, "open")
    await db_session.commit()

    conv_ids = [c1.id]
    try:
        resp = await async_client.get(
            "/admin/conversations?page=9999&page_size=20",
            headers={"X-Admin-Key": admin_key},
        )
        assert resp.status_code == 200
        data = resp.json()
        assert data["items"] == []
    finally:
        await _cleanup(db_session, conv_ids)


@pytest.mark.integration
@pytest.mark.asyncio
async def test_conversations_preview_none(
    async_client: AsyncClient, admin_key: str, db_session: AsyncSession
) -> None:
    """Conversation sans message user → preview==None (pas d'erreur)."""
    c1 = await _seed_conv(db_session, "open")
    await db_session.commit()

    conv_ids = [c1.id]
    try:
        resp = await async_client.get(
            "/admin/conversations",
            headers={"X-Admin-Key": admin_key},
        )
        assert resp.status_code == 200
        items = resp.json()["items"]
        target = next((i for i in items if i["id"] == str(c1.id)), None)
        assert target is not None
        assert target["preview"] is None
    finally:
        await _cleanup(db_session, conv_ids)


@pytest.mark.integration
@pytest.mark.asyncio
async def test_stats_period_30d(
    async_client: AsyncClient, admin_key: str, db_session: AsyncSession
) -> None:
    """2 conversations récentes + 2 vieilles (40j) → period=30d → total==2."""
    now = datetime.now(tz=timezone.utc)
    old = now - timedelta(days=40)

    convs = []
    for _ in range(2):
        convs.append(await _seed_conv(db_session, "resolved", created_at=now))
    for _ in range(2):
        convs.append(await _seed_conv(db_session, "resolved", created_at=old))
    await db_session.commit()

    conv_ids = [c.id for c in convs]
    try:
        resp = await async_client.get(
            "/admin/stats?period=30d",
            headers={"X-Admin-Key": admin_key},
        )
        assert resp.status_code == 200
        assert resp.json()["total"] == 2
    finally:
        await _cleanup(db_session, conv_ids)
