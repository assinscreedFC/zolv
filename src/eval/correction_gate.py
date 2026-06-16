"""Gate qualité asynchrone pour les corrections opérateur (LEARN-02).

Deux responsabilités :
- score_correction : mesure la cohérence Q/A via le juge LiteLLM souverain
  (zéro egress — T-12-07). Contexte synthétique ["Question : {q}"] — jamais vide
  (Pitfall 7 RESEARCH.md).
- promote_correction : injecte la paire Q/A dans la KB via ingest_document
  type="crawl_page" avec source_url=correction://{id} (idempotent — T-12-08).

Conventions :
- Aucun commit ici — la transaction est gérée par gate_correction_job.
- PII (original_question, corrected_answer, content) jamais loggé (T-12-09).
- Réutilise _build_judge_prompt + _parse_judge_score de llm_judge.py (Don't Hand-Roll).
"""
from __future__ import annotations

import logging
import uuid

from sqlalchemy.ext.asyncio import AsyncSession

from src.config import settings
from src.eval.llm_judge import _build_judge_prompt, _parse_judge_score

logger = logging.getLogger(__name__)


async def score_correction(
    original_question: str,
    corrected_answer: str,
) -> float:
    """Score la cohérence de la correction via le juge LiteLLM souverain.

    Construit un contexte synthétique à partir de la question originale
    (jamais vide — Pitfall 7) et mesure si corrected_answer y répond.
    Utilise le même juge LiteLLM proxy que llm_judge_job (zéro egress — T-12-07).

    PII : original_question et corrected_answer ne sont jamais loggés.

    Args:
        original_question: Premier message utilisateur (PII — ne pas logger).
        corrected_answer: Réponse corrigée par l'opérateur (PII — ne pas logger).

    Returns:
        Score de fidélité 0.0–1.0 (fallback neutre 0.5 si parsing échoue).
    """
    import litellm

    # Contexte synthétique auto-référentiel — jamais vide (Pitfall 7)
    synthetic_contexts = [f"Question : {original_question}"]

    prompt = _build_judge_prompt(corrected_answer, synthetic_contexts)

    response = await litellm.acompletion(
        model=settings.LLM_JUDGE_MODEL,
        messages=[{"role": "user", "content": prompt}],
        temperature=0,
        max_tokens=16,
        base_url=f"{settings.LITELLM_BASE_URL}/v1",
        api_key=settings.LITELLM_MASTER_KEY,
    )

    score = _parse_judge_score(response.choices[0].message.content)
    # PII — ne pas logger original_question ni corrected_answer
    logger.debug("correction scored faithfulness=%.3f", score)
    return score


async def promote_correction(
    session: AsyncSession,
    feedback_log_id: uuid.UUID,
    original_question: str,
    corrected_answer: str,
) -> None:
    """Ingère la paire Q/A dans la KB comme document synthétique.

    Idempotent : source_url=correction://{feedback_log_id} garantit qu'un replay
    ne duplique pas le document (upsert_document._find_existing — T-12-08).
    Le format "Q : ...\\n\\nR : ..." produit exactement 2 chunks via _chunk_crawl_page.

    PII : original_question et corrected_answer ne sont jamais loggés.

    Args:
        session: Session SQLAlchemy — pas de commit (l'appelant commit).
        feedback_log_id: UUID du feedback_log source (utilisé dans source_url).
        original_question: Question originale (PII — ne pas logger).
        corrected_answer: Réponse corrigée (PII — ne pas logger).
    """
    from src.ingestion.pipeline import ingest_document
    from src.repos.document_repo import upsert_document

    source_url = f"correction://{feedback_log_id}"

    doc = await upsert_document(
        session,
        {
            "source_type": "correction",
            "source_url": source_url,
            "filename": None,
            "content_hash": None,
            "title": f"Correction #{feedback_log_id}",
        },
    )

    # Format Q/A : double saut de ligne → 2 chunks propres via _chunk_crawl_page
    qa_text = f"Q : {original_question}\n\nR : {corrected_answer}"

    await ingest_document(
        session,
        doc.id,
        {
            "type": "crawl_page",
            "url": source_url,
            "title": "Correction FAQ",
            "text": qa_text,
        },
    )
    # PII — ne pas logger original_question ni corrected_answer (T-12-09)
    logger.info("correction promoted document_id=%s source_url=%s", doc.id, source_url)
