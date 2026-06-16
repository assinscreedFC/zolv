"""Worker Arq — jobs d'ingestion asynchrones (D-07).

Session DB propre par job via async_scoped_session + on_job_start/on_job_end
(Pattern 6 — 02-RESEARCH.md). Cleanup fichier tmp upload en finally (Pitfall 5).
"""
import logging
import os
import uuid
from contextvars import ContextVar

from arq.connections import RedisSettings
from sqlalchemy.ext.asyncio import AsyncSession, async_scoped_session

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

    session = ScopedSession()
    try:
        result = await run_agent(text, uuid.UUID(conversation_id), session)
        await session.commit()
    except Exception:
        await session.rollback()
        raise

    adapter = _build_async_adapter(channel)
    if adapter is not None:
        await adapter.send_reply(
            external_id,
            result.get("draft") or "",
            result.get("citations") or [],
        )


class WorkerSettings:
    """WorkerSettings Arq — jobs d'ingestion + scoped session (D-07)."""

    functions = [ping, ingest_upload_job, ingest_crawl_job, llm_judge_job, channel_agent_job]
    on_job_start = on_job_start
    on_job_end = on_job_end
    redis_settings = RedisSettings.from_dsn(str(settings.REDIS_URL))
