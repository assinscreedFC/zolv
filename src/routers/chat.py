"""Router chat public — endpoint POST /chat (SSE + persistance + bornes DoS).

Premier endpoint public du produit (CHAN-02, CHAN-03).
Sécurité : rate-limit slowapi (T-05-01), bornes DoS message (T-05-05),
conversation_id server-issued UUID4 (T-05-04), CORS via main.py (T-05-09),
PII jamais loggée (T-05-07), citations URL filtrées (T-05-06).

Refactor CHAN-04 : normalisation entrante via WidgetAdapter (Plan 07-04).
Le canal widget est maintenant explicitement routé via le protocole ChannelAdapter.
Comportement SSE, session DB, rate-limit et bornes DoS restent inchangés.

OBS-04 : hook LLM-as-judge asynchrone fire-and-forget (Plan 08-04).
"""
from __future__ import annotations

import json
import logging
from collections.abc import AsyncGenerator
from typing import Optional
from urllib.parse import urlparse
from uuid import UUID

from fastapi import APIRouter, Request
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field

from src.agent.streaming import run_agent_stream
from src.channels.widget import WidgetAdapter
from src.db import async_session_factory
from src.eval.llm_judge import maybe_enqueue_judge
from src.models.conversation import Conversation
from src.models.message import Message
from src.rate_limit import limiter
from src.config import settings

logger = logging.getLogger(__name__)

router = APIRouter(prefix="", tags=["chat"])

# Singleton pur DTO — aucun état mutable, aucune dépendance DB (Pitfall 5 RESEARCH)
_widget_adapter = WidgetAdapter()


class ChatRequest(BaseModel):
    """Corps de la requête POST /chat.

    message borné à 2000 chars (DoS protection T-05-05).
    conversation_id optionnel — si absent, le serveur en génère un (T-05-04).
    """

    message: str = Field(..., min_length=1, max_length=2000)
    conversation_id: Optional[UUID] = None
    # site optionnel (data-site du widget) — ignoré en v0, présent pour compatibilité
    site: Optional[str] = None


def safe_citation_url(url: str | None) -> str | None:
    """Filtre les URLs de citation — ne garde que http/https (T-05-06 anti-XSS lien).

    Args:
        url: URL de citation brute depuis la réponse LLM.

    Returns:
        L'URL si le scheme est http ou https, None sinon (javascript:, data:, etc.).
    """
    if not url:
        return None
    parsed = urlparse(url)
    if parsed.scheme not in ("http", "https"):
        return None
    return url


@router.post("/chat")
@limiter.limit(settings.CHAT_RATE_LIMIT)
async def chat_endpoint(body: ChatRequest, request: Request) -> StreamingResponse:
    """Endpoint public POST /chat — retourne un flux SSE text/event-stream.

    Crée ou récupère la conversation, persiste le message utilisateur,
    streame la réponse agent, puis persiste la réponse assistant.

    CHAN-04 : normalisation via WidgetAdapter.parse_message (Plan 07-04).
    Le WidgetAdapter est un pur DTO — aucun accès DB dans l'adapter lui-même.
    async_session_factory reste importé au module level pour que le patch conftest
    NullPool (src.routers.chat.async_session_factory) continue de fonctionner.

    OBS-04 : maybe_enqueue_judge appelé après persistance assistant (fire-and-forget).
    Le sampler est déjà fire-and-forget en interne — jamais de propagation d'exception.

    Note sécurité : body.message n'est jamais loggé (T-05-07 — anti-PII RGPD).
    """
    normalized = await _widget_adapter.parse_message(body)
    conv_id = normalized.conversation_id
    message_text = normalized.text

    async def event_generator() -> AsyncGenerator[str, None]:
        # Session ouverte à l'intérieur du générateur — fermée même sur GeneratorExit
        # (Pitfall 6 RESEARCH — connexion proprement libérée si client coupe le stream)
        async with async_session_factory() as session:
            # get-or-create Conversation
            conv = await session.get(Conversation, conv_id)
            if not conv:
                conv = Conversation(id=conv_id, status="open", channel="widget")
                session.add(conv)
                await session.commit()

            # Persister le message utilisateur (PII — jamais loggé T-05-07)
            user_msg = Message(
                conversation_id=conv_id,
                role="user",
                content=message_text,
            )
            session.add(user_msg)
            await session.commit()

            # Streamer l'agent et accumuler le draft
            full_draft = ""
            _judge_contexts: list[str] = []  # OBS-04 — contextes capturés depuis l'event done
            async for sse_event in run_agent_stream(message_text, conv_id, session):
                # Accumuler les tokens pour persistance post-stream
                if sse_event.get("type") == "token":
                    full_draft += sse_event.get("delta", "")

                # Filtrer les URLs de citation dans l'event done (T-05-06)
                if sse_event.get("type") == "done":
                    raw_citations = sse_event.get("citations") or []
                    filtered = []
                    for c in raw_citations:
                        if isinstance(c, dict):
                            c = dict(c)
                            c["url"] = safe_citation_url(c.get("url"))
                            filtered.append(c)
                        else:
                            filtered.append(c)
                    sse_event = {**sse_event, "citations": filtered}
                    # Garantir que conversation_id est présent dans done (T-05-04)
                    if not sse_event.get("conversation_id"):
                        sse_event = {**sse_event, "conversation_id": str(conv_id)}
                    # OBS-04 — capturer les textes de contexte pour le juge (hors hot-path)
                    _judge_contexts = [
                        c.get("text", "") for c in raw_citations if isinstance(c, dict)
                    ]

                yield f"event: {sse_event['type']}\ndata: {json.dumps(sse_event)}\n\n"

            # Persister la réponse assistant après le stream complet
            if full_draft:
                assistant_msg = Message(
                    conversation_id=conv_id,
                    role="assistant",
                    content=full_draft,
                )
                session.add(assistant_msg)
                await session.commit()

            # OBS-04 — échantillonnage LLM-as-judge hors hot-path (fire-and-forget)
            # maybe_enqueue_judge avale toutes ses exceptions en interne (T-08-17).
            # L'enqueue Redis est rapide (< quelques ms post-stream) — pas de create_task
            # orphelin qui risquerait d'être annulé à la fermeture du générateur SSE.
            if full_draft:
                await maybe_enqueue_judge(conv_id, full_draft, _judge_contexts)

    return StreamingResponse(
        event_generator(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "X-Accel-Buffering": "no",  # désactive le buffering nginx/proxy (Pitfall 2)
        },
    )
