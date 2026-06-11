"""Tests d'intégration pour le pipeline RAG complet — RAG-01/02/03.

RED Wave 0 : src/rag/pipeline.py n'existe pas encore → ces tests échouent à l'import.

Le pipeline orchestre : embed_query → vector_retrieve + lexical_retrieve → RRF → rerank.
Les tests vérifient le contrat de sortie (RankedPassage) et les champs sources (D-07).

Infinity /rerank est stubbé via pytest-httpx (pas disponible en CI sans container Docker).
"""
from __future__ import annotations

import pytest
from pytest_httpx import HTTPXMock
from sqlalchemy.ext.asyncio import AsyncSession

from src.rag.pipeline import retrieve


def _stub_rerank_response(httpx_mock: HTTPXMock, n: int = 5) -> None:
    """Ajoute un stub pour POST /rerank retournant n résultats avec scores décroissants."""
    results = [
        {"index": i, "relevance_score": round(0.9 - i * 0.1, 2)}
        for i in range(n)
    ]
    httpx_mock.add_response(
        method="POST",
        url="http://embeddings:7997/rerank",
        json={"results": results},
    )


@pytest.mark.asyncio
async def test_pipeline_returns_ranked_passages(
    seeded_session: AsyncSession,
    httpx_mock: HTTPXMock,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """retrieve() retourne une liste de RankedPassage non vide, triée par score.

    Monkeypatch embed_query pour éviter un appel LiteLLM réel en CI.
    Stub Infinity /rerank pour éviter un appel au container embeddings.
    """
    import math

    # Monkeypatch l'embedding de la requête — retourne vecteur proche du chunk 0
    dim = 1024
    angle = (2 * math.pi * 0) / dim
    v = [math.sin(angle + i * 0.001) for i in range(dim)]
    norm = math.sqrt(sum(x * x for x in v))
    query_vec = [x / norm for x in v]

    async def _fake_embed_query(query: str) -> list[float]:
        return query_vec

    import src.rag.pipeline as pipeline_module
    monkeypatch.setattr(pipeline_module, "embed_query", _fake_embed_query)
    monkeypatch.setattr(pipeline_module.settings, "RERANK_ENABLED", True)

    _stub_rerank_response(httpx_mock, n=5)

    results = await retrieve(
        query="délai de livraison commande",
        session=seeded_session,
        top_k=10,
        top_n=5,
    )

    assert len(results) > 0, "retrieve() doit retourner au moins 1 passage"
    assert len(results) <= 5, "retrieve() doit respecter top_n=5"

    # Tri décroissant par score
    for i in range(len(results) - 1):
        assert results[i].score >= results[i + 1].score, (
            "Les passages doivent être triés par score décroissant"
        )


@pytest.mark.asyncio
async def test_passages_have_source_fields(
    seeded_session: AsyncSession,
    httpx_mock: HTTPXMock,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Chaque RankedPassage porte les champs sources requis (D-07).

    Champs attendus : text, score, document_id, title, source_url|filename,
    page_no, headings, chunk_index.
    """
    import math

    dim = 1024
    query_vec = [1.0 / math.sqrt(dim)] * dim

    async def _fake_embed_query(query: str) -> list[float]:
        return query_vec

    import src.rag.pipeline as pipeline_module
    monkeypatch.setattr(pipeline_module, "embed_query", _fake_embed_query)
    monkeypatch.setattr(pipeline_module.settings, "RERANK_ENABLED", True)

    _stub_rerank_response(httpx_mock, n=3)

    results = await retrieve(
        query="retour remboursement",
        session=seeded_session,
        top_k=10,
        top_n=3,
    )

    assert len(results) > 0, "retrieve() doit retourner des résultats pour ce corpus"

    from src.rag.models import RankedPassage

    for passage in results:
        assert isinstance(passage, RankedPassage), (
            f"retrieve() doit retourner des RankedPassage, got {type(passage)}"
        )
        # Champs obligatoires D-07
        assert passage.text, "passage.text ne doit pas être vide"
        assert isinstance(passage.score, float), "passage.score doit être un float"
        assert passage.document_id is not None, "passage.document_id est requis (D-07)"
        assert passage.chunk_index is not None, "passage.chunk_index est requis (D-07)"
        # source_url OU filename doit être présent (selon source_type du document)
        assert passage.source_url is not None or passage.filename is not None, (
            "passage doit avoir source_url (crawl) ou filename (upload) — D-07"
        )
