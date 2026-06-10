"""Pipeline d'ingestion parse→chunk→embed→store (INGEST-02/03, D-07/D-08/D-09).

Orchestration complète :
  - upload  : parse_to_chunks → embed → replace_chunks → status indexed
  - crawl   : crawler.crawl → par page : upsert + ingest_document
Statuts : pending → processing → indexed | failed (D-08).
Échecs partiels crawl conservés (D-09).
Error message tronqué 1000 chars, jamais de secret (T-2-05).
"""
import logging
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

import src.ingestion.embedder as _embedder
import src.ingestion.parser as _parser
from src.repos.chunk_repo import replace_chunks
from src.repos.document_repo import set_status, upsert_document

logger = logging.getLogger(__name__)

_MAX_ERROR_LEN = 1000  # T-2-05


async def ingest_document(
    session: AsyncSession,
    document_id: Any,
    source: dict,
) -> None:
    """Orchestre parse→chunk→embed→store pour un document (D-08).

    Args:
        session: Session SQLAlchemy — l'appelant gère le commit.
        document_id: UUID du document à ingérer.
        source: dict avec type "upload" ou "crawl_page" et les données associées.
            - upload    : {"type": "upload", "tmp_path": str, "filename": str}
            - crawl_page: {"type": "crawl_page", "url": str, "title": str, "text": str}

    Raises:
        Exception: Re-raise après avoir mis le document en statut "failed".
    """
    await set_status(session, document_id, "processing")

    try:
        chunks = _produce_chunks(source)

        if not chunks:
            await set_status(session, document_id, "failed", "no content")
            return

        # Embed en batch (un seul appel réseau — anti-pattern: ne pas boucler)
        vectors = await _embedder.embed_texts([c["text"] for c in chunks])
        for chunk, vector in zip(chunks, vectors):
            chunk["vector"] = vector

        await replace_chunks(session, document_id, chunks)
        await set_status(session, document_id, "indexed")

    except Exception as exc:
        error_msg = str(exc)[:_MAX_ERROR_LEN]
        await set_status(session, document_id, "failed", error_msg)
        raise  # Re-raise pour visibilité worker (D-08)


async def run_pipeline_upload(
    db_session: AsyncSession,
    file_path: str,
    filename: str,
) -> Any:
    """Crée un document upload et l'ingère (helper pour tests et router).

    Returns:
        Document après ingestion (statut indexed ou failed).
    """
    import hashlib
    import os

    # Calculer le hash du fichier pour l'upsert idempotent (D-10)
    with open(file_path, "rb") as f:
        content_hash = hashlib.sha256(f.read()).hexdigest()

    doc = await upsert_document(
        db_session,
        {
            "source_type": "upload",
            "source_url": None,
            "filename": filename,
            "content_hash": content_hash,
            "title": filename,
        },
    )

    # Skip si hash inchangé (déjà indexé)
    if doc.status == "indexed":
        return doc

    try:
        await ingest_document(
            db_session,
            doc.id,
            {"type": "upload", "tmp_path": file_path, "filename": filename},
        )
    except Exception:
        # ingest_document a déjà mis le document en status "failed" (D-08).
        # run_pipeline_upload retourne le doc sans re-raise — le re-raise est
        # le rôle du job Arq, pas du helper de test/router.
        pass

    # Flush pour persister les changements en DB (status, chunks) dans la transaction.
    # Ne pas utiliser refresh() — rechargerait depuis DB avant flush et verrait
    # des valeurs périmées (ex: status "processing" au lieu de "indexed").
    await db_session.flush()
    # Recharger les chunks depuis la session (déjà en identity map après replace_chunks)
    await db_session.refresh(doc, ["chunks"])
    return doc


async def crawl_and_ingest(
    session: AsyncSession,
    document_base: dict,
    start_url: str,
) -> None:
    """Crawl start_url et ingère chaque page comme document séparé (D-09).

    Les pages en échec sont marquées failed individuellement — les succès
    précédents sont conservés (échecs partiels D-09).

    Args:
        session: Session SQLAlchemy — l'appelant gère le commit.
        document_base: Champs de base pour les documents créés (source_type="crawl").
        start_url: URL de départ du crawl.
    """
    from src.config import settings
    from src.ingestion.crawler import crawl

    pages = await crawl(
        start_url,
        settings.CRAWL_MAX_PAGES,
        settings.CRAWL_MAX_DEPTH,
        use_sitemap=True,  # D-05 — activer la découverte sitemap
    )

    logger.info("crawl_and_ingest — %d pages découvertes depuis %s", len(pages), start_url)

    for page in pages:
        doc = await upsert_document(
            session,
            {
                "source_type": "crawl",
                "source_url": page["url"],
                "filename": None,
                "content_hash": None,
                "title": page.get("title") or page["url"],
            },
        )
        try:
            await ingest_document(
                session,
                doc.id,
                {
                    "type": "crawl_page",
                    "url": page["url"],
                    "title": page.get("title", ""),
                    "text": page.get("text", ""),
                },
            )
        except Exception as exc:
            # Échec partiel conservé — page failed, les autres continuent (D-09)
            logger.warning(
                "crawl_and_ingest — page failed %s: %s",
                page["url"],
                str(exc)[:200],
            )


# ---------------------------------------------------------------------------
# Helpers privés
# ---------------------------------------------------------------------------

def _produce_chunks(source: dict) -> list[dict]:
    """Produit les chunks depuis la source (upload ou crawl_page).

    Args:
        source: dict avec type "upload" ou "crawl_page".

    Returns:
        list[dict] avec text, chunk_index, page_no, headings.
    """
    if source["type"] == "upload":
        return _parser.parse_to_chunks(source["tmp_path"], source["filename"])

    if source["type"] == "crawl_page":
        return _chunk_crawl_page(source)

    raise ValueError(f"Type de source inconnu: {source['type']!r}")


def _chunk_crawl_page(source: dict) -> list[dict]:
    """Découpe le texte d'une page crawlée en chunks simples.

    Utilise un découpage par paragraphes (lignes vides) plutôt que HybridChunker
    car le texte HTML extrait n'a pas la structure Docling nécessaire.
    Chunks vides filtrés. Maximum 512 tokens via découpage simple.
    """
    text = (source.get("text") or "").strip()
    if not text:
        return []

    # Découpage par double-saut de ligne (paragraphes)
    paragraphs = [p.strip() for p in text.split("\n\n") if p.strip()]

    chunks: list[dict] = []
    for idx, para in enumerate(paragraphs):
        if len(para) > 2000:  # Tronquer les paragraphes très longs
            para = para[:2000]
        chunks.append(
            {
                "text": para,
                "chunk_index": idx,
                "page_no": None,
                "headings": None,
            }
        )

    return chunks
