"""Retriever lexical FTS français (Postgres websearch_to_tsquery) — RAG-01, D-02.

Utilise websearch_to_tsquery (Pitfall 5 RESEARCH.md : pas to_tsquery sur input
libre — websearch supporte les opérateurs booléens et n'échoue pas sur input
avec caractères spéciaux ni sur termes absents du dictionnaire).

Sécurité : query passe entièrement en bind param via func.* — jamais de
string-concat dans une expression SQL (T-03-04).
"""
from __future__ import annotations

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from src.models.chunk import Chunk
from src.models.document import Document


async def lexical_retrieve(
    session: AsyncSession,
    query: str,
    top_k: int = 20,
) -> list[tuple[Chunk, Document]]:
    """Retourne les top_k chunks matchant la requête via FTS français.

    Utilise websearch_to_tsquery('french', query) pour la robustesse sur les
    inputs libres (pas d'erreur syntaxe, supporte les opérateurs naturels).

    Args:
        session: Session SQLAlchemy async.
        query: Requête texte libre en français.
        top_k: Nombre maximum de résultats (défaut 20).

    Returns:
        list[tuple[Chunk, Document]] — triés par ts_rank_cd décroissant.
        Retourne [] si aucun chunk ne matche.
    """
    tsquery = func.websearch_to_tsquery("french", query)
    rank = func.ts_rank_cd(Chunk.search_vector, tsquery)

    stmt = (
        select(Chunk, Document)
        .join(Document, Chunk.document_id == Document.id)
        .where(Chunk.search_vector.bool_op("@@")(tsquery))
        .order_by(rank.desc())
        .limit(top_k)
    )

    result = await session.execute(stmt)
    return list(result.all())
