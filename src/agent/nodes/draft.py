"""Nœud draft — rédaction contrainte au contexte RAG (GUARD-01, GA3).

Le draft ne peut citer que les passages fournis dans le contexte (LLM01 OWASP).
Si aucun passage n'est disponible, retourne draft=None → signal pour escalade.

Sécurité T-04-04 / T-04-05 :
- Le system prompt est construit avec `.format()` sur context_block uniquement.
- Le message client va dans le rôle `user` — jamais interpolé dans le system.

Streaming Phase 5 (CHAN-02) :
- Tokens streamés via get_stream_writer() (LangGraph contextvars).
- response_format retiré (incompatible stream=True — Pitfall 1 RESEARCH).
- JSON accumulé après le stream et parsé une fois le flux terminé.
"""
from __future__ import annotations

import json
import logging

from src.agent.llm_json import parse_llm_json
from src.agent.stream_util import safe_stream_writer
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
- "citations" : liste des identifiants des passages utilisés (au moins 1).
  L'identifiant est la valeur APRÈS `id:` dans le marqueur [id:VALEUR], par exemple
  si le passage est marqué [id:abc123:0], citer "abc123:0" (sans le préfixe "id:").

CONTEXTE :
{context_block}"""


async def draft_node(state: AgentState) -> dict:
    """Rédige un draft contraint au contexte RAG (GUARD-01), avec token streaming.

    Utilise get_stream_writer() (LangGraph contextvar) pour pousser chaque token
    dans le flux SSE. Fonctionne en no-op si appelé hors contexte graph (tests unitaires).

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

    # Runtime-injected via contextvars — no-op réel si appelé hors graph (safe_stream_writer)
    stream_writer = safe_stream_writer()

    try:
        response = await acompletion(
            model=settings.DRAFT_MODEL,
            api_base=settings.LITELLM_BASE_URL,
            api_key=settings.LITELLM_MASTER_KEY,
            # NB: response_format=json_object retiré — incompatible stream=True (Pitfall 1)
            # Le system prompt demande du JSON textuel ; on parse après accumulation
            messages=[
                {"role": "system", "content": prompt},
                {"role": "user", "content": state["message"]},
            ],
            max_tokens=512,
            temperature=0.1,
            stream=True,
        )

        full_content: list[str] = []
        async for chunk in response:
            delta = chunk.choices[0].delta.content or ""
            if delta:
                full_content.append(delta)
        # NB: on n'émet PAS les tokens bruts ici — le LLM génère du JSON
        # ({"draft": "...", "citations": [...]}) donc streamer les deltas bruts
        # afficherait du JSON dans la bulle widget (BUG-1).
        # On parse d'abord, puis on émet le texte du draft mot par mot.

        # Parse JSON concaténé — accumulé après le stream LLM
        raw = "".join(full_content)
        if not raw.strip():
            # Fournisseur qui renvoie un flux vide sans erreur : pas de draft → escalade
            logger.warning("draft_node: flux LLM vide (model=%s) — draft=None", settings.DRAFT_MODEL)
            return {"draft": None, "citations": []}

        draft_text: str | None = None
        citations: list[str] = []
        try:
            data = parse_llm_json(raw)
            draft_text = data.get("draft")
            citations = data.get("citations") or []
        except json.JSONDecodeError:
            # Fallback : contenu brut comme draft, pas de citations
            draft_text = raw

        # Streamer le texte du draft parsé mot par mot (effet visuel conservé)
        if draft_text:
            words = draft_text.split(" ")
            for i, word in enumerate(words):
                token = word if i == 0 else " " + word
                stream_writer({"type": "token", "delta": token})

        return {"draft": draft_text, "citations": citations}

    except Exception:
        logger.exception("draft_node streaming: erreur lors de la rédaction — draft=None")
        return {"draft": None, "citations": []}
