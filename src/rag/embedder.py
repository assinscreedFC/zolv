"""Embedding de requête pour le pipeline RAG.

Wrapper minimaliste autour de embed_texts (src.ingestion.embedder) pour
embedder une requête en un seul appel réseau (anti-pattern : pas de boucle).
"""
from __future__ import annotations

from src.ingestion.embedder import embed_texts


async def embed_query(query: str) -> list[float]:
    """Embed une requête en un vecteur de dimension settings.EMBED_DIM (1024).

    Délègue à embed_texts([query]) — un seul appel réseau.

    Args:
        query: Texte de la requête utilisateur.

    Returns:
        list[float] — vecteur d'embedding de dimension 1024.
    """
    vectors = await embed_texts([query])
    return vectors[0]
