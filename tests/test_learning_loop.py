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
# LEARN-02 — Quality gate (gate_correction_job)
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_gate_rejects_low_score(
    db_session: AsyncSession,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """gate_correction_job score < 0.85 → status=rejected, zéro chunk indexé.

    LEARN-02 — le gate LiteLLM est patché pour retourner 0.4 (sous le seuil).
    Vérifie : status=rejected, faithfulness_score=0.4, zéro Document avec
    source_url correction://{id} en DB (jamais indexé — T-12-05).
    """
    import uuid as _uuid

    from sqlalchemy import select as sa_select

    from src.models.chunk import Chunk
    from src.models.conversation import Conversation
    from src.models.document import Document
    from src.models.feedback_log import FeedbackLog
    from src.repos.feedback_repo import create_feedback_log
    from src.worker import gate_correction_job

    # Seed : conversation + feedback_log status=pending
    conv = Conversation(status="resolved", channel="admin")
    db_session.add(conv)
    await db_session.flush()

    fl = await create_feedback_log(
        db_session,
        conversation_id=conv.id,
        original_question="Quel est le délai de retour ?",
        corrected_answer="Le délai de retour est de 30 jours.",
    )
    await db_session.commit()

    fl_id = fl.id
    source_url = f"correction://{fl_id}"

    # Patch LiteLLM judge — score bas (0.4 < 0.85).
    # litellm est un lazy import dans score_correction — on patche le module litellm
    # directement (même technique que les tests du sampler OBS-04).
    import litellm as _litellm

    class _FakeChoice:
        class message:
            content = "0.4"

    class _FakeResponse:
        choices = [_FakeChoice()]

    async def _fake_acompletion(**kwargs):
        return _FakeResponse()

    monkeypatch.setattr(_litellm, "acompletion", _fake_acompletion)

    # Capturer les ids avant expire_all() pour le cleanup (évite lazy-load hors greenlet)
    conv_id = conv.id

    # Exécuter le job directement (coroutine plain, pas besoin d'Arq)
    await gate_correction_job(ctx={}, feedback_log_id=str(fl_id))

    # Recharger depuis DB — expire_all() pour que le prochain get() soit un vrai SELECT
    db_session.expire_all()
    fl_refreshed = await db_session.get(FeedbackLog, fl_id)
    assert fl_refreshed is not None
    assert fl_refreshed.status == "rejected", f"Attendu rejected, obtenu {fl_refreshed.status}"
    assert fl_refreshed.faithfulness_score is not None
    assert abs(fl_refreshed.faithfulness_score - 0.4) < 1e-6

    # Zéro Document avec cette source_url (jamais indexé)
    doc_result = await db_session.execute(
        sa_select(Document).where(Document.source_url == source_url)
    )
    doc = doc_result.scalar_one_or_none()
    assert doc is None, f"Document ne devrait pas exister pour score < 0.85, trouvé: {doc}"

    # Cleanup
    import sqlalchemy as _sa
    from src.models.message import Message

    await db_session.execute(_sa.delete(FeedbackLog).where(FeedbackLog.id == fl_id))
    await db_session.execute(
        _sa.delete(Message).where(Message.conversation_id == conv_id)
    )
    await db_session.execute(
        _sa.delete(Conversation).where(Conversation.id == conv_id)
    )
    await db_session.commit()


@pytest.mark.asyncio
async def test_gate_promotes_high_score(
    db_session: AsyncSession,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """gate_correction_job score >= 0.85 → status=promoted, chunk visible via RAG.

    LEARN-02 — le gate LiteLLM est patché pour retourner 0.9 (au-dessus du seuil).
    Vérifie : status=promoted, promoted_at set, Document avec source_url
    correction://{id} existe, chunks avec vecteurs présents (retrievable via RAG).
    """
    import sqlalchemy as _sa

    from sqlalchemy import select as sa_select

    from src.models.chunk import Chunk
    from src.models.conversation import Conversation
    from src.models.document import Document
    from src.models.feedback_log import FeedbackLog
    from src.models.message import Message
    from src.repos.feedback_repo import create_feedback_log
    from src.worker import gate_correction_job

    # Seed : conversation + feedback_log status=pending
    conv = Conversation(status="resolved", channel="admin")
    db_session.add(conv)
    await db_session.flush()

    fl = await create_feedback_log(
        db_session,
        conversation_id=conv.id,
        original_question="Comment retourner un article ?",
        corrected_answer="Vous pouvez retourner un article dans les 30 jours suivant la réception.",
    )
    await db_session.commit()

    fl_id = fl.id
    source_url = f"correction://{fl_id}"

    # Patch LiteLLM judge — score haut (0.9 >= 0.85).
    # Même technique que le test de rejet : patch litellm module directement.
    import litellm as _litellm

    class _FakeChoice:
        class message:
            content = "0.9"

    class _FakeResponse:
        choices = [_FakeChoice()]

    async def _fake_acompletion(**kwargs):
        return _FakeResponse()

    monkeypatch.setattr(_litellm, "acompletion", _fake_acompletion)

    # Patch embed_texts — serveur Infinity non disponible hors Docker (règle projet:
    # seul le LLM judge call est patché; l'embedder est un appel réseau externe au même titre).
    import src.ingestion.embedder as _embedder

    async def _fake_embed(texts: list[str]) -> list[list[float]]:
        return [[0.1] * 1024 for _ in texts]

    monkeypatch.setattr(_embedder, "embed_texts", _fake_embed)

    # Patch ScopedSession dans worker.py — évite le bug cross-loop Windows asyncpg.
    # Le pool interne de ScopedSession est créé sur une loop différente de celle du test
    # (function-scope) → "Future attached to a different loop". On substitue une factory
    # NullPool sur la loop courante, exactement comme le conftest le fait pour les routers.
    from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
    from sqlalchemy.pool import NullPool
    from src.config import settings as _settings
    import src.worker as _worker_mod

    _null_engine = create_async_engine(str(_settings.DATABASE_URL), poolclass=NullPool)
    _null_factory = async_sessionmaker(_null_engine, class_=AsyncSession, expire_on_commit=False)

    original_scoped = _worker_mod.ScopedSession

    def _null_scoped_session():
        return _null_factory()

    monkeypatch.setattr(_worker_mod, "ScopedSession", _null_scoped_session)

    # Capturer les ids avant expire_all() pour le cleanup (évite lazy-load hors greenlet)
    conv_id = conv.id

    # Exécuter le job directement
    await gate_correction_job(ctx={}, feedback_log_id=str(fl_id))

    # Recharger depuis DB — expire_all() pour que les prochains gets soient des vrais SELECTs
    db_session.expire_all()
    fl_refreshed = await db_session.get(FeedbackLog, fl_id)
    assert fl_refreshed is not None
    assert fl_refreshed.status == "promoted", f"Attendu promoted, obtenu {fl_refreshed.status}"
    assert fl_refreshed.promoted_at is not None, "promoted_at doit être set"
    assert fl_refreshed.faithfulness_score is not None
    assert abs(fl_refreshed.faithfulness_score - 0.9) < 1e-6

    # Document avec source_url correction://{id} doit exister
    doc_result = await db_session.execute(
        sa_select(Document).where(Document.source_url == source_url)
    )
    doc = doc_result.scalar_one_or_none()
    assert doc is not None, f"Document devrait exister pour source_url={source_url}"
    assert doc.status == "indexed", f"Document devrait être indexed, obtenu {doc.status}"
    doc_id = doc.id

    # Chunks avec vecteurs présents (retrievable via RAG)
    chunk_result = await db_session.execute(
        sa_select(Chunk).where(Chunk.document_id == doc_id)
    )
    chunks = chunk_result.scalars().all()
    assert len(chunks) >= 1, f"Au moins 1 chunk attendu, obtenu {len(chunks)}"
    # Vérifier que les vecteurs sont présents (non None)
    chunks_with_vectors = [c for c in chunks if c.vector is not None]
    assert len(chunks_with_vectors) >= 1, "Au moins 1 chunk avec vecteur attendu (retrievable via RAG)"

    # Cleanup — supprimer chunks, document, feedback_log, messages, conversation
    await db_session.execute(_sa.delete(Chunk).where(Chunk.document_id == doc_id))
    await db_session.execute(_sa.delete(Document).where(Document.id == doc_id))
    await db_session.execute(_sa.delete(FeedbackLog).where(FeedbackLog.id == fl_id))
    await db_session.execute(
        _sa.delete(Message).where(Message.conversation_id == conv_id)
    )
    await db_session.execute(
        _sa.delete(Conversation).where(Conversation.id == conv_id)
    )
    await db_session.commit()


# ---------------------------------------------------------------------------
# LEARN-03 — Recalibration EWMA (recalibrate_threshold_job)
# ---------------------------------------------------------------------------

def test_ewma_clamped() -> None:
    """EWMA bornée [0.70, 0.95] toujours respectée — clamp dur (T-12-10).

    LEARN-03 — ewma_to_threshold applique un offset et clamp [MIN, MAX].
    Cas testés :
    - EWMA très basse (0.10) → clamped à LEARN_THRESHOLD_MIN (0.70)
    - EWMA très haute (0.99) → clamped à LEARN_THRESHOLD_MAX (0.95)
    - EWMA mid (0.80) → 0.80 + 0.05 = 0.85 (dans la plage, pas clampé)
    Aussi : compute_ewma pondère les valeurs récentes davantage que la moyenne.
    """
    from src.learning.recalibration import compute_ewma, ewma_to_threshold
    from src.config import settings

    # Clamp bas
    assert abs(ewma_to_threshold(0.10) - settings.LEARN_THRESHOLD_MIN) < 1e-9, (
        f"ewma_to_threshold(0.10) doit être clamped à {settings.LEARN_THRESHOLD_MIN}"
    )
    # Clamp haut
    assert abs(ewma_to_threshold(0.99) - settings.LEARN_THRESHOLD_MAX) < 1e-9, (
        f"ewma_to_threshold(0.99) doit être clamped à {settings.LEARN_THRESHOLD_MAX}"
    )
    # Valeur mid (0.80 + 0.05 = 0.85, dans la plage)
    mid = ewma_to_threshold(0.80)
    assert abs(mid - 0.85) < 1e-9, f"ewma_to_threshold(0.80) attendu 0.85, obtenu {mid}"

    # compute_ewma pondère les valeurs récentes davantage : [0.9, 0.9, 0.5] avec alpha=0.1
    # La valeur finale (0.5) a plus de poids que la moyenne simple (≈0.767)
    # EWMA = 0.9 → 0.9*0.1 + 0.9*0.9 = 0.9 → 0.5*0.1 + 0.9*0.9 = 0.86
    # Donc 0.86 > mean([0.9,0.9,0.5])=0.767 mais aussi plus proche de 0.9 que de 0.5
    result = compute_ewma([0.9, 0.9, 0.5], alpha=0.1)
    mean_val = (0.9 + 0.9 + 0.5) / 3
    # Le résultat doit être plus proche de 0.9 (valeurs anciennes dominantes) que de la moyenne
    assert result > mean_val, (
        f"compute_ewma([0.9,0.9,0.5], 0.1)={result:.4f} doit être > mean={mean_val:.4f}"
    )
    # Et en-dessous de 0.9 (légère correction par la valeur 0.5 finale)
    assert result < 0.9, f"compute_ewma ne doit pas dépasser la valeur max {result}"


@pytest.mark.asyncio
async def test_recalib_writes_threshold(db_session: AsyncSession) -> None:
    """recalibrate_threshold_job écrit SystemConfig avec EWMA clamped.

    LEARN-03 + LEARN-04 closure — intégration réelle Postgres.
    Seed : system_config row + conversations auto_sent avec confidence connue
    + feedback_logs dans la fenêtre 30j.
    Vérifie :
    1. Le job écrit un seuil clamped [0.70, 0.95] dans system_config.
    2. get_auto_send_threshold retourne la nouvelle valeur (hot-reload prouvé).
    3. Avec zéro feedback dans la fenêtre, le job ne touche pas au threshold (Pitfall 3).
    """
    import sqlalchemy as _sa
    from datetime import datetime, timedelta, timezone

    from sqlalchemy import update as sa_update

    from src.models.conversation import Conversation
    from src.models.feedback_log import FeedbackLog
    from src.models.system_config import SystemConfig, get_auto_send_threshold
    from src.worker import recalibrate_threshold_job

    # --- Setup : system_config row à 0.85 (valeur seed) ---
    existing = await db_session.get(SystemConfig, 1)
    if existing is None:
        db_session.add(SystemConfig(id=1, auto_send_threshold=0.85))
    else:
        await db_session.execute(
            sa_update(SystemConfig).where(SystemConfig.id == 1).values(auto_send_threshold=0.85)
        )
    await db_session.commit()

    # --- Seed : 3 conversations auto_sent avec confidence connue ---
    # EWMA([0.72, 0.74, 0.71], alpha=0.1) ≈ 0.72 → + 0.05 = 0.77 (dans [0.70, 0.95])
    confidences = [0.72, 0.74, 0.71]
    conv_ids = []
    fl_ids = []

    now_utc = datetime.now(timezone.utc)
    for i, conf in enumerate(confidences):
        conv = Conversation(status="auto_sent", channel="admin", confidence=conf)
        db_session.add(conv)
        await db_session.flush()
        conv_ids.append(conv.id)

        # feedback_log créé il y a (29-i) jours — dans la fenêtre 30j
        created = now_utc - timedelta(days=29 - i)
        fl = FeedbackLog(
            conversation_id=conv.id,
            original_question="Question test",
            corrected_answer="Réponse test",
            status="promoted",
            created_at=created,
        )
        db_session.add(fl)
        await db_session.flush()
        fl_ids.append(fl.id)

    await db_session.commit()

    # Patch ScopedSession dans worker.py — même pattern que test_gate_promotes_high_score
    # (évite Windows asyncpg cross-loop RuntimeError sur la session scopée)
    from sqlalchemy.ext.asyncio import AsyncSession as _AS, async_sessionmaker, create_async_engine
    from sqlalchemy.pool import NullPool
    from src.config import settings as _settings
    import src.worker as _worker_mod

    _null_engine = create_async_engine(str(_settings.DATABASE_URL), poolclass=NullPool)
    _null_factory = async_sessionmaker(_null_engine, class_=_AS, expire_on_commit=False)

    import pytest as _pytest
    # On ne peut pas utiliser monkeypatch ici (pas de fixture) — on patch manuellement
    _orig_scoped = _worker_mod.ScopedSession

    def _null_scoped():
        return _null_factory()

    _worker_mod.ScopedSession = _null_scoped  # type: ignore[assignment]
    try:
        # --- Appel direct du job ---
        await recalibrate_threshold_job(ctx={})

        # --- Vérification : threshold changé ---
        db_session.expire_all()
        new_threshold = await get_auto_send_threshold(db_session)
        assert new_threshold != 0.85, (
            f"Le threshold doit avoir changé depuis 0.85, obtenu {new_threshold}"
        )
        assert 0.70 <= new_threshold <= 0.95, (
            f"Threshold hors bornes [0.70, 0.95] : {new_threshold}"
        )

        # --- Hot-reload : get_auto_send_threshold reflète la valeur écrite ---
        # (decide_node appellerait cela sans redémarrage — LEARN-04 end-to-end)
        threshold_via_helper = await get_auto_send_threshold(db_session)
        assert abs(threshold_via_helper - new_threshold) < 1e-9, (
            f"get_auto_send_threshold doit retourner {new_threshold}, obtenu {threshold_via_helper}"
        )

        # --- Test Pitfall 3 : zéro feedback dans la fenêtre → threshold inchangé ---
        # Remettre threshold à 0.85, puis supprimer les feedback_logs (fenêtre vide)
        await db_session.execute(
            sa_update(SystemConfig).where(SystemConfig.id == 1).values(auto_send_threshold=0.85)
        )
        # Supprimer les feedback_logs pour vider la fenêtre
        for fl_id in fl_ids:
            await db_session.execute(
                _sa.delete(FeedbackLog).where(FeedbackLog.id == fl_id)
            )
        await db_session.commit()

        # Appeler le job avec fenêtre vide — ne doit PAS écrire
        await recalibrate_threshold_job(ctx={})

        db_session.expire_all()
        threshold_after_empty = await get_auto_send_threshold(db_session)
        assert abs(threshold_after_empty - 0.85) < 1e-9, (
            f"Fenêtre vide : threshold doit rester à 0.85, obtenu {threshold_after_empty}"
        )

    finally:
        _worker_mod.ScopedSession = _orig_scoped  # type: ignore[assignment]

        # Cleanup
        for fl_id in fl_ids:
            await db_session.execute(
                _sa.delete(FeedbackLog).where(FeedbackLog.id == fl_id)
            )
        for conv_id in conv_ids:
            await db_session.execute(
                _sa.delete(Conversation).where(Conversation.id == conv_id)
            )
        # Remettre threshold à la valeur seed
        await db_session.execute(
            sa_update(SystemConfig).where(SystemConfig.id == 1).values(auto_send_threshold=0.85)
        )
        await db_session.commit()
