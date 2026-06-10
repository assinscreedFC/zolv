"""Parsing Docling → chunks avec métadonnées de citation (INGEST-02).

Utilise HybridChunker avec tokenizer bge-m3 (max_tokens=512).
Formats supportés : PDF, DOCX, Markdown.
"""
import logging
from typing import Any

from docling.document_converter import DocumentConverter
from docling.chunking import HybridChunker
from docling_core.transforms.chunker.tokenizer.huggingface import HuggingFaceTokenizer
from transformers import AutoTokenizer

logger = logging.getLogger(__name__)

EMBED_MODEL_ID = "BAAI/bge-m3"
MAX_TOKENS = 512  # cahier §9 — 400-512 tokens

_chunker: HybridChunker | None = None
_converter: DocumentConverter | None = None


def _get_chunker() -> HybridChunker:
    """Lazy singleton — évite de charger le modèle à l'import."""
    global _chunker
    if _chunker is None:
        tokenizer = HuggingFaceTokenizer(
            tokenizer=AutoTokenizer.from_pretrained(EMBED_MODEL_ID),
            max_tokens=MAX_TOKENS,
        )
        _chunker = HybridChunker(tokenizer=tokenizer, merge_peers=True)
    return _chunker


def _get_converter() -> DocumentConverter:
    """Lazy singleton DocumentConverter."""
    global _converter
    if _converter is None:
        _converter = DocumentConverter()
    return _converter


def _extract_page_no(chunk: Any) -> int | None:
    """Extrait le numéro de page depuis les métadonnées du chunk (accès défensif)."""
    try:
        return chunk.meta.doc_items[0].prov[0].page_no
    except (AttributeError, IndexError, TypeError):
        return None


def _extract_headings(chunk: Any) -> list[str] | None:
    """Extrait les headings depuis les métadonnées du chunk (accès défensif)."""
    try:
        headings = list(chunk.meta.headings)
        return headings if headings else None
    except (AttributeError, TypeError):
        return None


def parse_to_chunks(file_path: str, filename: str) -> list[dict]:
    """Parse un fichier PDF/DOCX/MD en chunks avec métadonnées de citation.

    Args:
        file_path: Chemin absolu vers le fichier à parser.
        filename: Nom de fichier original (pour les métadonnées).

    Returns:
        list[{"text": str, "chunk_index": int, "page_no": int|None, "headings": list[str]|None}]
    """
    converter = _get_converter()
    chunker = _get_chunker()

    result = converter.convert(file_path)
    doc = result.document

    chunks_raw = list(chunker.chunk(doc))
    chunks: list[dict] = []

    for i, chunk in enumerate(chunks_raw):
        text = chunk.text
        if not text or not text.strip():
            continue
        chunks.append(
            {
                "text": text,
                "chunk_index": i,
                "page_no": _extract_page_no(chunk),
                "headings": _extract_headings(chunk),
            }
        )

    # Ré-indexer séquentiellement après filtrage des chunks vides
    for new_idx, chunk_dict in enumerate(chunks):
        chunk_dict["chunk_index"] = new_idx

    logger.info("Parsed %s → %d chunks", filename, len(chunks))
    return chunks
