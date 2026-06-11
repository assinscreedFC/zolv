"""Batch embeddings via LiteLLM proxy (INGEST-03).

Un seul appel réseau pour N textes (anti-pattern: ne pas boucler).
Dimension cible : 1024 (bge-m3 self-host, D-01/D-02/D-03).
Secret LITELLM_MASTER_KEY jamais loggé (T-2-12).
"""
import logging

from openai import AsyncOpenAI

from src.config import settings

logger = logging.getLogger(__name__)


async def embed_texts(texts: list[str]) -> list[list[float]]:
    """Embed une liste de textes en un seul appel réseau (batch).

    Construit un client AsyncOpenAI à chaque appel pour permettre le mocking
    en tests (pas de singleton global). La construction est légère (<1 ms).

    Args:
        texts: Liste de textes à embedder.

    Returns:
        list[list[float]] — vecteurs de dimension settings.EMBED_DIM (1024).
        Retourne [] si texts est vide.
    """
    if not texts:
        return []

    client = AsyncOpenAI(
        base_url=settings.LITELLM_BASE_URL + "/v1",
        api_key=settings.LITELLM_MASTER_KEY,
    )
    response = await client.embeddings.create(
        model=settings.EMBED_MODEL,
        input=texts,
        # Infinity 0.0.77 exige encoding_format='float'|'base64' (rejette null en 422).
        encoding_format="float",
    )
    vectors = [item.embedding for item in response.data]

    # Vérification dimension — avertissement seulement, pas d'exception (T-2-12)
    for idx, vec in enumerate(vectors):
        if len(vec) != settings.EMBED_DIM:
            logger.warning(
                "Embedding idx=%d a dim=%d, attendu %d",
                idx,
                len(vec),
                settings.EMBED_DIM,
            )

    logger.debug("Embedded %d textes → dim %d", len(vectors), settings.EMBED_DIM)
    return vectors
