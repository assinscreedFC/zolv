"""Contrat d'abstraction canal — Protocol ChannelAdapter + DTO NormalizedMessage.

Module pur : aucune dépendance DB/SQLAlchemy — uniquement stdlib typing + dataclasses.
Toute implémentation concrète doit satisfaire ChannelAdapter structurellement
(pas d'héritage — structural Protocol, anti-pattern évité, cf. 07-RESEARCH.md).
"""
from __future__ import annotations

import uuid
from dataclasses import dataclass
from typing import Any, Protocol, runtime_checkable


ESCALATION_REPLY = "Un humain va vous répondre. Nous vous contacterons dès que possible."
"""Message envoyé au client quand l'agent escalade (même texte que le widget)."""


def reply_from_agent_result(result: dict[str, Any]) -> tuple[str, list[Any]]:
    """Texte et citations à envoyer au client selon la décision de l'agent.

    Seul un brouillon auto_sent (confiance au-dessus du seuil) part chez le client ;
    sinon le client reçoit le message d'attente et le brouillon reste dans l'inbox.
    """
    draft = result.get("draft")
    if result.get("decision") == "auto_sent" and draft:
        return draft, result.get("citations") or []
    return ESCALATION_REPLY, []


@dataclass(frozen=True)
class NormalizedMessage:
    """DTO immuable représentant un message normalisé quel que soit le canal.

    frozen=True : toute mutation lève FrozenInstanceError (T-7-05, règle immutabilité).
    """

    conversation_id: uuid.UUID
    """UUID de la conversation Zolv — issu de channel_ids ou généré à la première visite."""

    external_id: str
    """Identifiant natif du canal (chat_id Telegram, Message-ID email, etc.)."""

    channel: str
    """Nom du canal : 'widget' | 'email' | 'telegram' | 'slack' | 'whatsapp'."""

    text: str
    """Contenu texte normalisé du message entrant."""

    sender_ref: str
    """Référence expéditeur canal-native (email, user_id Telegram, numéro WA…)."""


class DroppedMessage(Exception):
    """Raised by an adapter's parse_message to signal the inbound was dropped
    (loop prevention CHAN-08). The router catches it and returns HTTP 200 —
    never 4xx (providers retry on non-200 → loop storm, RESEARCH Pitfall 4)."""


@runtime_checkable
class ChannelAdapter(Protocol):
    """Contrat structural pour tous les adaptateurs de canal (CHAN-04).

    @runtime_checkable : permet isinstance(adapter, ChannelAdapter) dans les tests.
    Trois méthodes async couvrent le cycle de vie d'un message entrant.
    """

    async def verify_request(self, request: Any) -> bool:
        """Vérifier l'authenticité de la requête entrante.

        Args:
            request: Objet requête brut (FastAPI Request, Pydantic model, dict…).

        Returns:
            True si la signature/token est valide, False sinon.
        """
        ...

    async def parse_message(
        self, request: Any, session: Any = None
    ) -> NormalizedMessage:
        """Parser la requête brute en NormalizedMessage.

        Args:
            request: Objet requête authentifiée (après verify_request).
            session: AsyncSession optionnelle pour résoudre/créer conversation_id
                (les canaux sans DB comme widget l'ignorent).

        Returns:
            NormalizedMessage avec conversation_id résolu ou créé.
        """
        ...

    async def send_reply(
        self, external_id: str, text: str, citations: list[dict]
    ) -> None:
        """Dispatcher la réponse vers le canal.

        Args:
            external_id: Identifiant natif du canal pour le destinataire.
            text: Texte de la réponse à envoyer.
            citations: Liste de citations (sources RAG) au format dict.

        Returns:
            None — no-op pour les canaux qui streamaient déjà la réponse (widget SSE).
        """
        ...
