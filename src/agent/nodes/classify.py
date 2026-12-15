"""Nœud classify — classification d'intention via LiteLLM JSON (AGENT-01, GA2).

Taxonomie : kb_question, order_status, return, smalltalk, other.
Fallback "other" si JSON malformé ou intent hors-taxonomie.

Sécurité T-04-04 : le message client va dans le rôle `user` uniquement.
Le system prompt est une constante — jamais interpolé avec l'input utilisateur.
"""
from __future__ import annotations

import logging

from src.agent.llm_json import parse_llm_json
from src.agent.stream_util import safe_stream_writer
from litellm import acompletion

from src.agent.state import INTENTS, AgentState
from src.config import settings

logger = logging.getLogger(__name__)

# Prompt système statique — ne jamais interpoler avec state["message"] (T-04-04)
CLASSIFY_SYSTEM = """Tu es un classificateur d'intentions de support client.
Réponds UNIQUEMENT en JSON valide avec la clé "intent".
Valeurs possibles : kb_question, order_status, return, smalltalk, other.
- kb_question : question sur la base de connaissance (politique, FAQ, procédures)
- order_status : demande de statut de commande
- return : demande de retour ou remboursement
- smalltalk : conversation hors-sujet support (salutations, météo, etc.)
- other : tout autre message non classifiable
Exemple : {"intent": "kb_question"}"""


async def classify_node(state: AgentState) -> dict:
    """Classifie l'intention du message client (AGENT-01).

    Émet un event de statut SSE via get_stream_writer() (Phase 5 — CHAN-02).

    Args:
        state: AgentState avec au minimum le champ 'message'.

    Returns:
        dict partiel {"intent": str} — valeur dans INTENTS.
    """
    safe_stream_writer()({"type": "status", "step": "classify", "label": "Analyse en cours…"})
    try:
        response = await acompletion(
            model=settings.CLASSIFY_MODEL,
            api_base=settings.LITELLM_BASE_URL,
            api_key=settings.LITELLM_MASTER_KEY,
            response_format={"type": "json_object"},
            messages=[
                {"role": "system", "content": CLASSIFY_SYSTEM},
                {"role": "user", "content": state["message"]},
            ],
            max_tokens=50,
            temperature=0.0,
        )
        content = response.choices[0].message.content
        data = parse_llm_json(content)
        intent = data.get("intent", "other")
        if intent not in INTENTS:
            intent = "other"
    except Exception:
        logger.exception("classify_node: erreur lors de la classification — fallback 'other'")
        intent = "other"

    return {"intent": intent}
