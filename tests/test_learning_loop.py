"""Tests Phase 12 — Learning Loop (LEARN-01, LEARN-04).

Wave 0 RED: Tests LEARN-01 (correction capture) et LEARN-04 (live threshold).
Tests gate/recalib (LEARN-02/03) marqués skip — implémentés en Plans 02/03.

Intégration réelle Postgres (pas de mock DB — règle projet).
"""
from __future__ import annotations

import pytest
from httpx import AsyncClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession


# ---------------------------------------------------------------------------
# LEARN-01 — Correction capture (feedback_logs)
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_correction_creates_feedback_log(
    async_client: AsyncClient,
    db_session: AsyncSession,
    admin_key: str,
) -> None:
    """POST reply avec is_correction=true → exactement une feedback_logs row status=pending.

    LEARN-01 — vérification : row créée, status=pending, corrected_answer == reply content,
    conversation_id correspond à la conversation cible.
    """
    from src.models.feedback_log import FeedbackLog
    from src.models.conversation import Conversation
    from src.models.message import Message

    # Seed : conversation escalated + premier message utilisateur
    conv = Conversation(status="escalated", channel="admin")
    db_session.add(conv)
    await db_session.flush()

    user_msg = Message(
        conversation_id=conv.id,
        role="user",
        content="Quel est le statut de ma commande ?",
    )
    db_session.add(user_msg)
    await db_session.commit()

    # Appel endpoint
    reply_content = "Votre commande est en cours de livraison."
    resp = await async_client.post(
        f"/admin/inbox/{conv.id}/reply",
        json={"content": reply_content, "is_correction": True},
        headers={"X-Admin-Key": admin_key},
    )
    assert resp.status_code == 200

    # Vérification row feedback_logs
    await db_session.refresh(conv)
    result = await db_session.execute(
        select(FeedbackLog).where(FeedbackLog.conversation_id == conv.id)
    )
    rows = result.scalars().all()

    assert len(rows) == 1, f"Attendu 1 feedback_log, obtenu {len(rows)}"
    fl = rows[0]
    assert fl.status == "pending"
    assert fl.corrected_answer == reply_content
    assert fl.conversation_id == conv.id

    # Cleanup
    await db_session.delete(fl)
    await db_session.execute(
        __import__("sqlalchemy").delete(Message).where(Message.conversation_id == conv.id)
    )
    await db_session.delete(conv)
    await db_session.commit()


@pytest.mark.asyncio
async def test_feedback_log_original_question(
    async_client: AsyncClient,
    db_session: AsyncSession,
    admin_key: str,
) -> None:
    """original_question = premier message utilisateur de la conversation.

    LEARN-01 — le contenu du champ original_question dans feedback_logs doit correspondre
    au premier Message(role='user') de la conversation (ordonné par created_at ASC).
    """
    from src.models.feedback_log import FeedbackLog
    from src.models.conversation import Conversation
    from src.models.message import Message

    conv = Conversation(status="escalated", channel="admin")
    db_session.add(conv)
    await db_session.flush()

    first_question = "Où est mon colis ?"
    user_msg = Message(
        conversation_id=conv.id,
        role="user",
        content=first_question,
    )
    db_session.add(user_msg)
    await db_session.commit()

    resp = await async_client.post(
        f"/admin/inbox/{conv.id}/reply",
        json={"content": "Votre colis est parti.", "is_correction": True},
        headers={"X-Admin-Key": admin_key},
    )
    assert resp.status_code == 200

    result = await db_session.execute(
        select(FeedbackLog).where(FeedbackLog.conversation_id == conv.id)
    )
    rows = result.scalars().all()
    assert len(rows) == 1
    fl = rows[0]
    assert fl.original_question == first_question

    # Cleanup
    await db_session.delete(fl)
    await db_session.execute(
        __import__("sqlalchemy").delete(Message).where(Message.conversation_id == conv.id)
    )
    await db_session.delete(conv)
    await db_session.commit()


@pytest.mark.asyncio
async def test_plain_reply_creates_no_feedback_log(
    async_client: AsyncClient,
    db_session: AsyncSession,
    admin_key: str,
) -> None:
    """POST reply sans is_correction (ou is_correction=false) → zéro feedback_logs row.

    LEARN-01 opt-in guard — la correction est volontaire, pas automatique.
    Une réponse humaine classique ne doit PAS créer de row dans feedback_logs.
    """
    from src.models.feedback_log import FeedbackLog
    from src.models.conversation import Conversation
    from src.models.message import Message

    conv = Conversation(status="escalated", channel="admin")
    db_session.add(conv)
    await db_session.flush()

    user_msg = Message(
        conversation_id=conv.id,
        role="user",
        content="Comment retourner un article ?",
    )
    db_session.add(user_msg)
    await db_session.commit()

    # Réponse sans is_correction (doit être False par défaut)
    resp = await async_client.post(
        f"/admin/inbox/{conv.id}/reply",
        json={"content": "Voici la procédure de retour.", "is_correction": False},
        headers={"X-Admin-Key": admin_key},
    )
    assert resp.status_code == 200

    result = await db_session.execute(
        select(FeedbackLog).where(FeedbackLog.conversation_id == conv.id)
    )
    rows = result.scalars().all()
    assert len(rows) == 0, f"Attendu 0 feedback_log, obtenu {len(rows)}"

    # Cleanup
    await db_session.execute(
        __import__("sqlalchemy").delete(Message).where(Message.conversation_id == conv.id)
    )
    await db_session.delete(conv)
    await db_session.commit()


# ---------------------------------------------------------------------------
# LEARN-04 — Live threshold (get_auto_send_threshold)
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_threshold_fallback(db_session: AsyncSession) -> None:
    """get_auto_send_threshold retourne settings.CONFIDENCE_THRESHOLD si row absente.

    LEARN-04 — fallback sur la config statique quand system_config est vide.
    Teste aussi le cas session=None (wrapper transparent tests unitaires).
    """
    from src.models.system_config import get_auto_send_threshold, SystemConfig
    from src.config import settings

    # S'assurer qu'il n'y a pas de row id=1 (ou la supprimer)
    existing = await db_session.get(SystemConfig, 1)
    if existing is not None:
        await db_session.delete(existing)
        await db_session.commit()

    # Fallback sur settings quand aucune row
    threshold = await get_auto_send_threshold(db_session)
    assert threshold == settings.CONFIDENCE_THRESHOLD, (
        f"Attendu {settings.CONFIDENCE_THRESHOLD}, obtenu {threshold}"
    )

    # Fallback sur settings quand session=None
    threshold_none = await get_auto_send_threshold(None)
    assert threshold_none == settings.CONFIDENCE_THRESHOLD, (
        f"session=None devrait retourner {settings.CONFIDENCE_THRESHOLD}, obtenu {threshold_none}"
    )


@pytest.mark.asyncio
async def test_threshold_reloads_without_restart(db_session: AsyncSession) -> None:
    """get_auto_send_threshold reflète la valeur courante de system_config sans redémarrage.

    LEARN-04 — le SELECT est fait à chaque appel (pas de cache mémoire).
    Seed row à 0.90, appel → 0.90. UPDATE à 0.72, appel → 0.72 (même session).
    """
    from src.models.system_config import get_auto_send_threshold, SystemConfig
    from sqlalchemy import update as sa_update

    # Créer ou mettre à jour la row id=1 à 0.90
    existing = await db_session.get(SystemConfig, 1)
    if existing is not None:
        await db_session.execute(
            sa_update(SystemConfig).where(SystemConfig.id == 1).values(auto_send_threshold=0.90)
        )
    else:
        db_session.add(SystemConfig(id=1, auto_send_threshold=0.90))
    await db_session.commit()

    # Expirer le cache de session pour forcer un vrai SELECT
    db_session.expire_all()
    threshold_1 = await get_auto_send_threshold(db_session)
    assert abs(threshold_1 - 0.90) < 1e-9, f"Attendu 0.90, obtenu {threshold_1}"

    # Mettre à jour en DB directement
    await db_session.execute(
        sa_update(SystemConfig).where(SystemConfig.id == 1).values(auto_send_threshold=0.72)
    )
    await db_session.commit()

    # Expirer pour que le prochain get() fasse un SELECT frais
    db_session.expire_all()
    threshold_2 = await get_auto_send_threshold(db_session)
    assert abs(threshold_2 - 0.72) < 1e-9, (
        f"Attendu 0.72 après UPDATE, obtenu {threshold_2} (cache non invalidé ?)"
    )

    # Cleanup — remettre à 0.85 (valeur seed migration)
    await db_session.execute(
        sa_update(SystemConfig).where(SystemConfig.id == 1).values(auto_send_threshold=0.85)
    )
    await db_session.commit()


# ---------------------------------------------------------------------------
# LEARN-02 / LEARN-03 — Stubs (implémentés dans Plans 02/03)
# ---------------------------------------------------------------------------

@pytest.mark.skip(reason="implemented in Plan 02")
@pytest.mark.asyncio
async def test_gate_rejects_low_score(db_session: AsyncSession) -> None:
    """gate_correction_job score < 0.85 → status=rejected, pas de chunk en DB."""
    ...


@pytest.mark.skip(reason="implemented in Plan 02")
@pytest.mark.asyncio
async def test_gate_promotes_high_score(db_session: AsyncSession) -> None:
    """gate_correction_job score >= 0.85 → status=promoted, chunk visible via RAG."""
    ...


@pytest.mark.skip(reason="implemented in Plan 03")
@pytest.mark.asyncio
async def test_recalib_writes_threshold(db_session: AsyncSession) -> None:
    """recalibrate_threshold_job écrit SystemConfig avec EWMA clamped."""
    ...


@pytest.mark.skip(reason="implemented in Plan 03")
def test_ewma_clamped() -> None:
    """EWMA bornée [0.70, 0.95] toujours respectée."""
    ...
