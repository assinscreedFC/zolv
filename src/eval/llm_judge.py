"""LLM-as-judge échantillonné asynchrone (OBS-04).

Design :
- maybe_enqueue_judge() échantillonne ~SAMPLE_RATE des réponses et enqueue un job Arq
  sans bloquer le hot-path (fire-and-forget strict — T-08-17).
- llm_judge_job() score la fidélité via LiteLLM proxy souverain (zéro egress) et poste
  le score sur un span OTel (pas de langfuse en v2.0 LOCAL-ONLY).
- Pool Arq singleton lazy — un seul pool par process (Pitfall 5 RESEARCH).
- Aucun log de draft ni contexts — PII potentiel (T-06-11, T-08-18).
- Exception dans le sampler ou le job jamais propagée vers le client (fire-and-forget).
"""
from __future__ import annotations

import random
import re
from typing import Any
from uuid import UUID

from src.config import settings

# ---------------------------------------------------------------------------
# Constante d'échantillonnage
# ---------------------------------------------------------------------------

SAMPLE_RATE: float = settings.LLM_JUDGE_SAMPLE_RATE  # défaut 0.08 (8%)

# ---------------------------------------------------------------------------
# Pool Arq singleton lazy (Pitfall 5 — un pool par process, pas par réponse)
# ---------------------------------------------------------------------------

_arq_pool_singleton: Any = None


async def _get_or_create_pool() -> Any:
    """Retourne le pool Arq singleton, le crée si nécessaire (lazy)."""
    global _arq_pool_singleton
    if _arq_pool_singleton is None:
        from arq import create_pool
        from arq.connections import RedisSettings

        _arq_pool_singleton = await create_pool(
            RedisSettings.from_dsn(str(settings.REDIS_URL))
        )
    return _arq_pool_singleton


# ---------------------------------------------------------------------------
# Sampler fire-and-forget
# ---------------------------------------------------------------------------


async def maybe_enqueue_judge(
    conversation_id: UUID,
    draft: str,
    contexts: list[str],
) -> None:
    """Enqueue un job llm_judge_job avec probabilité SAMPLE_RATE.

    Fire-and-forget strict (T-08-17) :
    - Si random() > SAMPLE_RATE : retourne immédiatement sans enqueue.
    - En cas d'exception (Redis down, pool indisponible...) : avale l'erreur
      silencieusement, jamais propagée vers le client.
    - N'effectue aucun log du draft ou des contexts (T-06-11 — PII potentiel).
    """
    if random.random() > SAMPLE_RATE:
        return
    try:
        pool = await _get_or_create_pool()
        await pool.enqueue_job("llm_judge_job", str(conversation_id), draft, contexts)
    except Exception:
        pass  # fire-and-forget — jamais bloquer le hot-path (T-08-17)


# ---------------------------------------------------------------------------
# Job Arq — scoring LiteLLM + span OTel
# ---------------------------------------------------------------------------


async def llm_judge_job(
    ctx: dict,
    conversation_id: str,
    draft: str,
    contexts: list[str],
) -> None:
    """Job Arq asynchrone — score la fidélité du draft aux contexts.

    Score via LiteLLM proxy souverain (zéro egress — T-08-18).
    Poste le score numérique sur un span OTel (pas de langfuse v2.0 LOCAL-ONLY).
    Non-critique : toute exception est avalée (job background, n'affecte pas le client).
    """
    try:
        import litellm
        from opentelemetry import trace

        response = await litellm.acompletion(
            model=settings.LLM_JUDGE_MODEL,
            messages=[
                {
                    "role": "user",
                    "content": _build_judge_prompt(draft, contexts),
                }
            ],
            temperature=0,
            max_tokens=16,
            base_url=f"{settings.LITELLM_BASE_URL}/v1",
            api_key=settings.LITELLM_MASTER_KEY,
        )

        score = _parse_judge_score(response.choices[0].message.content)

        tracer = trace.get_tracer("zolv.judge")
        with tracer.start_as_current_span("llm_judge") as span:
            span.set_attribute("llm_judge.faithfulness", score)
            span.set_attribute("conversation.id", conversation_id)
    except Exception:
        pass  # job non-critique — jamais bloquer, jamais propager (T-08-17)


# ---------------------------------------------------------------------------
# Helpers internes
# ---------------------------------------------------------------------------


def _build_judge_prompt(draft: str, contexts: list[str]) -> str:
    """Construit le prompt FR pour le juge de fidélité.

    Demande un score 0.0–1.0 mesurant si `draft` est fidèle aux `contexts`.
    Limite aux 5 premiers contextes pour éviter les dépassements de tokens.
    """
    ctx_block = "\n".join(
        f"[{i + 1}] {c}" for i, c in enumerate(contexts[:5])
    )
    return (
        "Tu es un juge de fidélité. Évalue si la réponse ci-dessous est fidèle "
        "aux contextes fournis.\n\n"
        f"Contextes :\n{ctx_block}\n\n"
        f"Réponse :\n{draft}\n\n"
        "Réponds UNIQUEMENT avec un score numérique entre 0.0 et 1.0 "
        "(1.0 = parfaitement fidèle, 0.0 = infidèle ou inventé)."
    )


def _parse_judge_score(text: str) -> float:
    """Parse un score 0.0–1.0 depuis la réponse du juge LLM.

    Stratégie :
    - Cherche le premier nombre flottant ou entier dans le texte.
    - Borne le résultat dans [0.0, 1.0].
    - Fallback neutre 0.5 si aucun nombre trouvé.
    """
    match = re.search(r"(-?\d+(?:\.\d+)?)", text)
    if match:
        raw = float(match.group(1))
        return min(1.0, max(0.0, raw))
    return 0.5  # fallback neutre
