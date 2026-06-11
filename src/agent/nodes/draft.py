"""Nœud draft — rédaction contrainte au contexte RAG (GUARD-01, GA3).

Le draft ne peut citer que les passages fournis dans le contexte (LLM01 OWASP).
Si aucun passage n'est disponible, retourne draft=None → signal pour escalade.

Sécurité T-04-04 / T-04-05 :
- Le system prompt est construit avec `.format()` sur context_block uniquement.
- Le message client va dans le rôle `user` — jamais interpolé dans le system.
"""
from __future__ import annotations

import json
import logging

from litellm import acompletion

from src.agent.state import AgentState
from src.config import settings

logger = logging.getLogger(__name__)

# Le {context_block} est rempli avec des passages contrôlés — jamais avec l'input client
DRAFT_SYSTEM = """Tu es un agent de support client.
Réponds UNIQUEMENT à partir des passages fournis dans CONTEXTE.
Si les passages ne contiennent pas la réponse, réponds exactement :
{{"draft": null, "citations": []}}
Sinon, retourne un JSON avec :
- "draft" : réponse en français, concise, basée uniquement sur le contexte
- "citations" : liste des "id" des passages utilisés (au moins 1)

CONTEXTE :
{context_block}"""


async def draft_node(state: AgentState) -> dict:
    """Rédige un draft contraint au contexte RAG (GUARD-01).

    Args:
        state: AgentState avec 'passages' et 'message'.

    Returns:
        dict partiel {"draft": str | None, "citations": list[str]}.
    """
    passages = state.get("passages") or []

    # GUARD-01 : aucun passage → draft null, signal d'escalade pour guardrail_node
    if not passages:
        return {"draft": None, "citations": []}

    context_block = "\n\n".join(f'[id:{p["id"]}] {p["text"]}' for p in passages)
    prompt = DRAFT_SYSTEM.format(context_block=context_block)

    try:
        response = await acompletion(
            model=settings.DRAFT_MODEL,
            api_base=settings.LITELLM_BASE_URL,
            api_key=settings.LITELLM_MASTER_KEY,
            response_format={"type": "json_object"},
            messages=[
                {"role": "system", "content": prompt},
                {"role": "user", "content": state["message"]},
            ],
            max_tokens=512,
            temperature=0.1,
        )
        data = json.loads(response.choices[0].message.content)
        return {
            "draft": data.get("draft"),
            "citations": data.get("citations") or [],
        }
    except Exception:
        logger.exception("draft_node: erreur lors de la rédaction — draft=None")
        return {"draft": None, "citations": []}
