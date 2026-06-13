"""WidgetAdapter — transformateur DTO pur pour le canal widget (CHAN-04).

Phase 7 : adaptateur pur DTO, aucune dépendance DB/async_session_factory.
Le get-or-create conversation reste dans chat.py pour cette phase (Pitfall 5 RESEARCH).
verify_request : toujours True (auth = CORS + rate-limit, T-05-01 / T-05-09).
parse_message  : utilise le conversation_id fourni ou génère un UUID4.
send_reply     : no-op — la réponse est déjà streamée via SSE dans /chat event_generator.
"""
from __future__ import annotations

import uuid
from typing import Any

from src.channels.base import ChannelAdapter, NormalizedMessage


class WidgetAdapter:
    """Adaptateur canal widget — satisfait ChannelAdapter structurellement (sans héritage).

    En Phase 7, cet adaptateur est un transformateur DTO pur :
    - Pas d'accès DB (pas d'import async_session_factory).
    - parse_message reçoit un ChatRequest Pydantic déjà parsé depuis /chat.
    - send_reply est un no-op (réponse déjà streamée SSE avant cet appel).
    """

    async def verify_request(self, request: Any) -> bool:
        """Retourne True — l'auth widget est assurée par CORS + rate-limit."""
        return True

    async def parse_message(self, request: Any) -> NormalizedMessage:
        """Transformer un ChatRequest en NormalizedMessage normalisé.

        Args:
            request: ChatRequest Pydantic (depuis /chat) — doit avoir .message et
                     .conversation_id (optionnel, UUID ou None).

        Returns:
            NormalizedMessage avec conversation_id résolu et channel='widget'.
        """
        conv_id: uuid.UUID = request.conversation_id or uuid.uuid4()
        return NormalizedMessage(
            conversation_id=conv_id,
            external_id=str(conv_id),  # widget : external_id == conversation_id
            channel="widget",
            text=request.message,
            sender_ref="widget-anonymous",  # PII : jamais loggée (T-7-07)
        )

    async def send_reply(
        self, external_id: str, text: str, citations: list[dict]
    ) -> None:
        """No-op — la réponse est déjà streamée via SSE dans /chat event_generator."""
        return None
