"""Worker Arq — jobs d'ingestion asynchrones (D-07).

Session DB propre par job via async_scoped_session + on_job_start/on_job_end
(Pattern 6 — 02-RESEARCH.md). Cleanup fichier tmp upload en finally (Pitfall 5).
"""
import logging
import os
import uuid
from contextvars import ContextVar

from arq import cron
from arq.connections import RedisSettings
from sqlalchemy.ext.asyncio import AsyncSession, async_scoped_session

from src.channels.base import reply_from_agent_result
from src.config import settings
from src.db import async_session_factory
from src.eval.llm_judge import llm_judge_job

logger = logging.getLogger(__name__)

# ContextVar pour isoler la session par job_id (Pattern 6)
_job_id_var: ContextVar[str] = ContextVar("job_id", default="default")

# Session scopée par job : chaque job_id obtient sa propre session
ScopedSession = async_scoped_session(
    async_session_factory,
    scopefunc=_job_id_var.get,
)


async def on_job_start(ctx: dict) -> None:
    """Initialise le scope de session pour ce job (Pattern 6)."""
    _job_id_var.set(ctx["job_id"])


async def on_job_end(ctx: dict) -> None:
    """Libère la session scopée après le job (Pattern 6)."""
    await ScopedSession.remove()


async def ping(ctx: dict) -> str:
    """Tâche noop de santé — garantit qu'Arq a au moins une fonction enregistrée."""
    return "pong"


async def ingest_upload_job(
    ctx: dict,
    document_id: str,
    tmp_path: str,
    filename: str,
) -> None:
    """Job Arq — ingère un fichier uploadé (D-07).

    Cleanup du fichier tmp en finally, même en cas d'échec (Pitfall 5, T-2-13).
    """
    from src.ingestion.pipeline import ingest_document

    session: AsyncSession = ScopedSession()
    try:
        await ingest_document(
            session,
            document_id,
            {"type": "upload", "tmp_path": tmp_path, "filename": filename},
        )
        await session.commit()
    except Exception:
        await session.rollback()
        raise
    finally:
        # T-2-13 — supprimer le fichier tmp même si le job échoue (Pitfall 5)
        if os.path.exists(tmp_path):
            os.unlink(tmp_path)


async def ingest_crawl_job(
    ctx: dict,
    document_id: str,
    start_url: str,
) -> None:
    """Job Arq — crawl et ingestion d'un site (D-07, D-09).

    Les pages en échec sont marquées failed individuellement (D-09).
    """
    from src.ingestion.pipeline import crawl_and_ingest

    session: AsyncSession = ScopedSession()
    try:
        await crawl_and_ingest(session, {"document_id": document_id}, start_url)
        await session.commit()
    except Exception:
        await session.rollback()
        raise


def _build_async_adapter(channel: str):
    """Build the adapter for an async channel directly (worker has no registry).

    The Arq worker process does not run main.py's lifespan → register_defaults()
    never runs → registry is empty here (Pitfall 7, 10-RESEARCH.md). Construct the
    adapter from a local import keyed by channel name.
    """
    if channel == "slack":
        from src.channels.slack import SlackAdapter

        return SlackAdapter()
    if channel == "whatsapp":
        from src.channels.whatsapp import WhatsAppAdapter

        return WhatsAppAdapter()
    return None


async def gate_correction_job(
    ctx: dict,
    feedback_log_id: str,
) -> None:
    """Job Arq — gate qualité asynchrone pour les corrections opérateur (LEARN-02).

    Score la correction via le juge LiteLLM souverain (zéro egress).
    score < LEARN_GATE_THRESHOLD → mark_rejected (jamais indexé).
    score >= LEARN_GATE_THRESHOLD → promote_correction (ingest Q/A KB) + mark_promoted.

    PII (original_question, corrected_answer) jamais loggé (T-12-09).
    """
    from uuid import UUID

    from src.eval.correction_gate import promote_correction, score_correction
    from src.repos.feedback_repo import (
        get_feedback_log,
        mark_promoted,
        mark_rejected,
        set_score,
    )

    fl_id = UUID(feedback_log_id)
    session: AsyncSession = ScopedSession()
    try:
        fl = await get_feedback_log(session, fl_id)
        if fl is None:
            logger.warning("gate_correction_job — feedback_log introuvable id=%s", fl_id)
            return

        # PII — ne pas logger original_question ni corrected_answer (T-12-09)
        score = await score_correction(fl.original_question, fl.corrected_answer)
        await set_score(session, fl_id, score)

        if score >= settings.LEARN_GATE_THRESHOLD:
            await promote_correction(session, fl_id, fl.original_question, fl.corrected_answer)
            await mark_promoted(session, fl_id)
        else:
            await mark_rejected(session, fl_id)

        await session.commit()
    except Exception:
        await session.rollback()
        raise


async def channel_agent_job(
    ctx: dict,
    channel: str,
    external_id: str,
    conversation_id: str,
    text: str,
) -> None:
    """Arq job — run agent + post reply for async channels (Slack, WhatsApp).

    Runs in the worker process: builds the adapter directly (NOT via registry).
    PII (external_id, text) never logged (T-7-09).
    """
    from src.agent.runner import run_agent
    from src.eval.llm_judge import maybe_enqueue_judge

    session = ScopedSession()
    try:
        result = await run_agent(text, uuid.UUID(conversation_id), session)
        await session.commit()
    except Exception:
        await session.rollback()
        raise

    # Brouillon escaladé jamais envoyé : le client reçoit le message d'attente
    reply_text, citations = reply_from_agent_result(result)

    adapter = _build_async_adapter(channel)
    if adapter is not None:
        await adapter.send_reply(external_id, reply_text, citations)

    # OBS-04 — échantillonnage LLM-as-judge pour les canaux async (Slack, WhatsApp).
    # Même couverture que le hot-path widget (chat.py) : seules les réponses envoyées
    # (auto_sent) sont jugées. Fire-and-forget : maybe_enqueue_judge
    # avale toutes ses exceptions en interne (T-08-17). PII (draft) jamais loggé.
    if result.get("decision") == "auto_sent" and result.get("draft"):
        draft = result["draft"]
        judge_contexts = [c.get("text", "") for c in citations if isinstance(c, dict)]
        await maybe_enqueue_judge(uuid.UUID(conversation_id), draft, judge_contexts)


async def recalibrate_threshold_job(ctx: dict) -> None:
    """Job Arq cron — recalibre le seuil auto-send par EWMA nightly (LEARN-03).

    Calcule une EWMA (alpha=LEARN_EWMA_ALPHA) sur les confidences des réponses
    auto-sent corrigées dans les LEARN_EWMA_WINDOW_DAYS derniers jours.
    Écrit le résultat clamped [LEARN_THRESHOLD_MIN, LEARN_THRESHOLD_MAX] dans
    system_config WHERE id=1 — rechargé à chaud sans redémarrage (LEARN-04).

    Guard Pitfall 3 (T-12-11) : si la fenêtre est vide, ne touche pas au threshold.
    Guard Pitfall 6 (T-12-12) : UPDATE uniquement, jamais INSERT.
    PII (T-12-13) : seuls le count et le threshold final sont loggés, jamais les
    confidences individuelles ni les données de correction.
    """
    from src.learning.recalibration import compute_ewma, ewma_to_threshold
    from src.repos.feedback_repo import get_corrected_auto_send_confidences, write_threshold

    session: AsyncSession = ScopedSession()
    try:
        vals = await get_corrected_auto_send_confidences(session)

        if not vals:
            # Pitfall 3 / T-12-11 — fenêtre vide : ne pas écraser un threshold sain
            logger.warning(
                "recalibrate_threshold_job — aucune donnée dans la fenêtre %d jours, threshold inchangé",
                settings.LEARN_EWMA_WINDOW_DAYS,
            )
            return

        ewma = compute_ewma(vals, settings.LEARN_EWMA_ALPHA)
        new_threshold = ewma_to_threshold(ewma)

        await write_threshold(session, new_threshold)
        await session.commit()

        # T-12-13 — log count + threshold uniquement, pas les confidences individuelles
        logger.info(
            "recalibrate_threshold_job — threshold recalibré count=%d ewma=%.4f new_threshold=%.4f",
            len(vals),
            ewma,
            new_threshold,
        )
    except Exception:
        await session.rollback()
        raise


class WorkerSettings:
    """WorkerSettings Arq — jobs d'ingestion + scoped session (D-07)."""

    functions = [ping, ingest_upload_job, ingest_crawl_job, llm_judge_job, channel_agent_job, gate_correction_job]
    # Pitfall 4 : cron_jobs est un attribut SÉPARÉ de functions.
    # recalibrate_threshold_job n'est pas enqueued manuellement — déclenché automatiquement.
    cron_jobs = [cron(recalibrate_threshold_job, hour=3, minute=0)]
    on_job_start = on_job_start
    on_job_end = on_job_end
    redis_settings = RedisSettings.from_dsn(str(settings.REDIS_URL))
