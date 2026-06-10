"""Dataclasses du module RAG — D-07.

RankedPassage : passage reranké portant tous les champs source (texte, score
reranker, identité document, métadonnées). Frozen pour l'immutabilité.
"""
from __future__ import annotations

from dataclasses import dataclass
from uuid import UUID


@dataclass(frozen=True)
class RankedPassage:
    """Passage reranké retourné par le pipeline RAG (D-07).

    score = relevance_score du cross-encoder (Infinity /rerank) — PAS le score
    RRF. Les deux scores ne sont pas interchangeables (Pitfall 7 RESEARCH.md).
    """

    text: str
    score: float
    document_id: UUID
    title: str | None
    source_url: str | None
    filename: str | None
    page_no: int | None
    headings: list[str] | None
    chunk_index: int
