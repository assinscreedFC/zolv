"""Repository chunks — insert batch + delete (INGEST-03, D-10/D-11).

replace_chunks : supprime les chunks existants puis insère les nouveaux.
Pas de commit ici — l'appelant (pipeline) gère la transaction.
"""
import uuid
import logging
from typing import Optional

from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from src.models.chunk import Chunk

logger = logging.getLogger(__name__)


async def replace_chunks(
    session: AsyncSession,
    document_id: uuid.UUID,
    chunks: list[dict],
) -> None:
    """Remplace tous les chunks d'un document par les nouveaux (D-10).

    Args:
        session: Session SQLAlchemy — l'appelant gère le commit.
        document_id: UUID du document propriétaire.
        chunks: Liste de dicts avec text, chunk_index, page_no, headings, vector.
    """
    # Supprimer les chunks existants (paramétré — pas de SQL string concat)
    await session.execute(
        delete(Chunk).where(Chunk.document_id == document_id)
    )

    # Insérer les nouveaux
    for chunk_data in chunks:
        chunk = Chunk(
            document_id=document_id,
            text=chunk_data["text"],
            chunk_index=chunk_data["chunk_index"],
            page_no=chunk_data.get("page_no"),
            headings=chunk_data.get("headings"),
            vector=chunk_data.get("vector"),
        )
        session.add(chunk)

    logger.debug("replace_chunks — %d chunks pour document_id=%s", len(chunks), document_id)


async def count_chunks(
    session: AsyncSession,
    document_id: uuid.UUID,
) -> int:
    """Retourne le nombre de chunks d'un document."""
    from sqlalchemy import func
    result = await session.execute(
        select(func.count()).where(Chunk.document_id == document_id)
    )
    return result.scalar() or 0
