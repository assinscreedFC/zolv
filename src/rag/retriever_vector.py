"""Retriever vectoriel cosine HNSW (pgvector) — RAG-01, D-03.

Utilise pgvector + HNSW avec ef_search paramétrable (Pitfall 2 RESEARCH.md :
SET LOCAL doit être dans la transaction active, pas en autocommit).

Sécurité : SET LOCAL n'accepte pas de bind param (commande utilitaire, pas une
requête planifiable → "syntax error at or near $1"). ef_search est donc coercé en
int() avant interpolation — toute valeur non entière lève ValueError (anti-injection).
La requête cosine est entièrement paramétrée via SQLAlchemy ORM.
"""
from __future__ import annotations

from sqlalchemy import select, text
from sqlalchemy.ext.asyncio import AsyncSession

from src.models.chunk import Chunk
from src.models.document import Document


async def vector_retrieve(
    session: AsyncSession,
    query_vector: list[float],
    top_k: int = 20,
    ef_search: int = 40,
) -> list[tuple[Chunk, Document]]:
    """Retourne les top_k chunks les plus proches par distance cosine.

    Exécute SET LOCAL hnsw.ef_search pour guider l'index HNSW, puis sélectionne
    les chunks + leur document jointé, triés par cosine_distance croissante.

    Args:
        session: Session SQLAlchemy async (doit être dans une transaction).
        query_vector: Vecteur de requête de dimension 1024.
        top_k: Nombre maximum de résultats à retourner (défaut 20).
        ef_search: Paramètre HNSW ef_search — compromis précision/vitesse (défaut 40).

    Returns:
        list[tuple[Chunk, Document]] — au plus top_k éléments, triés par
        distance cosine croissante (plus proche en premier).
    """
    # SET LOCAL scoped à la transaction. Pas de bind param possible (commande
    # utilitaire) → int() coerce la valeur, neutralisant toute injection (T-03-05).
    await session.execute(text(f"SET LOCAL hnsw.ef_search = {int(ef_search)}"))

    stmt = (
        select(Chunk, Document)
        .join(Document, Chunk.document_id == Document.id)
        .order_by(Chunk.vector.cosine_distance(query_vector))
        .limit(top_k)
    )

    result = await session.execute(stmt)
    return list(result.all())
