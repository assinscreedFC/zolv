"""Tests d'intégration pour le retriever vectoriel (pgvector HNSW cosine) — RAG-01.

RED Wave 0 : src/rag/retriever_vector.py n'existe pas encore → ces tests échouent à l'import.

Nécessite un Postgres de test avec pgvector + migration 0003 appliquée.
"""
from __future__ import annotations

import math

import pytest
from sqlalchemy.ext.asyncio import AsyncSession

from src.rag.retriever_vector import vector_retrieve


@pytest.mark.asyncio
async def test_vector_retrieve_returns_topk(seeded_session: AsyncSession) -> None:
    """vector_retrieve retourne au plus top_k résultats triés par distance cosine.

    Scénario : query_vector = vecteur unitaire proche du chunk d'index 0.
    Attendu : résultat non vide, longueur <= top_k, chaque élément est (Chunk, Document).
    """
    # Vecteur requête proche du chunk index 0 (même formule que conftest._unit_vector)
    dim = 1024
    angle = (2 * math.pi * 0) / dim
    v = [math.sin(angle + i * 0.001) for i in range(dim)]
    norm = math.sqrt(sum(x * x for x in v))
    query_vector = [x / norm for x in v]

    top_k = 5
    results = await vector_retrieve(seeded_session, query_vector, top_k=top_k)

    assert len(results) > 0, "vector_retrieve doit retourner au moins 1 résultat"
    assert len(results) <= top_k, f"vector_retrieve doit retourner au plus {top_k} résultats"

    # Chaque élément doit être un tuple (Chunk, Document)
    from src.models.chunk import Chunk
    from src.models.document import Document

    for row in results:
        chunk, doc = row
        assert isinstance(chunk, Chunk), f"Premier élément doit être un Chunk, got {type(chunk)}"
        assert isinstance(doc, Document), f"Second élément doit être un Document, got {type(doc)}"
        assert chunk.document_id == doc.id, "chunk.document_id doit correspondre à doc.id"


@pytest.mark.asyncio
async def test_vector_retrieve_respects_topk_limit(seeded_session: AsyncSession) -> None:
    """vector_retrieve respecte le top_k même quand plus de résultats sont disponibles."""
    dim = 1024
    query_vector = [1.0 / math.sqrt(dim)] * dim  # vecteur uniforme normalisé

    # Demander seulement 3 résultats sur 10 chunks disponibles
    results = await vector_retrieve(seeded_session, query_vector, top_k=3)
    assert len(results) <= 3, "vector_retrieve doit respecter top_k=3"
