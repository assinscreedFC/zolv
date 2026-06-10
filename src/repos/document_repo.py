"""Repository documents — upsert idempotent, list, delete (INGEST-03, D-10/D-11).

Identité source :
  - crawl   : source_url (unique)
  - upload  : filename + content_hash (même hash = skip)

Jamais de commit ici — la transaction est gérée par l'appelant (pipeline / job Arq).
"""
import uuid
import logging
from typing import Optional

from sqlalchemy import select, delete
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from src.models.chunk import Chunk
from src.models.document import Document

logger = logging.getLogger(__name__)

_MAX_ERROR_LEN = 1000  # T-2-05 — tronquer les messages d'erreur


async def upsert_document(
    session: AsyncSession,
    doc_data: dict,
) -> Document:
    """Crée ou met à jour un document. Hash inchangé = skip complet (D-10).

    Args:
        session: Session SQLAlchemy — l'appelant gère le commit.
        doc_data: Champs Document (source_type, source_url|filename, content_hash, title…).

    Returns:
        Document existant (skip ou mis à jour) ou nouveau Document.
    """
    existing = await _find_existing(session, doc_data)

    if existing is not None:
        # Même hash → skip total (D-10). Un hash None (crawl sans hash de contenu)
        # ne déclenche jamais le skip : la ré-ingestion remplace alors les chunks.
        new_hash = doc_data.get("content_hash")
        if new_hash is not None and existing.content_hash == new_hash:
            logger.debug("upsert skip — hash inchangé pour %s", doc_data.get("source_url") or doc_data.get("filename"))
            return existing

        # Hash différent → mise à jour + supprimer les chunks existants (D-10)
        # DELETE SQL direct évite le lazy-load (MissingGreenlet avec AsyncSession).
        await session.execute(
            delete(Chunk).where(Chunk.document_id == existing.id)
        )
        session.expire(existing, ["chunks"])
        _update_document_fields(existing, doc_data)
        existing.status = "pending"
        existing.error_message = None
        await session.flush()
        # Insérer les chunks fournis dans doc_data (si présents)
        await _insert_chunks_from_data(session, existing.id, doc_data.get("chunks") or [])
        await session.refresh(existing, ["chunks"])
        logger.info("upsert update — %s (hash changé)", doc_data.get("source_url") or doc_data.get("filename"))
        return existing

    # Nouveau document
    doc = Document(
        id=uuid.uuid4(),  # UUID généré en Python — disponible immédiatement (pas de server_default)
        source_type=doc_data["source_type"],
        source_url=doc_data.get("source_url"),
        filename=doc_data.get("filename"),
        content_hash=doc_data.get("content_hash"),
        title=doc_data.get("title"),
        status="pending",
    )
    session.add(doc)
    await session.flush()
    await _insert_chunks_from_data(session, doc.id, doc_data.get("chunks") or [])
    await session.refresh(doc, ["chunks"])
    logger.info("upsert create — %s", doc_data.get("source_url") or doc_data.get("filename"))
    return doc


async def get_document(
    session: AsyncSession,
    document_id: uuid.UUID,
) -> Optional[Document]:
    """Retourne un Document par son id, ou None.

    Utilise session.get() qui consulte l'identity map avant la DB —
    trouve les objets ajoutés (session.add) mais non encore committés.
    """
    return await session.get(Document, document_id)


async def list_documents(session: AsyncSession) -> list[Document]:
    """Retourne tous les documents, du plus récent au plus ancien."""
    result = await session.execute(
        select(Document).order_by(Document.created_at.desc())
    )
    return list(result.scalars().all())


async def delete_document(
    session: AsyncSession,
    document_id: uuid.UUID,
) -> bool:
    """Supprime un document par son id (cascade DB supprime ses chunks).

    Returns:
        True si le document existait et a été supprimé, False sinon.
    """
    doc = await get_document(session, document_id)
    if doc is None:
        return False
    await session.delete(doc)
    logger.info("delete_document — id=%s", document_id)
    return True


async def set_status(
    session: AsyncSession,
    document_id: uuid.UUID,
    status: str,
    error_message: Optional[str] = None,
) -> None:
    """Met à jour le statut d'un document (D-08).

    Le message d'erreur est tronqué à 1000 chars et ne doit jamais
    contenir de secrets ou de données sensibles (T-2-05).
    """
    doc = await get_document(session, document_id)
    if doc is None:
        logger.warning("set_status — document introuvable id=%s", document_id)
        return
    doc.status = status
    if error_message is not None:
        doc.error_message = error_message[:_MAX_ERROR_LEN]
    else:
        doc.error_message = None


# ---------------------------------------------------------------------------
# Helpers privés
# ---------------------------------------------------------------------------

async def _find_existing(
    session: AsyncSession,
    doc_data: dict,
) -> Optional[Document]:
    """Cherche un document existant par identité source."""
    if doc_data.get("source_url"):
        stmt = select(Document).where(Document.source_url == doc_data["source_url"])
    elif doc_data.get("filename"):
        stmt = select(Document).where(Document.filename == doc_data["filename"])
    else:
        return None

    result = await session.execute(stmt)
    return result.scalar_one_or_none()


def _update_document_fields(doc: Document, doc_data: dict) -> None:
    """Met à jour les champs scalaires d'un document depuis doc_data."""
    for field in ("source_type", "source_url", "filename", "content_hash", "title"):
        if field in doc_data:
            setattr(doc, field, doc_data[field])


async def _insert_chunks_from_data(
    session: AsyncSession,
    document_id: uuid.UUID,
    chunks: list[dict],
) -> None:
    """Insère les chunks fournis dans doc_data["chunks"] (si présents).

    Utilisé uniquement quand upsert_document reçoit des chunks inline —
    cas test / usage direct. En production le pipeline utilise chunk_repo.replace_chunks.
    """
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
    if chunks:
        await session.flush()
